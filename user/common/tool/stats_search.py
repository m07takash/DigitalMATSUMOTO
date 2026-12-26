"""SKILL StatsSearch: an external search for statistics, run only when the
question needs numbers.

A small support agent first decides whether official figures would improve
the answer (population, area, distance, resources, energy, climate, the
economy ...) and, if so, writes up to MAX_QUERIES search requests. Each is
searched with the web-search engine, asking for figures with unit, year and
source from public statistics and international bodies. A question that needs
no numbers costs one small call and injects nothing.

Usable by any agent as a SKILL (PHASE BEFORE, MERGE CONTEXT), and by a single
persona through the persona `skills` column.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import DigiM_Agent as dma
import DigiM_Tool as dmt
import DigiM_ToolRegistry as dmtr
import DigiM_Util as dmu

system_setting_dict = dmu.read_yaml_file("setting.yaml")

DEFAULT_PLANNER = "agent_51StatsSearch.json"
MAX_QUERIES = 3
SOURCES = ("総務省統計局・e-Stat、各府省の白書、国土地理院、気象庁、国連（UN data・人口部）、世界銀行、OECD、IMF、"
           "IEA、FAO、WHO、IPCC、各国の統計局")

PLAN_PROMPT = """次の【質問】に答えるとき、公的統計・国際機関の数値（人口・面積・距離・資源・エネルギー・食料・水・気候・災害・経済・物流など）を参照すると、答えが具体的で確かになるかを判定してください。

- 数値の規模・比較・推移が答えの土台になる質問なら need を true にし、調べる統計を最大%(max)d件、検索の依頼文として書く（対象・指標・地域・時期を具体的に。例:「日本の総人口と65歳以上人口の割合（最新年）」）
- 意見・感想・人間関係・創作など、統計の数値が答えを左右しない質問は need を false にし、queries は空にする
- 現在は %(today)s。「最新」「最近」はこの日付を基準にする

出力は次の JSON だけ:
{"need": true, "queries": ["..."], "reason": "判定の理由を1文で"}

【質問】
%(question)s
"""

SEARCH_TEXT = """次の統計について、公的機関・国際機関が公表している数値を、単位・対象年（年次）・出典の機関名つきで簡潔に答えてください。推計値は推計と書き、機関によって数値が違えば併記してください。分からない数値を作らないでください。600字以内で、数値と出典を中心に。
優先する出典: %(sources)s

調べること: %(query)s"""


def _planner(agent_file):
    """The main agent's SUPPORT_AGENT.STATS_SEARCH, else the bundled planner."""
    try:
        sa = (dma._read_agent_json(agent_file) or {}).get("SUPPORT_AGENT") or {}
        ref = sa.get("STATS_SEARCH")
        if ref:
            return dma.resolve_support_agent(ref)
    except Exception:
        pass
    return DEFAULT_PLANNER


def _json_obj(text):
    t = re.sub(r"^```(json)?|```$", "", str(text or "").strip(), flags=re.M).strip()
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        return json.loads(m.group(0)) if m else {}


def plan(question, agent_file, max_queries=MAX_QUERIES):
    prompt = PLAN_PROMPT % {"max": max_queries, "today": datetime.now().strftime("%Y/%m/%d"),
                            "question": question}
    ret = dma.ext_generate_pureLLM(_planner(agent_file), prompt)
    raw = ret[0] if isinstance(ret, tuple) else ret
    data = _json_obj(raw)
    queries = [str(q).strip() for q in (data.get("queries") or []) if str(q).strip()][:max_queries]
    return bool(data.get("need")) and bool(queries), queries, str(data.get("reason") or "")


def stats_search(service_info, user_info, session_id, session_name, agent_file,
                 input, import_contents=[], add_info={}):
    add_info = add_info or {}
    question = dmt.strip_skill_wraps(str(input or "")).strip()
    try:
        max_q = max(1, min(6, int(add_info.get("max_queries", MAX_QUERIES))))
    except (TypeError, ValueError):
        max_q = MAX_QUERIES
    need, queries, reason = plan(question, agent_file, max_q)
    if not need:
        return service_info, user_info, "", []
    engine = add_info.get("engine") or system_setting_dict.get("WEB_SEARCH_DEFAULT", "Perplexity")
    search = dmtr.get_tool("WebSearch")["func"]

    def one(q):
        try:
            r = search(service_info, user_info, session_id, session_name, agent_file,
                       SEARCH_TEXT % {"sources": SOURCES, "query": q}, [], {"engine": engine})
            text, urls = (r[2], r[3]) if isinstance(r, (list, tuple)) and len(r) >= 4 else (str(r), [])
            return q, str(text or "").strip(), list(urls or [])
        except Exception as e:
            return q, f"(search failed: {e})", []

    with ThreadPoolExecutor(max_workers=len(queries)) as ex:
        found = list(ex.map(one, queries))
    blocks, exports = [], []
    for q, text, urls in found:
        if text:
            blocks.append(f"■ {q}\n{dmt.web_search_material(text, urls)}")
            exports += [u for u in urls if isinstance(u, dict) and u.get("url")]
    if not blocks:
        return service_info, user_info, "", []
    head = f"統計の数値（{engine} で検索、{datetime.now():%Y/%m/%d}）。判定: {reason}\n" if reason else ""
    return service_info, user_info, head + "\n\n".join(blocks), exports


dmtr.register_tool(
    "StatsSearch",
    description=(
        "External search for statistics, only when the question needs numbers: population, area, "
        "distance, resources, energy, food, water, climate, disasters, the economy. Returns figures "
        "with unit, year and source from public statistics and international bodies."
    ),
    schema={"type": "object", "properties": {"input": {"type": "string", "description": "The user's question."}},
            "required": ["input"]},
    func=stats_search,
    example="/StatsSearch 日本とドイツの人口と国土面積を比べると？",
)
