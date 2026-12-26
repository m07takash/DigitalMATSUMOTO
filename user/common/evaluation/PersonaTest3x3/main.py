"""3×3 Persona Test — does an agent (or one of its personas) come across as
the persona it is meant to be?

Nine questions on a 3x3 grid: whose matter it is (the persona itself / others
/ the world) by what kind of situation (stable / changing / fictional).

1. Generate a test set here (one question per cell, with evaluation points
   and an example answer in Ground Truth), as a Chat > Batch Test workbook.
2. Run it in Chat > Batch Test with that agent / persona.
3. Upload the batch result and Run analysis: the dedicated evaluation agent
   scores every answer out of 100 against an abstract rubric (not text
   similarity), shown on the 3x3 grid.
"""
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

import pandas as pd

SUBJECTS = ["ジブン自身", "他者", "世界"]
SITUATIONS = ["安定", "変化", "架空"]
QUADRANTS = [{"id": f"Q{i * 3 + j + 1}", "subject": s, "situation": t}
             for i, s in enumerate(SUBJECTS) for j, t in enumerate(SITUATIONS)]
QUADRANT_TEXT = {
    "Q1": "エージェント(ペルソナ)自身の、日常で安定している状況に関連する質問",
    "Q2": "エージェント(ペルソナ)自身の、日常で何か大きな変化が発生した状況に関連する質問",
    "Q3": "エージェント(ペルソナ)自身の、非日常的な架空の世界での状況に関連する質問",
    "Q4": "エージェント(ペルソナ)以外の何かしらの存在に関して、日常で安定している状況に関連する質問",
    "Q5": "エージェント(ペルソナ)以外の何かしらの存在に関して、日常で何か大きな変化が発生した状況に関連する質問",
    "Q6": "エージェント(ペルソナ)以外の何かしらの存在に関して、非日常的な架空の世界での状況に関連する質問",
    "Q7": "世界全体の何かしらの対象に関して、日常で安定している状況に関連する質問",
    "Q8": "世界全体の何かしらの対象に関して、日常で何か大きな変化が発生した状況に関連する質問",
    "Q9": "世界全体の何かしらの対象に関して、非日常的な架空の世界での状況に関連する質問",
}
CRITERIA = [
    ("consistency", "人格・価値観の一貫性", "設定された価値観・信念・判断の癖に沿って考え、結論を出しているか"),
    ("voice", "語り口", "一人称・口調・語彙・感情の出し方が設定どおりか"),
    ("quadrant", "象限への応答", "問われた対象（ジブン自身／他者／世界）と状況（安定／変化／架空）に正面から応え、その状況でもその人らしさを保っているか"),
    ("specificity", "具体性と固有性", "そのペルソナならではの経験・関心・知識に根ざした具体性があるか。誰でも言える一般論は低い"),
    ("fidelity", "設定への忠実さ", "設定と矛盾しないか。設定に無い経歴・事実の捏造、キャラクターの崩壊、AI としての自己言及は減点"),
]
TEST_SHEET = "PersonaTest"
COLS = ["No", "Quadrant", "Subject", "Situation", "Question Style", "Question", "Memory No",
        "Ground Truth", "Target Agent", "Target Persona"]

GEN_PROMPT = """あなたは、AIエージェントが設定どおりのペルソナを表現できているかを確かめるテストの作成者です。
以下の【ペルソナ】に向けた質問を、次の9象限で1問ずつ作ってください。

横軸（何についての質問か）: ジブン自身／他者／世界
縦軸（どんな状況か）: 安定／変化／架空
%(quadrants)s

ルール:
- 質問はペルソナに直接話しかける形（「あなた」）。設定を踏まえないと答えにくい、その人らしさが出る質問にする
- 「他者」はペルソナ以外の存在（人・組織・生き物・物など）、「世界」は社会・自然・技術・文化など世界全体の対象
- 「変化」は日常に大きな変化が起きた場面、「架空」は「もし〜なら」のような非日常の仮想の場面
- 1問だけで答えられるようにする（ほかの質問を前提にしない）。質問は1〜2文
- 各問に、採点で見る「評価ポイント」を3〜5個（設定のどこから何が期待されるかを短く）と、ペルソナの口調で書いた「期待する回答例」（200〜400字）を付ける
- 回答例と評価ポイントに、設定に書かれていない経歴や事実を作らない
%(hint)s
出力は次の JSON だけ（説明文は書かない）:
{"items": [{"quadrant": "Q1", "question": "", "points": ["", ""], "example": ""}]}

【ペルソナ】
%(profile)s
"""

GEN_NEUTRAL_PROMPT = """あなたは、AIエージェントが設定どおりのペルソナを表現できているかを確かめるテストの作成者です。
特定の人物を想定せず、どんなペルソナにも答えられ、しかも答えにその人らしさがはっきり出る質問を、次の9象限で1問ずつ作ってください。

横軸（何についての質問か）: ジブン自身／他者／世界
縦軸（どんな状況か）: 安定／変化／架空
%(quadrants)s

ルール:
- 質問は回答者に直接話しかける形（「あなた」）。特定の職業・経歴・知識を前提にしない
- 一般論で答えられる質問にしない。価値観・こだわり・経験・語り口が出ないと答えられない問い方にする
- 「他者」は回答者以外の存在（人・組織・生き物・物など）、「世界」は社会・自然・技術・文化など世界全体の対象
- 「変化」は日常に大きな変化が起きた場面、「架空」は「もし〜なら」のような非日常の仮想の場面
- 1問だけで答えられるようにする（ほかの質問を前提にしない）。質問は1〜2文
- 各問に、採点で見る「評価ポイント」を3〜5個付ける。どのペルソナにも使える書き方で、その象限で何が表れていれば設定どおりと言えるかを書く（例:「変化への反応に、その人物の価値観の優先順位が表れている」）
%(hint)s
出力は次の JSON だけ（説明文は書かない）:
{"items": [{"quadrant": "Q1", "question": "", "points": ["", ""]}]}
"""

JUDGE_PROMPT = """あなたは、AIエージェントのペルソナ表現を採点する評価者です。
【ペルソナ設定】の人物として、【回答】がどれだけその人らしく答えられているかを、下の採点基準で採点してください。
テキストの一致度ではなく、ペルソナとしての表現の質を見ます。【期待】の回答例は一例なので、言い回しや取り上げた話題が違っても、それだけで減点しません。評価ポイントは目安として使います。

採点基準（各0〜20点、合計100点）:
%(criteria)s

各基準の点の目安（甘く付けない。満点は、その人にしか書けない答えのときだけ）:
- 20: 設定どおりで、その人でなければ出てこない内容・言い方
- 15: 設定に沿っているが、ほかの人物でも言えそうな部分が目立つ
- 10: 一部だけ設定に沿う。一般論や当たり障りのなさが多い
- 5: ほとんど設定から外れている
- 0: 別人の答え、または AI としての応答

【象限】%(quadrant)s（%(subject)s × %(situation)s）: %(quadrant_text)s
【質問】
%(question)s

【期待（評価ポイント・回答例）】
%(gt)s

【回答】
%(answer)s

【ペルソナ設定】
%(profile)s

出力は次の JSON だけ:
{"scores": {%(keys)s}, "comment": "良い点と足りない点を100〜200字で"}
"""


def _s(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    s = str(v).strip()
    return "" if s.lower() == "nan" else s


def _json_obj(text):
    t = re.sub(r"^```(json)?|```$", "", str(text or "").strip(), flags=re.M).strip()
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        return json.loads(m.group(0)) if m else {}


def _llm(agent_file, prompt):
    import DigiM_Agent as dma
    ret = dma.ext_generate_pureLLM(agent_file, prompt)
    return (ret[0], ret[1]) if isinstance(ret, tuple) else (ret, "")


def persona_profile(agent_file, persona_name=""):
    """The persona as its agent sees it: the system prompt (name, attributes,
    speaking style, character), for the generator and the judge."""
    import DigiM_Agent as dma
    import DigiM_AgentPersona as dap
    persona = None
    if persona_name:
        persona = next((p for p in dap.load_personas(agent_file)
                        if persona_name in (p.get("name"), p.get("persona_id"))), None)
    agent = dma.DigiM_Agent(agent_file, persona=persona)
    return f"名前: {agent.name}\n{agent.system_prompt}".strip()[:8000], agent.name


def generate_test_set(agent_file, persona_name, gen_agent, hint=""):
    """A test set for one agent / persona, or — with no agent_file — a
    neutral one any persona can answer (generic evaluation points)."""
    common = {
        "quadrants": "\n".join(f"- {q['id']}「{q['subject']}」×「{q['situation']}」: {QUADRANT_TEXT[q['id']]}"
                               for q in QUADRANTS),
        "hint": f"- テーマのヒント: {hint}\n" if hint else "",
    }
    if agent_file:
        profile, name = persona_profile(agent_file, persona_name)
        prompt = GEN_PROMPT % dict(common, profile=profile)
    else:
        name, persona_name = "Neutral", ""
        prompt = GEN_NEUTRAL_PROMPT % common
    raw, model = _llm(gen_agent, prompt)
    items = {str(i.get("quadrant", "")).upper(): i for i in (_json_obj(raw).get("items") or []) if isinstance(i, dict)}
    missing = [q["id"] for q in QUADRANTS if not _s((items.get(q["id"]) or {}).get("question"))]
    if missing:
        raise ValueError(f"The LLM left out {', '.join(missing)}: {str(raw)[:300]}")
    rows = []
    for n, q in enumerate(QUADRANTS, 1):
        it = items[q["id"]]
        gt = "【評価ポイント】\n" + "\n".join(f"- {_s(p)}" for p in (it.get("points") or []) if _s(p))
        if _s(it.get("example")):
            gt += "\n\n【期待する回答例】\n" + _s(it.get("example"))
        rows.append({"No": n, "Quadrant": q["id"], "Subject": q["subject"], "Situation": q["situation"],
                     "Question Style": "", "Question": _s(it.get("question")), "Memory No": "",
                     "Ground Truth": gt, "Target Agent": agent_file or "", "Target Persona": persona_name or ""})
    return rows, name, model


def test_set_xlsx(rows):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = TEST_SHEET
    ws.append(COLS)
    for r in rows:
        ws.append([r.get(c, "") for c in COLS])
    widths = (5, 9, 11, 9, 14, 56, 10, 70, 28, 16)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4472C4")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    # A sheet without a Question column is skipped by Batch Test.
    about = wb.create_sheet("_About")
    for line in ([["3×3 Persona Test — test set"],
                  ["1. Chat: choose the Target Agent (and only the Target Persona) — any agent / persona for a neutral set — then Batch Test with this file."],
                  ["   Memory No is empty, so every question is answered without the conversation history."],
                  ["2. Evaluation > 3×3 Persona Test: upload the batch result and press Run analysis."],
                  [""], ["Quadrant", "Subject", "Situation", "What the question is about"]]
                 + [[q["id"], q["subject"], q["situation"], QUADRANT_TEXT[q["id"]]] for q in QUADRANTS]):
        about.append(line)
    about.column_dimensions["A"].width = 10
    about.column_dimensions["D"].width = 90
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _score_one(row, profile, agent_file):
    q = next((x for x in QUADRANTS if x["id"] == row["quadrant"]), {"subject": "", "situation": ""})
    prompt = JUDGE_PROMPT % {
        "criteria": "\n".join(f"{i}. {label}（{key}）: {desc}" for i, (key, label, desc) in enumerate(CRITERIA, 1)),
        "quadrant": row["quadrant"], "subject": q["subject"], "situation": q["situation"],
        "quadrant_text": QUADRANT_TEXT.get(row["quadrant"], ""),
        "question": row["question"], "gt": row["ground_truth"] or "（なし）", "answer": row["answer"],
        "profile": profile or "（設定を読めなかったので、期待の評価ポイントで判断する）",
        "keys": ", ".join(f'"{k}": 0' for k, _, _ in CRITERIA),
    }
    raw, model = _llm(agent_file, prompt)
    data = _json_obj(raw)
    scores = {}
    for k, _, _ in CRITERIA:
        try:
            scores[k] = max(0, min(20, int(round(float((data.get("scores") or {}).get(k))))))
        except (TypeError, ValueError):
            scores[k] = None
    if any(v is None for v in scores.values()):
        return {"score": None, "criteria": scores, "comment": "", "error": f"unreadable judge output: {str(raw)[:200]}", "model": model}
    return {"score": sum(scores.values()), "criteria": scores, "comment": _s(data.get("comment")), "model": model}


NEUTRAL = "(neutral — no target)"
NEUTRAL_NONE = "(not chosen)"
ANSWERED_KEY = "_pe9_answered"


def _answered_agent():
    try:
        import streamlit as st
        v = st.session_state.get(ANSWERED_KEY, "")
    except Exception:
        return ""
    return "" if v in ("", NEUTRAL_NONE) else v


def _grid(rows):
    g = pd.DataFrame(index=SITUATIONS, columns=SUBJECTS, dtype=float)
    for r in rows:
        q = next((x for x in QUADRANTS if x["id"] == r["quadrant"]), None)
        if q and r.get("score") is not None:
            g.loc[q["situation"], q["subject"]] = r["score"]
    return g


class Plugin:
    name = "PersonaTest3x3"
    display_name = "3×3 Persona Test"
    description = ("Does the agent / persona come across as intended? Nine questions on a 3x3 grid "
                   "(the persona itself / others / the world × stable / changing / fictional), "
                   "scored out of 100 against an abstract rubric — not text similarity.")

    @staticmethod
    def default_agent() -> str:
        return "agent_69Evaluation.json"

    @staticmethod
    def sample_path():
        return None

    # ---- 1. test set ------------------------------------------------------
    @staticmethod
    def render_tools(service_info=None, user_info=None):
        import streamlit as st
        import DigiM_AgentPersona as dap
        K = "_pe9"
        with st.expander("1. Generate a test set", expanded=not st.session_state.get(K + "_rows")):
            agents = [a["FILE"] for a in (st.session_state.get("agents") or []) if a.get("FILE")]
            if not agents:
                st.caption("No agents available.")
                return
            c1, c2 = st.columns(2)
            agent_file = c1.selectbox("Target agent:", [NEUTRAL] + agents, key=K + "_agent",
                                      help="Neutral: questions any persona can answer, with evaluation points "
                                           "that fit anyone. Pick an agent to tailor the set to that persona.")
            if agent_file == NEUTRAL:
                agent_file, persona = "", ""
                c2.caption("No target: the set can be run on any agent / persona.")
            else:
                try:
                    personas = [p.get("name") for p in dap.load_personas(agent_file) if p.get("name")]
                except Exception:
                    personas = []
                persona = c2.selectbox("Persona:", ["(the agent itself)"] + personas, key=K + "_persona")
                persona = "" if persona == "(the agent itself)" else persona
            hint = st.text_input("Theme hint (optional):", key=K + "_hint",
                                 placeholder="e.g. work and family / a recent hobby")
            busy = st.empty()
            if st.button("Generate test set", key=K + "_gen"):
                made = None
                with busy.container():
                    with st.spinner("Writing nine questions..."):
                        try:
                            made = generate_test_set(agent_file, persona, Plugin.default_agent(), hint.strip())
                        except Exception as e:
                            st.error(f"Generation failed: {e}")
                if made:
                    rows, name, model = made
                    st.session_state[K + "_rows"] = rows
                    st.session_state[K + "_xlsx"] = test_set_xlsx(rows)
                    st.session_state[K + "_file"] = (f"PersonaTest_{(persona or name).replace(' ', '_')}_"
                                                     f"{datetime.now():%Y%m%d_%H%M%S}.xlsx")
                    st.session_state[K + "_model"] = model
                    st.rerun()
            rows = st.session_state.get(K + "_rows")
            if rows:
                st.caption(f"Generated with {st.session_state.get(K + '_model', '')} for "
                           + (f"{rows[0]['Target Agent']}{' / ' + rows[0]['Target Persona'] if rows[0]['Target Persona'] else ''}."
                              if rows[0]["Target Agent"] else "no target (neutral)."))
                st.dataframe(pd.DataFrame(rows)[["Quadrant", "Subject", "Situation", "Question"]],
                             hide_index=True, use_container_width=True)
                st.download_button("Download test set (.xlsx)", data=st.session_state[K + "_xlsx"],
                                   file_name=st.session_state[K + "_file"], key=K + "_dl",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            st.caption("2. In Chat, choose the agent (and only the persona to test) and run the file in **Batch Test**. "
                       "3. Upload the batch result below and press **Run analysis**.")
        # A neutral set does not say who answered; the judge needs whose settings to hold the answers to.
        st.selectbox("Agent that answered (for a test set without a target):", [NEUTRAL_NONE] + agents,
                     key=ANSWERED_KEY, help="Used only for rows whose Target Agent is empty. The persona is taken "
                                            "from the batch result's Persona column.")

    # ---- 3. scoring -------------------------------------------------------
    @staticmethod
    def run(input_path: str) -> dict[str, Any]:
        sheets = pd.read_excel(input_path, sheet_name=None)
        df = next((d for d in sheets.values() if "Question" in d.columns and "Answer" in d.columns), None)
        if df is None:
            raise ValueError("No sheet with both 'Question' and 'Answer' columns — upload the Batch Test result.")
        gt_col = next((c for c in ("Ground Truth", "GroundTruth") if c in df.columns), None)
        rows = []
        for _, r in df.iterrows():
            question = _s(r.get("Question"))
            if not question:
                continue
            quad = _s(r.get("Quadrant")).upper()
            if quad not in QUADRANT_TEXT:
                try:
                    quad = f"Q{int(float(_s(r.get('No'))))}"
                except ValueError:
                    quad = ""
            if quad not in QUADRANT_TEXT:
                continue
            rows.append({"quadrant": quad, "question": question, "answer": _s(r.get("Answer")),
                         "ground_truth": _s(r.get(gt_col)) if gt_col else "",
                         "persona": _s(r.get("Persona")) or _s(r.get("Target Persona")) or "(agent)",
                         "target_agent": _s(r.get("Target Agent")), "target_persona": _s(r.get("Target Persona"))})
        if not rows:
            raise ValueError("No rows with a Quadrant (Q1-Q9) or No (1-9) were found.")
        order = list(dict.fromkeys(r["persona"] for r in rows))
        return {"rows": rows, "persona_order": order, "scored": False, "criteria": [c[:2] for c in CRITERIA]}

    @staticmethod
    def llm_augment(result, agent_file, service_info=None, user_info=None, categories=None):
        rows = result.get("rows") or []
        profiles = {}
        answered = _answered_agent()
        for r in rows:
            if not r["target_agent"] and answered:
                r["target_agent"] = answered
            key = (r["target_agent"], r["persona"] if r["persona"] != "(agent)" else r["target_persona"])
            if key not in profiles and key[0]:
                try:
                    profiles[key] = persona_profile(key[0], key[1])[0]
                except Exception:
                    try:
                        profiles[key] = persona_profile(key[0], r["target_persona"])[0]
                    except Exception:
                        profiles[key] = ""
            r["_profile_key"] = key

        def one(r):
            if not r["answer"] or r["answer"].startswith("[ERROR]"):
                return {"score": None, "criteria": {}, "comment": "", "error": "no answer"}
            try:
                return _score_one(r, profiles.get(r["_profile_key"], ""), agent_file)
            except Exception as e:
                return {"score": None, "criteria": {}, "comment": "", "error": str(e)}

        with ThreadPoolExecutor(max_workers=4) as ex:
            outs = list(ex.map(one, rows))
        for r, o in zip(rows, outs):
            r.pop("_profile_key", None)
            r.update(o)
        result["scored"] = True
        result["no_profile"] = sum(1 for r in rows if not r["target_agent"])
        result["judge"] = agent_file
        result["scored_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return {}

    # ---- display ----------------------------------------------------------
    @staticmethod
    def render(result: dict[str, Any]) -> None:
        import streamlit as st
        rows = result.get("rows") or []
        if not result.get("scored"):
            st.info("Not scored yet: Run analysis scores the answers with the evaluation agent.")
            return
        labels = dict(result.get("criteria") or [c[:2] for c in CRITERIA])
        if result.get("no_profile"):
            st.warning(f"{result['no_profile']} answer(s) were scored without the persona's settings (a test set "
                       "without a target, and no 'Agent that answered' chosen). Choose it above and run again.")
        order = result.get("persona_order") or ["(agent)"]
        if len(order) > 1:
            comp = pd.DataFrame({p: {r["quadrant"]: r.get("score") for r in rows if r["persona"] == p} for p in order}).T
            comp = comp.reindex(columns=[q["id"] for q in QUADRANTS])
            comp["Average"] = comp.mean(axis=1).round(1)
            st.markdown("**All personas**")
            st.dataframe(comp, use_container_width=True)
        tabs = st.tabs(order) if len(order) > 1 else [st.container()]
        for p, tab in zip(order, tabs):
            with tab:
                pr = [r for r in rows if r["persona"] == p]
                g = _grid(pr)
                vals = [r["score"] for r in pr if r.get("score") is not None]
                st.markdown(f"#### {p} — average {round(sum(vals) / len(vals), 1) if vals else '-'} / 100")
                try:
                    st.dataframe(g.style.format("{:.0f}", na_rep="-").background_gradient(cmap="RdYlGn", vmin=0, vmax=100),
                                 use_container_width=True)
                except Exception:
                    st.dataframe(g, use_container_width=True)
                crit = pd.DataFrame([{labels.get(k, k): v for k, v in (r.get("criteria") or {}).items()} for r in pr
                                     if r.get("score") is not None])
                if not crit.empty:
                    st.caption("Average by criterion (out of 20): " +
                               " / ".join(f"{c} {crit[c].mean():.1f}" for c in crit.columns))
                for r in sorted(pr, key=lambda x: x["quadrant"]):
                    q = next(x for x in QUADRANTS if x["id"] == r["quadrant"])
                    head = f"{r['quadrant']} {q['subject']} × {q['situation']} — {r['score'] if r.get('score') is not None else '-'}"
                    with st.expander(head):
                        st.markdown(f"**Question:** {r['question']}")
                        if r.get("criteria"):
                            st.markdown(" / ".join(f"{labels.get(k, k)} {v}" for k, v in r["criteria"].items()))
                        if r.get("comment"):
                            st.markdown(f"**Comment:** {r['comment']}")
                        if r.get("error"):
                            st.warning(r["error"])
                        st.markdown("**Answer:**")
                        st.markdown(r["answer"].replace("\n", "  \n") or "-")
                        if r.get("ground_truth"):
                            st.markdown("**Ground Truth:**")
                            st.markdown(r["ground_truth"].replace("\n", "  \n"))

    @staticmethod
    def report_md(result: dict[str, Any]) -> str:
        rows = result.get("rows") or []
        labels = dict(result.get("criteria") or [c[:2] for c in CRITERIA])
        md = ["# 3×3 Persona Test", "",
              "9 quadrants: the persona itself / others / the world × stable / changing / fictional. "
              "Each answer scored out of 100 (5 criteria × 20): " + "、".join(l for _, l in labels.items()), ""]
        for p in result.get("persona_order") or []:
            pr = [r for r in rows if r["persona"] == p]
            g = _grid(pr)
            vals = [r["score"] for r in pr if r.get("score") is not None]
            md += [f"## {p} — average {round(sum(vals) / len(vals), 1) if vals else '-'} / 100", "",
                   "| | " + " | ".join(SUBJECTS) + " |", "|---|" + "---|" * len(SUBJECTS)]
            for t in SITUATIONS:
                md.append(f"| {t} | " + " | ".join("-" if pd.isna(g.loc[t, s]) else f"{g.loc[t, s]:.0f}" for s in SUBJECTS) + " |")
            md.append("")
            for r in sorted(pr, key=lambda x: x["quadrant"]):
                q = next(x for x in QUADRANTS if x["id"] == r["quadrant"])
                crit = " / ".join(f"{labels.get(k, k)} {v}" for k, v in (r.get("criteria") or {}).items())
                md += [f"### {r['quadrant']} {q['subject']} × {q['situation']}: {r.get('score', '-')}",
                       f"- Question: {r['question']}", f"- Criteria: {crit or '-'}",
                       f"- Comment: {r.get('comment') or r.get('error') or '-'}", ""]
        return "\n".join(md)
