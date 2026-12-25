"""Knowledge Explorer "Add graph": draft nodes and edges together — by hand,
or from a text with an LLM — see the graph code they make, and write them
to graph.json only on Save Graph.

The graph code is the hand-written graph cell Update RAG reads
({"triples": [...], "node_props": [...]}), and Save Graph applies it the way
that ingestion does (dictionary canonical names, lane STRUCTURED), so the
same code pasted into the source gives the same graph after a rebuild.
"""
import json
import logging
import re
from collections import Counter
from datetime import datetime

import pandas as pd

import DigiM_Graph as dmg
import DigiM_MstStore as dmms
import DigiM_Util as dmu

logger = logging.getLogger(__name__)

EDGE_COLS = ["subject", "subject_type", "relation", "object", "object_type", "props"]
PROP_COLS = ["entity", "key", "value"]
NODE_COLS = ["entity", "type", "aliases", "domains"]
TYPE_VOCAB = ["人物", "組織", "場所", "作品", "書籍", "出来事", "テーマ", "概念", "製品",
              "活動", "技能", "食品", "飲料", "キャラクター", "カテゴリ", "領域"]
VAGUE_RELATIONS = {"関連", "関係", "関連する", "関係する", "関わる"}
# A node named only by a number or a date belongs in props.
_VALUE_LIKE = re.compile(r"^[\d\s.,:/\-−~〜%％+年月日時分歳才円万億]+$")

DRAFT_PROMPT = """あなたは知識グラフの作成者です。以下の【本文】から、ナレッジグラフの三つ組と属性を作り、JSONだけを出力してください。

ルール:
- ノードにするのは、ほかのものとも関係を持ちうるもの・質問の主題になりうるもの（人物・組織・場所・作品・出来事・テーマ・製品・活動など）。数値・日付・肩書き・短い説明はノードにせず、辺の props か node_props に入れる
- 既知のノードと同じものは、既知の表記をそのまま使う（別名は右の正式名に直す）
- 述語は具体的な動詞にし、「関連」「関係する」のような曖昧な述語は使わない。既知の述語で表せるものは同じ述語を使い、同じ意味の述語を増やさない
- 好き嫌いや強弱は述語を分けずに、辺の props の値で表す
- 主語と目的語が同じものになる辺は作らない。否定の事実（〜したことはない）は node_props の値で書く
- 本文に書かれていない本人の経歴・好み・関係は作らない。1文に複数の事実があれば、複数の三つ組に分ける
- 型は次から選ぶ: %(types)s
%(subject_rule)s
出力形式（1つのJSONオブジェクト。説明文は書かない）:
{"triples": [{"subject": "", "subject_type": "", "relation": "", "object": "", "object_type": "", "props": {"キー": "値"}}], "node_props": [{"entity": "", "key": "", "value": ""}]}

既知のノード（つながりの多い順）: %(known)s
既知の述語: %(relations)s
別名 → 正式名: %(aliases)s

【本文】
%(text)s
"""


# ------------------------------------------------------------------ rows --
def _s(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return str(v).strip()


def _split(value, sep="/"):
    return [x.strip() for x in re.split(r"[%s／]" % re.escape(sep), _s(value)) if x.strip()]


def table_rows(data, cols):
    """Rows of an editor (DataFrame or list of dicts) as stripped strings,
    leaving out rows with nothing typed in."""
    if data is None:
        return []
    records = data.to_dict("records") if hasattr(data, "to_dict") else list(data)
    out = []
    for r in records:
        row = {c: _s((r or {}).get(c)) for c in cols}
        if any(row.values()):
            out.append(row)
    return out


def parse_props(text):
    """`key=value; key=value` (or a JSON object) -> dict of plain values."""
    s = _s(text)
    if not s:
        return {}
    if s.startswith("{"):
        try:
            d = json.loads(s)
            if isinstance(d, dict):
                return {str(k).strip(): (v.get("value") if isinstance(v, dict) else v)
                        for k, v in d.items() if str(k).strip()}
        except Exception:
            pass
    out = {}
    for part in re.split(r"[;；\n]", s):
        if not part.strip():
            continue
        m = re.match(r"\s*([^=：:]+?)\s*[=：:]\s*(.*)$", part)
        if m and m.group(1).strip():
            out[m.group(1).strip()] = m.group(2).strip()
    return out


def props_text(props):
    return "; ".join(f"{k}={(v.get('value') if isinstance(v, dict) else v)}"
                     for k, v in (props or {}).items())


# ------------------------------------------------------------------ code --
def draft_code(triples, node_props, notion=False):
    """The graph code: the hand-written graph cell Update RAG ingests."""
    obj = {}
    t = [{"subject": r["subject"], "subject_type": r["subject_type"], "relation": r["relation"],
          "object": r["object"], "object_type": r["object_type"], "props": parse_props(r["props"])}
         for r in triples]
    if t:
        obj["triples"] = t
    if node_props:
        obj["node_props"] = [{"entity": r["entity"], "key": r["key"], "value": r["value"]} for r in node_props]
    code = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if notion:
        # Pasting into Notion turns spaces into line breaks and breaks the JSON.
        code = code.replace(" ", chr(92) + "u0020")
    return code


def alias_code(nodes):
    aliases = {a: r["entity"] for r in nodes for a in _split(r["aliases"]) if a != r["entity"]}
    return json.dumps({"aliases": aliases}, ensure_ascii=False) if aliases else ""


# ------------------------------------------------------------------ plan --
def plan(graph, dictionary, triples, node_props, nodes):
    """What Save Graph would do, and what stops or should give pause."""
    errors, warns = [], []
    alias_of = {a: n.get("name", "") for n in graph["nodes"].values() for a in (n.get("aliases") or [])}
    known_rel = {e.get("relation", "") for e in graph["edges"]}
    edge_index = {(e["source"], e["target"], e.get("relation", "")): e for e in graph["edges"]}
    node_rows = {}

    def resolve(name, ntype=""):
        cname = dmg.canonical_name(name, dictionary)
        nid = dmg.node_id_for(cname)
        node = graph["nodes"].get(nid)
        if nid not in node_rows:
            note = ""
            if cname != name:
                note = f"dictionary: {name} → {cname}"
            elif node is None and name in alias_of:
                note = f"an alias of the existing node '{alias_of[name]}' — a new node is made under this name"
            status = "new" if node is None else ("restore (was deleted)" if str(node.get("active", "Y")).upper() == "N" else "existing")
            node_rows[nid] = {"node": cname, "status": status,
                              "type": ntype or (node or {}).get("type", ""), "note": note}
            if _VALUE_LIKE.match(cname):
                warns.append(f"'{cname}' looks like a number or a date — it belongs in props")
        elif ntype and not node_rows[nid]["type"]:
            node_rows[nid]["type"] = ntype
        return nid, cname

    edges, new_rel = [], []
    for i, r in enumerate(triples, 1):
        missing = [c for c in ("subject", "relation", "object") if not r[c]]
        if missing:
            errors.append(f"Edge row {i}: {' / '.join(missing)} is empty")
            continue
        sid, sname = resolve(r["subject"], r["subject_type"])
        oid, oname = resolve(r["object"], r["object_type"])
        rel = r["relation"]
        if sid == oid:
            status = "dropped (subject and object are the same node)"
            warns.append(f"Edge row {i}: '{r['subject']}' and '{r['object']}' are the same node — not saved")
        else:
            ex = edge_index.get((sid, oid, rel))
            status = ("new" if ex is None else
                      "restore (was deleted)" if str(ex.get("active", "Y")).upper() == "N" else "merge into existing")
        if rel in VAGUE_RELATIONS:
            warns.append(f"Edge row {i}: '{rel}' is vague — use a concrete verb")
        elif rel not in known_rel and rel not in new_rel:
            new_rel.append(rel)
        bad_props = _s(r["props"]) and not parse_props(r["props"])
        if bad_props:
            errors.append(f"Edge row {i}: props could not be read (write key=value; key=value)")
        edges.append({"subject": sname, "relation": rel, "object": oname, "status": status,
                      "props": props_text(parse_props(r["props"]))})
    for i, r in enumerate(node_props, 1):
        if not (r["entity"] and r["key"]):
            errors.append(f"Node prop row {i}: entity and key are required")
            continue
        resolve(r["entity"])
    for i, r in enumerate(nodes, 1):
        if not r["entity"]:
            errors.append(f"Node settings row {i}: entity is required")
            continue
        resolve(r["entity"], r["type"])
        for a in _split(r["aliases"]):
            if len(a) <= 2:
                warns.append(f"Alias '{a}' ({r['entity']}) is 2 characters or fewer — it also matches unrelated questions")
    if new_rel:
        warns.append("New relations in this graph: " + "、".join(new_rel)
                     + " — check an existing relation does not already say it")
    return {"nodes": list(node_rows.values()), "edges": edges, "errors": errors,
            "warnings": list(dict.fromkeys(warns))}


# ----------------------------------------------------------------- apply --
def apply(graph, dictionary, triples, node_props, nodes, *, domains=(), as_of="", source_id=""):
    """Write the draft into `graph` (in memory) as Update RAG ingests a
    hand-written cell. Returns counts."""
    before_n, before_e = set(graph["nodes"]), len(graph["edges"])
    domains = list(domains or [])
    restored = 0

    def _revive(obj):
        nonlocal restored
        if obj is not None and str(obj.get("active", "Y")).upper() == "N":
            obj["active"] = "Y"
            restored += 1

    for r in triples:
        if not (r["subject"] and r["relation"] and r["object"]):
            continue
        s = dmg.upsert_node(graph, r["subject"], r["subject_type"], [], domains, dictionary)
        o = dmg.upsert_node(graph, r["object"], r["object_type"], [], domains, dictionary)
        _revive(s)
        _revive(o)
        if s and o:
            _revive(dmg.upsert_edge(graph, s["id"], o["id"], r["relation"], domains=domains,
                                    props=parse_props(r["props"]), source_id=source_id,
                                    create_date=as_of, lane="STRUCTURED"))
    for r in node_props:
        if not (r["entity"] and r["key"]):
            continue
        n = dmg.upsert_node(graph, r["entity"], "", [], domains, dictionary)
        if n:
            _revive(n)
            dmg.set_prop(n["props"], r["key"], r["value"], as_of, source_id, "STRUCTURED")
    for r in nodes:
        if not r["entity"]:
            continue
        n = dmg.upsert_node(graph, r["entity"], r["type"], _split(r["aliases"]),
                            _split(r["domains"]) or domains, dictionary)
        if n:
            _revive(n)
            if r["type"]:
                n["type"] = r["type"]   # an explicit setting, not a first-come type
    dmg.promote_props_to_edges(graph, dictionary)
    return {"nodes_new": len(set(graph["nodes"]) - before_n),
            "edges_new": len(graph["edges"]) - before_e, "restored": restored}


# ------------------------------------------------------------ LLM draft --
def extractor_agent(graph_name):
    rag = (dmms.load("rags") or {}).get(graph_name) or {}
    return rag.get("extractor_agent") or "agent_56GraphExtract.json"


def draft_with_llm(text, graph, dictionary, agent_file, subject=""):
    """(triples rows, node_props rows, model name) drafted from `text`,
    told the graph's known names, relations and aliases."""
    import DigiM_Agent as dma
    active = dmg.filter_active(graph)
    deg = Counter()
    for e in active["edges"]:
        deg[e["source"]] += 1
        deg[e["target"]] += 1
    known = sorted(active["nodes"].values(), key=lambda n: -deg.get(n["id"], 0))
    rels = Counter(e.get("relation", "") for e in active["edges"] if e.get("relation"))
    aliases = list((dictionary.get("aliases") or {}).items())[:150]
    prompt = DRAFT_PROMPT % {
        "types": "、".join(TYPE_VOCAB),
        "subject_rule": (f"- この本文は「{subject}」についての知識。本人を指す語（私、彼など）は「{subject}」にする\n"
                         if subject else ""),
        "known": "、".join(n.get("name", "") for n in known[:200]) or "（なし）",
        "relations": "、".join(r for r, _ in rels.most_common(60)) or "（なし）",
        "aliases": "、".join(f"{a}→{n}" for a, n in aliases) or "（なし）",
        "text": text,
    }
    ret = dma.ext_generate_pureLLM(agent_file, prompt)
    raw, model = (ret[0], ret[1]) if isinstance(ret, tuple) else (ret, "")
    data = dmg.parse_handwritten_graph(raw)
    if data is None:
        raise ValueError("The LLM did not return a usable graph: " + str(raw)[:300])
    triples = [{"subject": _s(t.get("subject")), "subject_type": _s(t.get("subject_type")),
                "relation": _s(t.get("relation")), "object": _s(t.get("object")),
                "object_type": _s(t.get("object_type")), "props": props_text(t.get("props") or {})}
               for t in data["triples"]]
    node_props = [{"entity": _s(p.get("entity")), "key": _s(p.get("key")), "value": _s(p.get("value"))}
                  for p in data["node_props"]]
    return triples, node_props, model


# -------------------------------------------------------------------- UI --
def _fresh(gen=0):
    return {"gen": gen, "triples": [], "node_props": [], "nodes": [],
            "source_id": f"manual_{datetime.now():%Y%m%d%H%M%S}"}


def render_add_graph(gname, gdir, graph_raw):
    """The "Add graph" expander under Knowledge Explorer → Node / edge editing."""
    import streamlit as st
    K = f"_gs_add_{gname}"
    if K not in st.session_state:
        st.session_state[K] = _fresh()
    state = st.session_state[K]
    gen = state["gen"]
    dictionary = dmg.load_dictionary(gdir)

    with st.expander("Add graph (nodes and edges together)", expanded=False):
        st.caption("Write edges, node props and node settings below. Nothing is written to the graph "
                   "until Save Graph. The graph code is what Update RAG reads from a graph column: "
                   "paste it into the source (e.g. the Notion knowledge-graph column) to keep it "
                   "through a rebuild.")
        _msg = st.session_state.pop(f"{K}_msg", None)
        if _msg:
            st.success(_msg)
        _saved = st.session_state.pop(f"{K}_saved_code", None)
        if _saved:
            st.caption("Graph code that was saved:")
            st.code(_saved, language="json")

        # ---- LLM draft (optional) ----
        with st.expander("Draft from text with LLM (optional)", expanded=False):
            _text = st.text_area("Text:", key=f"{K}_text", height=150)
            _c1, _c2 = st.columns([2, 1])
            _subj = _c1.text_input("Whose knowledge (optional):", key=f"{K}_subj",
                                   help="Words like I / he are written as this name.")
            _mode = _c2.radio("Into the draft:", ["Replace", "Append"], horizontal=True, key=f"{K}_mode")
            _agent = extractor_agent(gname)
            st.caption(f"Extractor agent: {_agent} (rags master `extractor_agent`). The known nodes, "
                       "relations and dictionary aliases of this graph are given to it.")
            _busy = st.empty()   # fixed slot, so the spinner does not move what follows
            if st.button("Draft with LLM", key=f"{K}_llm", disabled=not _s(_text)):
                _drafted = None
                with _busy.container():
                    with st.spinner("Drafting the graph..."):
                        try:
                            _drafted = draft_with_llm(_text, graph_raw, dictionary, _agent, _s(_subj))
                        except Exception as e:
                            st.error(f"Draft failed: {e}")
                if _drafted:
                    _t, _p, _model = _drafted
                    if _mode == "Append":
                        _t = state["triples"] + _t
                        _p = state["node_props"] + _p
                    st.session_state[K] = dict(state, gen=gen + 1, triples=_t, node_props=_p)
                    st.session_state[f"{K}_msg"] = (f"Drafted {len(_t)} edge row(s) and {len(_p)} node prop "
                                                    f"row(s) with {_model}. Check them before saving.")
                    st.rerun()

        # ---- existing graph for reference ----
        if st.checkbox("Show existing nodes, relations and dictionary", key=f"{K}_ref"):
            _active = dmg.filter_active(graph_raw)
            _deg = Counter()
            for e in _active["edges"]:
                _deg[e["source"]] += 1
                _deg[e["target"]] += 1
            _q = st.text_input("Filter (name / alias / type):", key=f"{K}_refq")
            _rows = [{"node": n.get("name", ""), "type": n.get("type", ""),
                      "aliases": " / ".join(n.get("aliases") or []),
                      "domains": " / ".join(n.get("domains") or []), "degree": _deg.get(nid, 0)}
                     for nid, n in _active["nodes"].items()]
            if _s(_q):
                _rows = [r for r in _rows if _q in r["node"] or _q in r["aliases"] or _q in r["type"]]
            _rows.sort(key=lambda r: -r["degree"])
            st.dataframe(pd.DataFrame(_rows[:500]), hide_index=True, use_container_width=True, height=260)
            st.caption(f"{len(_rows)} node(s){' (first 500)' if len(_rows) > 500 else ''}")
            _rels = Counter(e.get("relation", "") for e in _active["edges"])
            st.markdown("**Relations:** " + "、".join(f"{r} ({c})" for r, c in _rels.most_common(80)))
            _al = dictionary.get("aliases") or {}
            st.markdown(f"**dictionary.json** — aliases {len(_al)}, seeds {len(dictionary.get('seeds') or [])}")
            if _al:
                st.dataframe(pd.DataFrame([{"alias": a, "node": n} for a, n in _al.items()]),
                             hide_index=True, use_container_width=True, height=200)
            if dictionary.get("seeds") or dictionary.get("prop_schema"):
                st.json({"seeds": dictionary.get("seeds") or [], "prop_schema": dictionary.get("prop_schema") or {}},
                        expanded=False)

        # ---- the draft ----
        _types = sorted({n.get("type", "") for n in graph_raw["nodes"].values() if n.get("type")} | set(TYPE_VOCAB))
        st.markdown("**Edges**")
        st.caption("props: `key=value; key=value` (e.g. 時期=2020年; 強さ=強い). Types in use: " + "、".join(_types))
        _e_df = st.data_editor(pd.DataFrame(state["triples"], columns=EDGE_COLS), key=f"{K}_e_{gen}",
                               num_rows="dynamic", hide_index=True, use_container_width=True)
        st.markdown("**Node props**")
        st.caption("Numbers, dates, titles and short descriptions of a node (e.g. 生年月日 / 肩書き).")
        _p_df = st.data_editor(pd.DataFrame(state["node_props"], columns=PROP_COLS), key=f"{K}_p_{gen}",
                               num_rows="dynamic", hide_index=True, use_container_width=True)
        with st.expander("Node settings (type / aliases / domains)", expanded=bool(state["nodes"])):
            st.caption("Optional. Aliases and domains are `/` separated. Not part of the graph code: "
                       "they are written to the nodes on Save Graph.")
            _n_df = st.data_editor(pd.DataFrame(state["nodes"], columns=NODE_COLS), key=f"{K}_n_{gen}",
                                   num_rows="dynamic", hide_index=True, use_container_width=True)
        _all_dom = sorted({d for n in graph_raw["nodes"].values() for d in (n.get("domains") or [])}
                          | {d for e in graph_raw["edges"] for d in (e.get("domains") or [])})
        _c1, _c2, _c3 = st.columns(3)
        _doms = _c1.text_input("Domains (`/` separated):", key=f"{K}_dom_{gen}",
                               help="In use: " + "、".join(_all_dom[:60]))
        _asof = _c2.text_input("As of:", value=datetime.now().strftime("%Y-%m-%d"), key=f"{K}_asof_{gen}",
                               help="Date of the edges and props (create_date / as_of).")
        _sid = _c3.text_input("Source ID:", value=state["source_id"], key=f"{K}_sid_{gen}",
                              help="Recorded on the edges and props. The Notion page id ties them to that page.")

        _triples = table_rows(_e_df, EDGE_COLS)
        _nprops = table_rows(_p_df, PROP_COLS)
        _nodes = table_rows(_n_df, NODE_COLS)
        _asof_n = dmu.normalize_date(_asof) if _s(_asof) else ""
        _pl = plan(graph_raw, dictionary, _triples, _nprops, _nodes)
        _errors = list(_pl["errors"]) + (["As of: not a date (YYYY-MM-DD)"] if _s(_asof) and not _asof_n else [])
        _empty = not (_triples or _nprops or _nodes)

        if not _empty:
            st.markdown("**What Save Graph will do**")
            if _pl["nodes"]:
                st.dataframe(pd.DataFrame(_pl["nodes"]), hide_index=True, use_container_width=True)
            if _pl["edges"]:
                st.dataframe(pd.DataFrame(_pl["edges"]), hide_index=True, use_container_width=True)
            for _m in _errors:
                st.error(_m)
            for _m in _pl["warnings"]:
                st.warning(_m)

            st.markdown("**Graph code**")
            _notion = st.checkbox("For pasting into Notion (spaces as \\u0020)", key=f"{K}_notion")
            st.code(draft_code(_triples, _nprops, notion=_notion), language="json")
            _ac = alias_code(_nodes)
            if _ac:
                st.caption("Aliases for dictionary.json (makes the same names map to these nodes at the next build):")
                st.code(_ac, language="json")

        _s1, _s2, _ = st.columns([1, 1, 4])
        if _s1.button("Save Graph", key=f"{K}_save", type="primary", disabled=_empty or bool(_errors)):
            _counts = apply(graph_raw, dictionary, _triples, _nprops, _nodes,
                            domains=_split(_doms), as_of=_asof_n, source_id=_s(_sid))
            dmg.save_graph_atomic(gdir, graph_raw)
            st.session_state[f"{K}_saved_code"] = draft_code(_triples, _nprops, notion=_notion if not _empty else False)
            st.session_state[K] = _fresh(gen + 1)
            st.session_state[f"{K}_msg"] = (f"Saved: {_counts['nodes_new']} new node(s), {_counts['edges_new']} new "
                                            f"edge(s)" + (f", {_counts['restored']} restored" if _counts["restored"] else "")
                                            + ". Paste the graph code into the source to keep it through a rebuild.")
            st.rerun()
        if _s2.button("Clear draft", key=f"{K}_clear", disabled=_empty):
            st.session_state[K] = _fresh(gen + 1)
            st.rerun()
