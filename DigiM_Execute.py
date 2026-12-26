import os
import re
import shutil
import time
import random
import threading
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed

import inspect
import pytz
import DigiM_Util as dmu
import DigiM_Agent as dma
import DigiM_Context as dmc
import DigiM_Session as dms
import DigiM_Tool as dmt
import DigiM_Messages as dmmsg
import DigiM_ToolRegistry as dmtr
import DigiM_JobRegistry as djr
import DigiM_UserMemoryBuilder as dmumb
import DigiM_UserMemorySetting as dmus

# Load folder paths and other settings from setting.yaml
system_setting_dict = dmu.read_yaml_file("setting.yaml")
user_folder_path = system_setting_dict["USER_FOLDER"]
session_folder_prefix = system_setting_dict["SESSION_FOLDER_PREFIX"]
temp_folder_path = system_setting_dict["TEMP_FOLDER"]
practice_folder_path = system_setting_dict["PRACTICE_FOLDER"]

# Load system.env and set environment variables
if os.path.exists("system.env"):
    load_dotenv("system.env")
timezone_setting = os.getenv("TIMEZONE")

# Session lock error
class SessionLockedError(RuntimeError):
    pass

# B-2: Common parser for execution settings
def _parse_execution_settings(execution):
    return {
        "contents_save":     execution.get("CONTENTS_SAVE", True),
        "memory_use":        execution.get("MEMORY_USE", True),
        "memory_save":       execution.get("MEMORY_SAVE", True),
        "memory_similarity": execution.get("MEMORY_SIMILARITY", False),
        "magic_word_use":    execution.get("MAGIC_WORD_USE", True),
        "stream_mode":       execution.get("STREAM_MODE", True),
        "save_digest":       execution.get("SAVE_DIGEST", True),
        "meta_search":       execution.get("META_SEARCH", True),
        "RAG_query_gene":    execution.get("RAG_QUERY_GENE", True),
        "web_search":        execution.get("WEB_SEARCH", False),
        "web_search_engine": execution.get("WEB_SEARCH_ENGINE", ""),
        # How many searches a broad question may fan out to (None = setting.yaml).
        "web_search_max_queries": execution.get("WEB_SEARCH_MAX_QUERIES"),
        # Default ON: web-search results are wrapped in a short guardrail
        # that tells the LLM to keep persona/context in charge and treat the
        # snippet as reference material only. Turning it off passes the raw
        # search text into the prompt unwrapped.
        "web_search_guardrail": execution.get("WEB_SEARCH_GUARDRAIL", True),
        # Default ON: citations are automatically inserted whenever there are
        # citable sources (web URLs or Book chunks). API callers can opt out
        # explicitly via execution["INSERT_CITATIONS"] = False.
        "insert_citations":  execution.get("INSERT_CITATIONS", True),
        # Default OFF: KNOWLEDGE is the agent's internalised knowledge and is
        # excluded from `## Reference Info` by policy. Turning this on appends a
        # separate section listing the KNOWLEDGE chunks the turn actually used.
        "cite_knowledge":    execution.get("CITE_KNOWLEDGE", False),
        # Default OFF: when on, the main prompt asks for Markdown tables and
        # Mermaid diagrams where they clarify the explanation.
        "diagram_mode":      execution.get("DIAGRAM_MODE", False),
        # Default OFF: when on, the prompt asks for bold/heading emphasis on
        # the points that carry the answer.
        "emphasis_mode":     execution.get("EMPHASIS_MODE", False),
        "private_mode":      execution.get("PRIVATE_MODE", False),
        "thinking_mode":     execution.get("THINKING_MODE", False),
    }


# B-3: Common USER_INPUT resolution
def _resolve_chain_ref(results, ref_subseq, field):
    """Resolve `OUTPUT_n` / `INPUT_n` against the chain results.

    Practices write these as "the n-th chain", which used to coincide with
    sub_seq n. BEFORE-phase SKILLs now consume sub_seq numbers before the
    chain loop starts, so the exact sub_seq match can miss — fall back to
    the n-th chain result, which is what the practice actually means. The
    exact match is still tried first so multi-persona runs (which pin
    `SubSEQ` to the step's starting sub_seq) keep resolving as before."""
    hit = next((r[field] for r in results if r["SubSEQ"] == ref_subseq), None)
    if hit is None and 1 <= ref_subseq <= len(results):
        hit = results[ref_subseq - 1][field]
    return hit or ""


def _resolve_user_input(user_input_setting, user_query, results):
    inputs = user_input_setting if isinstance(user_input_setting, list) else [user_input_setting]
    user_input = ""
    for item in inputs:
        if item == "USER":
            user_input += user_query
        elif item.startswith("INPUT"):
            ref_subseq = int(item.replace("INPUT_", "").strip())
            user_input += _resolve_chain_ref(results, ref_subseq, "INPUT")
        elif item.startswith("OUTPUT"):
            ref_subseq = int(item.replace("OUTPUT_", "").strip())
            user_input += _resolve_chain_ref(results, ref_subseq, "OUTPUT")
        else:
            user_input += item
    return user_input

# B-3: Common content resolution
def _resolve_contents(contents_setting, in_contents, results):
    if contents_setting == "USER":
        return in_contents
    if isinstance(contents_setting, str) and contents_setting.startswith("IMPORT_"):
        ref_subseq = int(contents_setting.replace("IMPORT_", "").strip())
        return next((r["IMPORT_CONTENTS"] for r in results if r["SubSEQ"] == ref_subseq), [])
    if isinstance(contents_setting, str) and contents_setting.startswith("EXPORT_"):
        ref_subseq = int(contents_setting.replace("EXPORT_", "").strip())
        return next((r["EXPORT_CONTENTS"] for r in results if r["SubSEQ"] == ref_subseq), [])
    return contents_setting

# B-4: RAG search-query generation phase (parallelization hook in C-1)
def _rag_query_generator_section(support_agent):
    """`SUPPORT_AGENT.RAG_QUERY_GENERATOR` as (fixed entries, random entries,
    MAX_CALLS or None). The section form is
        {"FIXED": [...], "RANDOM": {"MAX_CALLS": 2, "AGENTS": [...]}}
    MAX_CALLS sits in RANDOM because it counts only those. Also read:
    {"MAX_CALLS": 2, "FIXED": [...], "RANDOM": [...]}, and the older forms —
    one file name, a list, or one {"AGENT_FILE": ...} — which are all RANDOM,
    capped by the agent-root RAG_QUERY_GENERATOR_MAX_CALLS."""
    raw = (support_agent or {}).get("RAG_QUERY_GENERATOR")
    if not raw:
        return [], [], None

    def _as_list(v):
        return [v] if isinstance(v, (str, dict)) else (v if isinstance(v, list) else [])

    if isinstance(raw, dict) and "AGENT_FILE" not in raw:
        rnd = raw.get("RANDOM")
        if isinstance(rnd, dict) and "AGENT_FILE" not in rnd:
            return _as_list(raw.get("FIXED")), _as_list(rnd.get("AGENTS")), rnd.get("MAX_CALLS", raw.get("MAX_CALLS"))
        return _as_list(raw.get("FIXED")), _as_list(rnd), raw.get("MAX_CALLS")
    return [], _as_list(raw), None


def _rag_query_generator_pools(support_agent, parent_agent_data=None):
    """([(ref, entry), ...] fixed, [(ref, entry), ...] random) of the active
    generators. `ref` is the filename, a `SupportAgentRef` when the entry has
    INHERIT; `entry` is the entry's own settings ({} for a bare file name)."""
    fixed, random_, _ = _rag_query_generator_section(support_agent)

    def _resolve(entries):
        out = []
        for x in entries:
            if not x or (isinstance(x, dict) and x.get("ACTIVE") is False):
                continue
            ref = dma.resolve_support_agent(x, parent_agent_data)
            if ref:
                out.append((ref, x if isinstance(x, dict) else {}))
        return out

    return _resolve(fixed), _resolve(random_)


def _resolve_rag_query_generators(support_agent, parent_agent_data=None):
    """Every active generator, fixed ones first, as agent filenames
    (`SupportAgentRef` when the entry carries INHERIT)."""
    fixed, random_ = _rag_query_generator_pools(support_agent, parent_agent_data)
    return [r for r, _ in fixed + random_]


def primary_rag_query_generator(support_agent):
    """The one generator a single-agent tool (benchmark, support eval) runs:
    the first fixed one, else the first random one. Plain filename."""
    fixed, random_ = _rag_query_generator_pools(support_agent)
    first = (fixed + random_)[:1]
    return str(first[0][0]) if first else ""


def _rag_generator_max_calls(agent, support_agent=None):
    """How many RANDOM generators a turn calls (fixed ones always run on
    top). `MAX_CALLS` in the section form; the older agent-root
    `RAG_QUERY_GENERATOR_MAX_CALLS` otherwise. Defaults to 2."""
    if support_agent is None:
        support_agent = ((getattr(agent, "agent", {}) or {}).get("SUPPORT_AGENT") or {})
    _, _, section_max = _rag_query_generator_section(support_agent)
    try:
        if section_max is not None:
            return max(0, int(section_max))
        _raw = (getattr(agent, "agent", {}) or {}).get("RAG_QUERY_GENERATOR_MAX_CALLS", 2)
        return max(1, int(_raw))
    except (TypeError, ValueError):
        return 2


def _build_rag_generator_info(generators):
    """`- <agent_file>: <purpose>` block handed to the Thinking Agent so it
    can pick which query-generation angles fit this question. PURPOSE wins,
    then ACT, then DISPLAY_NAME — same fallback ladder as HABIT / BOOK."""
    info = ""
    for gf in generators:
        purpose = ""
        try:
            gd = dma._read_agent_json(gf)
            purpose = (gd.get("PURPOSE") or gd.get("ACT")
                        or gd.get("DISPLAY_NAME") or "").strip()
        except Exception:
            pass
        info += f"- {gf}: {purpose}\n" if purpose else f"- {gf}\n"
    return info


def _build_intent_queries(service_info, user_info, session_id, session_name, support_agent,
                          user_query, memories_selected, situation_prompt, query_vec, RAG_query_gene,
                          rag_query_hint="", user_memory_context="", memory_use=True,
                          agent=None, thinking_generators=None, context_out=None):
    """Generate RAG search queries (intent) and return extra queries, vectors, logs.

    Multiple generator agents can be registered; each produces one query
    variation, and each variation gets its own `query_seq` in the vector
    search — query variation × META_SEARCH is what gives the vector search
    its flexibility. Generators run in parallel. FIXED ones always run;
    of the RANDOM ones, up to MAX_CALLS (default 2) are picked:
      - Thinking picked some  -> use those (filtered to the RANDOM ones), in order
      - otherwise             -> RANDOM sample up to the cap, so repeated turns
                                 rotate through the registered angles instead of
                                 always hitting the first N in JSON order
    A generator whose entry says ADD_TO_CONTEXT also hands its output to the
    answer as knowledge: its block goes into `context_out` as
    {"context": text, "selected": [chunk]} (vectors must stay out of the log).
    """
    fixed, pool = _rag_query_generator_pools(support_agent, getattr(agent, "agent", None))
    if not (RAG_query_gene and (fixed or pool)):
        return [], [], {}
    max_calls = _rag_generator_max_calls(agent, support_agent)
    _by_name = {str(r): (r, c) for r, c in pool}
    from_thinking = []
    for g in (thinking_generators or []):
        if str(g) in _by_name and _by_name[str(g)] not in from_thinking:
            from_thinking.append(_by_name[str(g)])
    if from_thinking:
        _selection_mode = "thinking"
        picked_pool = from_thinking[:max_calls]
    else:
        _selection_mode = "random" if pool and max_calls else "fixed"
        picked_pool = random.sample(pool, min(max_calls, len(pool)))
    picked_pairs = list(fixed) + [p for p in picked_pool if str(p[0]) not in {str(r) for r, _ in fixed}]
    if not picked_pairs:
        return [], [], {}
    picked = [r for r, _ in picked_pairs]
    _roles = {str(r): "fixed" for r, _ in fixed}
    _entry_of = {str(r): c for r, c in picked_pairs}

    t_start = datetime.now()
    # Append the hint from Thinking to the query, if any
    _query = user_query
    if rag_query_hint:
        _query = _query + "\n\n【RAG検索のヒント】\n" + rag_query_hint
    # If user memory is enabled, also include the partner's profile in the query-generation context
    if user_memory_context:
        _query = _query + "\n\n" + user_memory_context.strip()
    # Propagate memory_use so the tool can drop the "use dialog history" prompt
    # instruction when the WebUI Memory Use toggle is off (benchmark mode).
    add_info = {"Memories_Selected": memories_selected, "Situation": situation_prompt,
                "QueryVecs": [query_vec], "MemoryUse": bool(memory_use)}

    def _run_one(gf):
        _t0 = datetime.now()
        try:
            _, _, response, model_name, ptok, rtok = dmt.call_function_by_name(
                service_info, user_info, "RAG_query_generator",
                session_id, session_name, gf, _query, [], add_info)
        except Exception as _e:
            import logging as _lg_rqg
            _lg_rqg.getLogger(__name__).warning(
                "RAG query generator %s failed: %s", gf, _e)
            return {"agent_file": gf, "model": "", "llm_response": "",
                    "prompt_token": 0, "response_token": 0,
                    "duration_sec": round((datetime.now() - _t0).total_seconds(), 2),
                    "error": str(_e)}
        return {"agent_file": gf, "model": model_name, "llm_response": response,
                "prompt_token": ptok, "response_token": rtok,
                "role": _roles.get(str(gf), "random"),
                "duration_sec": round((datetime.now() - _t0).total_seconds(), 2)}

    if len(picked) == 1:
        gen_logs = [_run_one(picked[0])]
    else:
        with ThreadPoolExecutor(max_workers=len(picked)) as _ex:
            gen_logs = list(_ex.map(_run_one, picked))

    responses = [g["llm_response"] for g in gen_logs if (g.get("llm_response") or "").strip()]
    if not responses:
        return [], [], {"generators": gen_logs, "rag_query_hint": rag_query_hint,
                        "selection_mode": _selection_mode,
                        "duration_sec": round((datetime.now() - t_start).total_seconds(), 2)}
    vecs = dmu.embed_texts_batch([r.replace("\n", "") for r in responses])
    duration = round((datetime.now() - t_start).total_seconds(), 2)
    if context_out is not None:
        _vec_of = {}
        _vi = 0
        for _g in gen_logs:
            if (_g.get("llm_response") or "").strip():
                _vec_of[id(_g)] = vecs[_vi] if _vi < len(vecs) else None
                _vi += 1
        for _g in gen_logs:
            _cfg = _entry_of.get(str(_g.get("agent_file", ""))) or {}
            if _cfg.get("ADD_TO_CONTEXT") and (_g.get("llm_response") or "").strip():
                _blk = _generator_context_block(_g, _cfg, user_query, query_vec, _vec_of.get(id(_g)))
                _g["context_rag_name"] = _blk["rag_name"]
                context_out.append(_blk)
    # Flat fields mirror the FIRST generator so pre-existing readers (token
    # usage tab, API consumers) keep working; `generators` carries the full
    # per-agent detail.
    _first = gen_logs[0]
    log = {"agent_file": _first.get("agent_file", ""), "model": _first.get("model", ""),
           "llm_response": _first.get("llm_response", ""),
           "rag_query_hint": rag_query_hint,
           "prompt_token": _first.get("prompt_token", 0),
           "response_token": _first.get("response_token", 0),
           "duration_sec": duration,
           "generators": gen_logs,
           "generator_count": len(responses),
           "selection_mode": _selection_mode,
           "max_calls": max_calls,
           "fixed": [str(r) for r, _ in fixed],
           "random_pool": [str(r) for r, _ in pool]}
    return responses, vecs, log


def _generator_context_block(gen_log, cfg, user_query, query_vec, response_vec):
    """A query generator's output as a knowledge block, shaped like an
    AgentSearch result so the context, Detail [RAG context], Knowledge Utility
    and Reference Knowledge read it the same way."""
    gf = str(gen_log.get("agent_file", ""))
    response = gen_log.get("llm_response", "") or ""
    try:
        _gd = dma._read_agent_json(gf)
        agent_name = _gd.get("NAME") or _gd.get("DISPLAY_NAME") or gf
    except Exception:
        agent_name = gf
    rag_name = cfg.get("RAG_NAME") or agent_name
    fields = {"rag_name": rag_name, "agent_name": agent_name, "agent_file": gf,
              "query": user_query, "response": response, "response_tokens": len(response)}
    try:
        chunk = cfg.get("CHUNK_TEMPLATE", "[{rag_name} / {agent_name}]\nQ: {query}\nA: {response}\n\n").format(**fields)
    except (KeyError, IndexError):
        chunk = f"[{rag_name} / {agent_name}]\nQ: {user_query}\nA: {response}\n\n"
    context = cfg.get("HEADER_TEMPLATE", "") + chunk
    limit = cfg.get("TEXT_LIMITS", 2000)
    try:
        if len(context) > int(limit):
            context = context[:int(limit)]
    except (TypeError, ValueError):
        pass
    log_template = dmc._augment_log_template(cfg.get(
        "LOG_TEMPLATE", "'rag':'{rag_name}', 'agent':'{agent_name}', 'tokens':'{response_tokens}'"))
    sim_q = 0.0
    try:
        if query_vec is not None and response_vec is not None:
            sim_q = round(dmu.calculate_similarity_vec(query_vec, response_vec, "Cosine"), 3)
    except Exception:
        pass
    if response_vec is None:
        try:
            selected = [log_template.format(**fields)]
        except (KeyError, IndexError):
            selected = [f"rag={rag_name}, agent={agent_name}"]
    else:
        selected = [{
            "rag_name": rag_name, "rag": rag_name, "bucket": "QueryGenerator", "DB": "QueryGenerator",
            "id": gf, "ID": gf, "title": agent_name, "agent_name": agent_name, "agent_file": gf,
            "query": user_query, "response": response, "response_tokens": len(response),
            "category": agent_name, "value_text": response, "vector_data_value_text": response_vec,
            "similarity_prompt": sim_q, "query_mode": "NORMAL", "QUERY_MODE": "NORMAL",
            "query_seq": "0", "QUERY_SEQ": "0", "log_format": log_template,
        }]
    return {"rag_name": rag_name, "context": context, "selected": selected}

# B-4: Metadata search phase (parallelization hook in C-1)
def _situation_prompts(situation):
    """(main, support) situation prompts. The support one always carries a clock."""
    situation_prompt = ""
    if situation:
        situation_setting = situation.get("SITUATION", "") + "\n" if "SITUATION" in situation else ""
        time_setting = situation.get("TIME", "")
        if time_setting:
            # Add a stronger directive when the datetime form is non-standard (fictional setting)
            is_standard = False
            try:
                datetime.strptime(time_setting, "%Y/%m/%d %H:%M:%S")
                is_standard = True
            except (ValueError, TypeError):
                pass
            if is_standard:
                situation_prompt = f"\n【状況】\n{situation_setting}現在は「{time_setting}」です。"
            else:
                situation_prompt = f"\n【重要な状況設定】\n{situation_setting}この会話では、現在の日時は「{time_setting}」として設定されています。会話履歴やシステム上の実際の日時に関わらず、必ずこの設定に従ってください。実際の日時には一切言及しないでください。"
        elif situation_setting.strip():
            situation_prompt = f"\n【状況】\n{situation_setting}"

    # Support-agent situation (Thinking / RAG Query Generator / Extract Date,
    # ...). Falls back to the current real date when the parent's TIME is
    # empty ("No Date"). Support agents need date awareness to judge
    # freshness ("recent" / "current") and generate meta-search date ranges even
    # when the main-response persona intentionally omits date grounding.
    _sup_sit = dict(situation or {})
    if not _sup_sit.get("TIME"):
        _sup_sit["TIME"] = datetime.now().strftime("%Y/%m/%d %H:%M:%S")
    _sup_setting = _sup_sit.get("SITUATION", "")
    _sup_setting = _sup_setting + "\n" if _sup_setting else ""
    _sup_time = _sup_sit["TIME"]
    try:
        datetime.strptime(_sup_time, "%Y/%m/%d %H:%M:%S")
        situation_prompt_support = f"\n【状況】\n{_sup_setting}現在は「{_sup_time}」です。"
    except (ValueError, TypeError):
        situation_prompt_support = f"\n【重要な状況設定】\n{_sup_setting}この会話では、現在の日時は「{_sup_time}」として設定されています。会話履歴やシステム上の実際の日時に関わらず、必ずこの設定に従ってください。実際の日時には一切言及しないでください。"
    return situation_prompt, situation_prompt_support


def _build_meta_searches(service_info, user_info, session_id, session_name, support_agent,
                         user_query, memories_selected, situation_prompt, query_vec, meta_search,
                         agent=None):
    """Retrieve metadata search info from the query.

    Preferred path: `support_agent["META_EXTRACT"]` + `meta_extract` tool —
    a single generic extraction call driven by the union of META_SEARCH
    conditions across all KNOWLEDGE/BOOK DATA entries. Legacy fallback:
    if only `EXTRACT_DATE` is registered, run the old date-only path.
    Output shape: `[{EXTRACTOR_name: values}]` (list-with-one-dict, mirroring
    the pre-generalization DATE shape so downstream consumers stay uniform).
    """
    if not meta_search:
        return [], {}

    if agent is not None and "META_EXTRACT" in support_agent:
        import DigiM_MetaSearch as _dmm
        rag_datas = []
        for kn in (list(agent.knowledge or []) + list(agent.book or [])):
            for d in (kn.get("DATA") or []):
                if isinstance(d, dict):
                    rag_datas.append(d)
        specs = _dmm.collect_extractor_specs(rag_datas)
        if not specs:
            return [], {}
        t_start = datetime.now()
        agent_file = dma.resolve_support_agent(
            support_agent["META_EXTRACT"], getattr(agent, "agent", None))
        add_info = {"Memories_Selected": memories_selected,
                    "Situation": situation_prompt,
                    "QueryVecs": [query_vec],
                    "ExtractorSpecs": specs}
        _, _, response, model_name, prompt_tokens, response_tokens = dmt.call_function_by_name(
            service_info, user_info, "meta_extract",
            session_id, session_name, agent_file, user_query, [], add_info)
        extracted = {}
        try:
            import json as _json
            parsed = dmu.extract_list_pattern(response)
            if parsed and isinstance(parsed, dict):
                extracted = parsed
            else:
                extracted = _json.loads(response.strip().strip("`").replace("json\n", "", 1))
        except Exception:
            try:
                import re as _re
                m = _re.search(r"\{.*\}", response, _re.S)
                if m:
                    import json as _json
                    extracted = _json.loads(m.group(0))
            except Exception:
                extracted = {}
        if isinstance(extracted.get("DATE"), list):
            extracted["DATE"] = dmu.merge_periods(extracted["DATE"])
        duration = round((datetime.now() - t_start).total_seconds(), 2)
        log = {"date": {"agent_file": agent_file, "model": model_name,
                        "extractor_specs": specs, "condition_list": extracted,
                        "llm_response": response, "prompt_token": prompt_tokens,
                        "response_token": response_tokens, "duration_sec": duration}}
        return [extracted], log

    if "EXTRACT_DATE" in support_agent:
        t_start = datetime.now()
        add_info = {"Memories_Selected": memories_selected, "Situation": situation_prompt, "QueryVecs": [query_vec]}
        agent_file = dma.resolve_support_agent(
            support_agent["EXTRACT_DATE"], getattr(agent, "agent", None))
        _, _, response, model_name, prompt_tokens, response_tokens = dmt.call_function_by_name(
            service_info, user_info, "extract_date",
            session_id, session_name, agent_file, user_query, [], add_info)
        date_list = dmu.merge_periods(dmu.extract_list_pattern(response))
        duration = round((datetime.now() - t_start).total_seconds(), 2)
        log = {"date": {"agent_file": agent_file, "model": model_name, "condition_list": date_list,
                        "llm_response": response, "prompt_token": prompt_tokens, "response_token": response_tokens,
                        "duration_sec": duration}}
        return [{"DATE": date_list}], log

    return [], {}

# SKILL orchestrator: BEFORE / AFTER runners around HABIT.
# ---------------------------------------------------------------------------
# A SKILL is an agent capability that runs inside one generation, so it never
# becomes a turn of its own — it has two places to go and a MERGE that says
# what happens to its output:
#   BEFORE — runs before the HABIT practice.
#            CONTEXT: wrapped as reference material and appended to user_query
#                     so the HABIT LLM and the RAG query generator see it.
#            PROMPT:  appended to user_query as-is (an instruction).
#            RECORD:  nothing injected; the call ran for its side effect.
#            The injected text stays out of the stored conversation; only
#            `prompt.skills[<name>]` keeps it, for Detail / Reference Info.
#   AFTER  — runs after the HABIT practice, on the answer of record.
#            REPLACE: the result becomes the answer. Several REPLACE skills are
#                     run as ONE post-processing pass where the tools allow it,
#                     since chaining them means one LLM round trip each.
#            APPEND:  shown after the answer under HEADER, recorded in
#                     `response.skills[<name>]` rather than in `response.text`
#                     so memory, digests and analytics keep seeing the answer.
#            RECORD:  recorded only; the answer is untouched.
# Flag skills (dma.FLAG_SKILLS) ride the same selection path but are not
# invoked: they come back under the "FLAGS" key and the caller turns their
# execution flag on instead.
# Selection is `slash_pick > manual > magic word > thinking`, deduped; each
# phase is then run in SKILL.ORDER so the embedding order is the author's.
def _collect_skill_selections(agent, thinking_result, slash_pick=None,
                                user_query="", manual_picks=None,
                                candidate_picks=None, thinking_decides=False):
    """Return {phase: [names]} using agent.skill_tools for phase lookup.

    Selection precedence (highest first, dedup preserves order):
      1. slash_pick               — explicit /command
      2. manual_picks              — the SKILL multiselect (explicit choice)
      3. SKILL.MAGIC_WORDS match   — auto-fire when a magic word is in the
                                     user's query (mirrors HABIT.MAGIC_WORDS)
      4. thinking_result["tools"]  — Thinking Agent judged based on the
                                     SKILL description

    `candidate_picks` are the picks that are only on because of their
    `SKILL.DEFAULT`. With `thinking_decides` they are suggestions rather than
    orders: Thinking has to keep one for it to run. A default-on tool used to
    fire on every single turn no matter what Thinking judged, which made the
    judgement cosmetic.
    """
    skill_tools = getattr(agent, "skill_tools", {}) or {}
    slash_names = [slash_pick] if slash_pick and slash_pick in skill_tools else []
    manual_names = [n for n in (manual_picks or []) if n in skill_tools]
    magic_names = []
    if user_query:
        for name, cfg in skill_tools.items():
            words = cfg.get("MAGIC_WORDS") or []
            if any(w and w in user_query for w in words):
                magic_names.append(name)
    thinking_names = [n for n in list((thinking_result or {}).get("tools") or [])
                       if n in skill_tools]
    # Thinking is asked what the turn needs in order to *answer*, so only a
    # BEFORE skill is a question it can rule on. An AFTER skill is output
    # policy, and a flag skill is kept out of the Thinking prompt entirely
    # (it has no registry entry to describe), so putting either up for
    # judgement would just switch it off on every turn.
    cand_names = set()
    if thinking_decides:
        cand_names = {n for n in (candidate_picks or [])
                       if n in skill_tools and n not in dma.FLAG_SKILLS
                       and dma.normalize_skill_phase(
                           (skill_tools.get(n) or {}).get("PHASE")) == "BEFORE"}
    forced = set(slash_names) | set(magic_names) | set(thinking_names)
    seen = set()
    ordered = []
    for n in slash_names + manual_names + magic_names + thinking_names:
        if n in seen or (n in cand_names and n not in forced):
            continue
        seen.add(n)
        ordered.append(n)
    out = {"BEFORE": [], "AFTER": [], "FLAGS": []}
    for n in ordered:
        # A flag skill has no registry entry, so routing it to a phase would
        # only produce an "[Error running SKILL:...]" result.
        if n in dma.FLAG_SKILLS:
            out["FLAGS"].append(n)
            continue
        out[dma.normalize_skill_phase((skill_tools.get(n) or {}).get("PHASE"))].append(n)
    for _phase in ("BEFORE", "AFTER"):
        out[_phase] = dma.sort_skill_names(out[_phase], skill_tools)
    return out


def _invoke_skill(*args, **kwargs):
    """`_call_skill` with how long it took in `meta["duration_sec"]`, so the
    time a skill adds to a turn can be analysed like a support agent's."""
    _t0 = time.perf_counter()
    _out, _exp, _meta = _call_skill(*args, **kwargs)
    _meta["duration_sec"] = round(time.perf_counter() - _t0, 3)
    return _out, _exp, _meta


def _call_skill(service_info, user_info, session_id, session_name,
                agent_file, skill_name, skill_input, add_info=None):
    """Call a registered tool by name.

    Returns `(text, export_contents, meta)`. `meta` carries the model and the
    token counts an LLM-backed tool reports, which used to be dropped here —
    a SKILL that calls a support agent then cost tokens nothing accounted for.
    Any exception is surfaced as an `[Error]` prefixed text so the caller can
    still complete the turn.
    """
    add_info = add_info or {}
    _meta = {"model": "", "prompt_token": 0, "response_token": 0, "error": False}
    try:
        result = dmt.call_function_by_name(
            service_info, user_info, skill_name,
            session_id, session_name, agent_file,
            skill_input, [], add_info,
        )
    except Exception as _e:
        _meta["error"] = True
        return f"[Error running SKILL:{skill_name}] {_e}", [], _meta
    if inspect.isgenerator(result):
        out_text = ""
        exp = []
        for tup in result:
            if not isinstance(tup, (list, tuple)):
                continue
            if len(tup) >= 3 and tup[2]:
                out_text += dmu.sanitize_text(str(tup[2]))
            if len(tup) >= 4 and tup[3] is not None:
                exp = tup[3]
        return out_text, exp, _meta
    if isinstance(result, (list, tuple)):
        n = len(result)
        # LLM tools return 6-tuples (svc, usr, text, model, ptok, rtok);
        # direct-action tools return 4-tuples (svc, usr, text, export).
        # Disambiguate by exact length so index 3 isn't mis-read as export.
        if n == 6:
            _meta["model"] = str(result[3] or "")
            _meta["prompt_token"] = _as_int(result[4])
            _meta["response_token"] = _as_int(result[5])
            return str(result[2] or ""), [], _meta
        if n >= 4:
            _, _, out_text, exp = result[:4]
            return str(out_text or ""), (exp or []), _meta
    return str(result), [], _meta


def _persona_skill_overrides(persona):
    """(names to add, names to take away) from the persona `skills` column."""
    names = [str(n).strip() for n in ((persona or {}).get("skills") or []) if str(n).strip()]
    return ([n for n in names if not n.startswith("-")],
            [n[1:].strip() for n in names if n.startswith("-") and n[1:].strip()])


def _strip_skill_block(text, name):
    return re.sub(r"\n?\[SKILL:%s BEGIN\].*?\[SKILL:%s END\]\n?" % (re.escape(name), re.escape(name)),
                  "", text or "", flags=re.DOTALL)


def _run_persona_skills(service_info, user_info, session, session_id, session_name, agent_file,
                        agent, persona, user_input, execution, rag_query_text=""):
    """A persona's own SKILLs, for this persona's answer only. The turn's
    BEFORE skills ran once, on the agent, before the personas fanned out;
    a persona may add skills nobody else runs, or take one of those away.
    Returns (user_input, execution) — the execution copied, so the other
    personas keep the turn's skill logs."""
    add, remove = _persona_skill_overrides(persona)
    if not (add or remove):
        return user_input, execution
    logs = dict(execution.get("_SKILL_CONTEXT_LOGS") or {})
    for name in remove:
        user_input = _strip_skill_block(user_input, name)
        logs.pop(name, None)
    question = dmt.strip_skill_wraps(execution.get("_META_QUERY_TEXT") or rag_query_text or user_input)
    who = (persona or {}).get("name") or (persona or {}).get("persona_id") or ""
    for name in add:
        if name in logs:
            continue    # already ran for the whole turn
        cfg = (getattr(agent, "skill_tools", {}) or {}).get(name) or {"PHASE": "BEFORE", "MERGE": "CONTEXT",
                                                                       "AS_REFERENCE": True}
        if dma.normalize_skill_phase(cfg.get("PHASE")) != "BEFORE":
            import logging as _lg_ps
            _lg_ps.getLogger(__name__).warning("persona %s: SKILL %s is not a BEFORE skill; persona skills run before the answer only",
                           who, name)
            continue
        dmmsg.skill(session, [name], "BEFORE", service_info)
        out, exp, meta = _invoke_skill(service_info, user_info, session_id, session_name,
                                       agent_file, name, question, add_info=dict(cfg.get("ARGS_HINT") or {}))
        merge = cfg.get("MERGE") or "CONTEXT"
        wrapped = ""
        if out and not meta.get("error"):
            wrapped = (dmt.wrap_skill_context(name, out, cfg.get("HEADER"), exp) if merge == "CONTEXT"
                       else dmt.wrap_skill_prompt(name, out, cfg.get("HEADER")) if merge == "PROMPT" else "")
        if wrapped:
            user_input = f"{user_input}\n{wrapped}"
        logs[name] = {"phase": "BEFORE", "merge": merge, "order": cfg.get("ORDER"),
                      "header": cfg.get("HEADER") or "", "as_reference": bool(cfg.get("AS_REFERENCE", True)),
                      "raw": out, "wrapped": wrapped, "export_contents": exp or [], "input": question,
                      "model": meta.get("model", ""), "prompt_token": meta.get("prompt_token", 0),
                      "response_token": meta.get("response_token", 0),
                      "duration_sec": meta.get("duration_sec"), "error": bool(meta.get("error")),
                      "persona": who}
    return user_input, dict(execution, _SKILL_CONTEXT_LOGS=logs)


def _as_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _run_replace_skills(service_info, user_info, session_id, session_name,
                         agent_file, agent, names, body):
    """Run the REPLACE skills as ONE post-processing step over `body`.

    Returns `(new_body, logs)`. Whatever the skills do, the answer is split,
    written and recorded once, so the turn carries a single rewrite instead of
    one per skill and the chat never shows an intermediate version.

    The LLM calls are still one per skill, because each tool owns its own
    prompt. Sharing a single call needs the tools to expose their instructions
    so they can be merged, which is only decidable once a second REPLACE tool
    exists — until then the chain is what keeps the result correct, since each
    skill must see what the previous one produced.
    """
    _logs = {}
    _text = body
    for _sk in names:
        _cfg_sk = agent.skill_tools.get(_sk) or {}
        _out, _exp, _meta = _invoke_skill(
            service_info, user_info, session_id, session_name,
            agent_file, _sk, _text, add_info=(_cfg_sk.get("ARGS_HINT") or {}),
        )
        _failed = (not _out) or _meta.get("error") or _out.startswith("[Error running SKILL:")
        if _failed:
            import logging as _lg_rw
            _lg_rw.getLogger(__name__).warning(
                f"[skill:{_sk}] REPLACE skipped; answer left as it was")
        _logs[_sk] = {
            "phase": "AFTER",
            "merge": "REPLACE",
            "order": _cfg_sk.get("ORDER"),
            "header": "",
            "applied": not _failed,
            "chars_in": len(_text),
            "chars_out": 0 if _failed else len(_out.rstrip()),
            "export_contents": _exp or [],
            "model": _meta.get("model", ""),
            "prompt_token": _meta.get("prompt_token", 0),
            "response_token": _meta.get("response_token", 0),
            "duration_sec": _meta.get("duration_sec"),
            "error": bool(_meta.get("error")),
        }
        if not _failed:
            _text = _out.rstrip()
    return _text, _logs


def _saved_answer(session, seq):
    """(sub_seq, text) of the turn's answer of record — the last LLM entry.

    Taken from the saved history rather than the chain's return value because
    citation injection happens while the entry is written, so only the stored
    text is what the user actually sees.
    """
    _turn = (session.get_history() or {}).get(str(seq)) or {}
    _llm = [k for k, v in _turn.items()
            if str(k).isdigit() and isinstance(v, dict)
            and (v.get("setting") or {}).get("type") == "LLM"]
    if not _llm:
        return None, ""
    _k = max(_llm, key=lambda n: int(n))
    return _k, ((_turn[_k].get("response") or {}).get("text") or "")


# B-4: Run Thinking Agent (analyze the question and decide execution parameters)
def _run_thinking_agent(service_info, user_info, session_id, session_name,
                        support_agent, agent, user_query, digest_text, situation_prompt,
                        previous_thinking=None, web_search_preview="", web_search_max=1):
    """Run Thinking Agent and return the decision JSON and logs.

    When called inside a multi-turn Thinking loop (`MAX_THINKING_TURNS>1`),
    `previous_thinking` carries the prior turn's decision dict and
    `web_search_preview` carries the raw text of the mid-loop preview
    search (empty on turn 1). Both are injected into the Thinking prompt
    via `{PreviousThinking}` / `{WebSearchPreview}` placeholders so the
    agent can reconsider its judgement in light of what a search would
    actually surface."""
    import json as _json
    if "THINKING" not in support_agent:
        return {}, {}
    t_start = datetime.now()

    # Format the habit list. When a HABIT entry defines PURPOSE (short prose
    # describing when to choose it), pass that to Thinking as the primary
    # signal — MAGIC_WORDS remain the user-facing trigger phrases but they
    # are terse and don't describe when the habit is appropriate. Fall back
    # to MAGIC_WORDS so HABIT entries authored before PURPOSE existed keep
    # working unchanged.
    habit_info = ""
    for habit_key, habit_val in agent.habit.items():
        _purpose = (habit_val.get("PURPOSE") or "").strip()
        if _purpose:
            habit_info += f"- {habit_key}: {_purpose}\n"
        else:
            desc = ", ".join(habit_val.get("MAGIC_WORDS", []))
            habit_info += f"- {habit_key}: {desc}\n"

    # Format the book list. When a BOOK entry defines PURPOSE (short prose
    # describing when to consult it), pass that to Thinking so RAG_NAME alone
    # isn't the only judgement signal — otherwise fall back to the name only
    # so BOOK entries authored before PURPOSE existed keep working unchanged.
    book_info = ""
    for book in (agent.book or []):
        _purpose = (book.get("PURPOSE") or "").strip()
        if _purpose:
            book_info += f"- {book['RAG_NAME']}: {_purpose}\n"
        else:
            book_info += f"- {book['RAG_NAME']}\n"

    # Format the tool list. SKILL.TOOL_LIST filtered against the registry so
    # Thinking sees name + description in the same `- name: purpose` shape as
    # Habit / Book. When THINKING_TARGETS.tools is on and Thinking picks any
    # tools, downstream forces habit=TOOL_PICK so the picked tools flow through
    # the engine-agnostic dispatcher.
    tool_info = ""
    _tool_names = list((getattr(agent, "skill", {}) or {}).get("TOOL_LIST") or [])
    if _tool_names:
        try:
            import DigiM_ToolRegistry as _dmtr
            for _t in _dmtr.list_tools(_tool_names):
                _desc = (_t.get("description") or "").strip().replace("\n", " ")
                tool_info += f"- {_t['name']}: {_desc}\n"
        except Exception:
            for _n in _tool_names:
                tool_info += f"- {_n}\n"

    # Serialize previous_thinking for the LLM (compact reasoning + key
    # decisions — the full raw dict is noisy). Falls back to empty when
    # this is the first turn.
    _prev_snippet = ""
    if previous_thinking and isinstance(previous_thinking, dict):
        _keep = ("reasoning", "habit", "web_search", "web_search_engine",
                 "web_search_query", "web_search_scope", "web_search_axis",
                 "web_search_candidates", "web_search_aspects", "rag_query_gene", "rag_query_hint",
                 "rag_query_generators", "books", "tools", "sufficient")
        _prev_snippet = _json.dumps(
            {k: previous_thinking[k] for k in _keep if k in previous_thinking},
            ensure_ascii=False, indent=2)

    # RAG query generators Thinking may pick: the RANDOM ones (FIXED ones
    # always run). Only advertised when there is a choice to make.
    _, _rag_pool = _rag_query_generator_pools(support_agent, getattr(agent, "agent", None))
    _rag_generators = [r for r, _ in _rag_pool]
    rag_gen_info = _build_rag_generator_info(_rag_generators) if len(_rag_generators) > 1 else ""

    add_info = {
        "Situation": situation_prompt,
        "DigestText": digest_text,
        "HabitInfo": habit_info,
        "BookInfo": book_info,
        "ToolInfo": tool_info,
        "RagGenInfo": rag_gen_info,
        "RagGenMax": _rag_generator_max_calls(agent, support_agent),
        "PreviousThinking": _prev_snippet,
        "WebSearchPreview": web_search_preview or "",
        "WebSearchMax": web_search_max,
    }
    agent_file = dma.resolve_support_agent(
        support_agent["THINKING"], getattr(agent, "agent", None))
    _, _, response, model_name, prompt_tokens, response_tokens = dmt.call_function_by_name(
        service_info, user_info, "thinking_agent",
        session_id, session_name, agent_file, user_query, [], add_info)

    # Extract JSON from the response
    result = {}
    reasoning = response
    try:
        # If a ```json ... ``` block exists, extract its content
        import re
        json_match = re.search(r'```json\s*(.*?)\s*```', response, re.DOTALL)
        json_str = json_match.group(1) if json_match else response
        result = _json.loads(json_str)
        reasoning = result.get("reasoning", response)
    except (_json.JSONDecodeError, AttributeError):
        pass

    duration = round((datetime.now() - t_start).total_seconds(), 2)
    log = {
        "agent_file": agent_file, "model": model_name,
        "reasoning": reasoning, "result": result,
        "prompt_token": prompt_tokens, "response_token": response_tokens,
        "duration_sec": duration
    }
    return result, log

# Phase 6/7: Resolve chain.PERSONAS into a list of real persona dicts
# WEB_UI: use in_personas (currently selected in the UI) as-is
# THINKING: read pre-selected results from execution["_THINKING_RESULT"]["personas"] (chosen by PersonaSelector)
# list: resolve the persona_id list via DigiM_AgentPersona
def _resolve_step_personas(chain_personas, in_personas, in_agent_file, execution=None):
    if not chain_personas:
        return []
    if isinstance(chain_personas, str):
        upper = chain_personas.upper()
        if upper == "WEB_UI":
            return list(in_personas or [])
        if upper == "THINKING":
            # Reference the list finalized by the persona selection at the Practice head
            thinking = (execution or {}).get("_THINKING_RESULT", {}) or {}
            picked = thinking.get("personas") or []
            if picked:
                return list(picked)
            # Fallback: UI selection. Capped when the selector ran and came back
            # empty: with everyone selected by default, a failed pick would
            # otherwise have the whole ORG answer.
            fallback = list(in_personas or [])
            if "personas_selected_ids" in thinking:
                fallback = fallback[:int((execution or {}).get("MAX_PERSONAS") or system_setting_dict.get("MAX_PERSONAS", 3))]
            return fallback
        return []
    if isinstance(chain_personas, list):
        try:
            import DigiM_AgentPersona as dap
        except Exception:
            return []
        try:
            all_p = dap.load_personas(template_agent=in_agent_file)
        except Exception:
            return []
        by_id = {p.get("persona_id"): p for p in all_p}
        return [by_id[pid] for pid in chain_personas if pid in by_id]
    return []


# How the personas of a multi-persona step answer:
#   INDEPENDENT  in parallel, none sees the others (default)
#   SEE_OTHERS   one by one, each reading the answers already given
#   DISCUSSION   in rounds, each speaking to what was said so far
#   FREE_TALK    a discussion with no fixed order: each next speaker is drawn
#                at random, weighted by how close they are to the theme
PERSONAS_MODES = ("INDEPENDENT", "SEE_OTHERS", "DISCUSSION", "FREE_TALK")
DISCUSSION_MAX_ROUNDS_LIMIT = 10
FREE_TALK_MAX_REMARKS_LIMIT = 30
SPEAKER_BIAS_LIMIT = 3.0
# Someone named in the last remark answers next this often, as in a real
# conversation; how close they are to the theme does not matter for that.
_ADDRESSED_SHARE = 0.6
DEFAULT_DISCUSSION_RULES = (
    "- 前の発言者の主張に具体的に触れてから、自分の考えを述べる（賛成・反対・補足のどれかをはっきりさせる）\n"
    "- 同意だけで終わらせない。違う視点や見落としがあれば指摘する\n"
    "- すでに出た内容を繰り返さない\n"
    "- 1回の発言は短く（300字程度まで）\n"
    "- 人ではなく主張に対して反論する"
)


def personas_mode(execution):
    mode = str((execution or {}).get("PERSONAS_MODE") or "").strip().upper()
    return mode if mode in PERSONAS_MODES else "INDEPENDENT"


def _number(execution, key, default, lo, hi, cast=int):
    try:
        value = cast(execution.get(key) if execution.get(key) is not None else default)
    except (TypeError, ValueError):
        value = default
    return max(lo, min(value, hi)) if hi is not None else max(lo, value)


def _budget_and_rules(execution):
    budget = _number(execution, "DISCUSSION_MAX_TOKENS", 0, 0, None)
    # Unset means the built-in rules; an empty string means none.
    rules = execution.get("DISCUSSION_RULES")
    return budget, DEFAULT_DISCUSSION_RULES if rules is None else str(rules).strip()


def discussion_settings(execution):
    """(rounds, token budget for the whole discussion — 0 is none, ground rules)."""
    execution = execution or {}
    return (_number(execution, "DISCUSSION_MAX_ROUNDS", 2, 1, DISCUSSION_MAX_ROUNDS_LIMIT),) + _budget_and_rules(execution)


def free_talk_settings(execution):
    """(remarks, token budget — 0 is none, ground rules, speaker bias)."""
    execution = execution or {}
    return ((_number(execution, "DISCUSSION_MAX_REMARKS", 6, 2, FREE_TALK_MAX_REMARKS_LIMIT),)
            + _budget_and_rules(execution)
            + (_number(execution, "DISCUSSION_SPEAKER_BIAS", 1.0, 0.0, SPEAKER_BIAS_LIMIT, float),))


def _theme_affinity(personas, query):
    """How close each persona is to the question, as z-scores within the group:
    the embedding of the question against what each persona is for. Zeros
    (everyone alike) when it cannot be measured."""
    import numpy as _np
    texts = [f"{p.get('name', '')}: {p.get('purpose') or p.get('act') or (p.get('character_text') or '')[:200]}"
             for p in personas]
    try:
        vecs = _np.array(dmu.embed_texts_batch([(query or " ").replace("\n", " ")] + texts), dtype=float)
        vecs /= _np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
        sims = vecs[1:] @ vecs[0]
    except Exception as _e:
        import logging as _lg_aff
        _lg_aff.getLogger(__name__).warning(f"speaker affinity unavailable, speakers drawn evenly: {_e}")
        return [0.0] * len(personas)
    std = float(sims.std())
    return [0.0] * len(personas) if std < 1e-6 else [float(x) for x in (sims - sims.mean()) / std]


def _speaker_odds(personas, affinity, bias, last):
    """Probability of each persona speaking next. The last speaker sits out,
    and whoever it named is likely to answer."""
    import math as _math
    odds, named = [], []
    for p, z in zip(personas, affinity):
        me = bool(last) and p.get("persona_id") == last.get("persona_id")
        odds.append(0.0 if me else _math.exp(bias * z))
        named.append(not me and bool(last) and bool(p.get("name")) and p["name"] in (last.get("text") or ""))
    rest = [0.0 if n else w for w, n in zip(odds, named)]
    if any(named) and sum(rest):
        share_named = [_ADDRESSED_SHARE / sum(named) if n else 0.0 for n in named]
        share_rest = [(1 - _ADDRESSED_SHARE) * w / sum(rest) for w in rest]
        return [a + b for a, b in zip(share_named, share_rest)]
    total = sum(odds) or 1.0
    return [w / total for w in odds]


def _run_personas(personas, execution, run, count_tokens, query=""):
    """Run a turn's personas by PERSONAS_MODE and yield each finished answer.
    run(index, persona, others, discussion) -> {"persona_id", "persona_name", "text", ...};
    `index` numbers the answers (one sub_seq each), so a discussion has more
    of them than there are personas."""
    mode = personas_mode(execution)
    names = [p.get("name", "") for p in personas]
    if mode == "FREE_TALK":
        remarks, budget, rules, bias = free_talk_settings(execution)
        affinity = _theme_affinity(personas, query)
        rng = random.Random()
        said, spent = [], 0
        for k in range(1, remarks + 1):
            # Checked before each remark: the first always runs, and no remark
            # is cut off halfway.
            if budget and spent >= budget:
                return
            odds = _speaker_odds(personas, affinity, bias, said[-1] if said else None)
            p = rng.choices(personas, weights=odds)[0]
            others = [dict(r, self=r.get("persona_id") == p.get("persona_id")) for r in said]
            rec = run(len(said), p, others, {
                "free": True, "remark": k, "remarks": remarks, "participants": names, "rules": rules,
                # Kept with the remark, so how bias shaped the order can be read back.
                "odds": {n: round(o, 3) for n, o in zip(names, odds)}})
            rec["remark"] = k
            said.append(rec)
            spent += count_tokens(rec.get("text") or "")
            yield rec
        return
    if mode == "INDEPENDENT":
        workers = min(len(personas), max(1, int(system_setting_dict.get("MAX_PARALLEL_PERSONAS", 4))))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(run, i, p, None, None) for i, p in enumerate(personas)]
            for fut in as_completed(futures):
                yield fut.result()
        return
    if mode == "SEE_OTHERS":
        said = []
        for i, p in enumerate(personas):
            rec = run(i, p, [dict(r) for r in said], None)
            said.append(rec)
            yield rec
        return
    rounds, budget, rules = discussion_settings(execution)
    said, spent = [], 0
    for rnd in range(1, rounds + 1):
        for p in personas:
            # Checked before each answer: the first always runs, and no answer
            # is cut off halfway.
            if budget and spent >= budget:
                return
            others = [dict(r, self=r.get("persona_id") == p.get("persona_id")) for r in said]
            rec = run(len(said), p, others, {"round": rnd, "rounds": rounds,
                                             "participants": names, "rules": rules})
            rec["round"] = rnd
            said.append(rec)
            spent += count_tokens(rec.get("text") or "")
            yield rec


def _consume_uploads(paths):
    """Remove the uploads a multi-persona step copied instead of moving, as the
    move of a single answer would have (TEMP_MOVE_FLG=Y). Only files under
    TEMP_FOLDER: an earlier step's output in the session folder must stay."""
    if dms.temp_move_flg != "Y":
        return
    root = os.path.realpath(temp_folder_path)
    for p in paths or []:
        rp = os.path.realpath(str(p))
        if rp.startswith(root + os.sep) and os.path.isfile(rp):
            try:
                os.remove(rp)
            except OSError:
                pass


def _usable(records):
    return [r for r in records or [] if r.get("text") and not str(r["text"]).startswith("[ERROR]")]


# What a persona reads of the turn so far. Only the final prompt gets it: the
# stored question, RAG and memory keep the user's words alone.
def _turn_others_text(others, discussion=None, me=""):
    said = _usable(others)
    if not discussion:
        if not said:
            return ""
        return ("\n\n[このターンで先に答えた他のメンバーの発言 — あなたの発言ではない]\n"
                + "\n\n".join(f"- {r.get('persona_name') or '?'}:\n{r['text']}" for r in said)
                + "\n\n上の発言を読んだうえで、あなた自身の考えを答えてください。賛成・反対・補足をするときは誰の発言かを示し、"
                  "すでに出た内容は繰り返さないでください。\n")
    free = bool(discussion.get("free"))
    members = "、".join(discussion.get("participants") or [])
    if free:
        now, last = discussion.get("remark", 1), discussion.get("remarks", 1)
        text = (f"\n\n[自由討論 — {now}番目の発言 / 最大{last}発言]\n"
                f"上の質問について、参加者（{members}）で自由に議論しています。話す順番は決まっていません。あなたは {me} です。\n")
    else:
        now, last = discussion.get("round", 1), discussion.get("rounds", 1)
        text = (f"\n\n[ディスカッション — {now}巡目 / 全{last}巡]\n"
                f"上の質問について、参加者（{members}）で議論しています。あなたは {me} です。\n")
    if discussion.get("rules"):
        text += f"\n[グラウンドルール]\n{discussion['rules']}\n"
    if said:
        text += "\n[ここまでの発言]\n" + "\n\n".join(
            f"- {('あなた（' + me + '）') if r.get('self') else (r.get('persona_name') or '?')}"
            f"{'' if free else '（' + str(r.get('round', 1)) + '巡目）'}:\n{r['text']}"
            for r in said) + "\n"
    text += ("\n" + ("あなたが最初の発言者です。質問に対するあなたの考えを述べてください。" if not said
                      else ("これが最後の発言です。" if free else "これが最後の巡です。")
                      + "議論を踏まえて、あなたの結論を述べてください。" if now >= last
                      else "ここまでのやり取りを受けて発言してください。特定の人に聞きたいことがあれば、名前で呼びかけてかまいません。"
                      if free else "ここまでのやり取りを受けて、あなたの番の発言をしてください。") + "\n")
    return text


# Phase 6: build user input in include_query form ([Each persona's previous responses] + [Current question])
def _format_persona_responses_as_query(persona_responses, user_query):
    blobs = []
    for r in persona_responses:
        name = r.get("persona_name") or "?"
        text = r.get("text") or ""
        if text:
            blobs.append(f"- {name}:\n{text}")
    if not blobs:
        return user_query
    return ("[前回の各ペルソナの回答]\n" + "\n\n".join(blobs)
            + "\n\n[今回の質問]\n" + (user_query or ""))


# Phase 6: Apply the PERSONA_MERGE strategy and return the merged text
# methods: "summary" / "concat" / "first" / "include_query" / "none"
def _apply_persona_merge(merge_method, persona_responses, user_query, merge_level,
                        service_info, user_info, session_id, session_name, support_agent):
    method = (merge_method or "summary").lower()
    if method == "first":
        return persona_responses[0].get("text", "") if persona_responses else ""
    if method in ("concat", "none"):
        return "\n\n".join(
            f"【{r.get('persona_name','?')}】\n{r.get('text','')}"
            for r in persona_responses if r.get("text")
        )
    if method == "include_query":
        return _format_persona_responses_as_query(persona_responses, user_query)
    if method == "summary":
        merge_agent = (support_agent or {}).get("PERSONA_MERGE", "agent_64PersonaMerge.json")
        try:
            _, _, merged, _, _, _ = dmt.call_function_by_name(
                service_info, user_info, "dialog_persona_merge",
                session_id, session_name,
                merge_agent, user_query, persona_responses, summary_level=merge_level,
            )
            return merged
        except Exception as e:
            import logging as _logging
            _logging.getLogger(__name__).warning(f"persona_merge failed (falling back to concat): {e}")
            return "\n\n".join(
                f"【{r.get('persona_name','?')}】\n{r.get('text','')}"
                for r in persona_responses if r.get("text")
            )
    return ""


# Run digest generation / save / unlock in the background
def _run_digest_background(session, service_info, user_info, session_id, session_name,
                            support_agent, memories_selected,
                            seq, sub_seq, cfg, unlock_on_complete=True,
                            parent_agent_data=None):
    try:
        # Runs on a background thread, so the caller's `agent` object is not
        # in scope — the parent data needed for SUPPORT_AGENT.INHERIT is
        # passed in explicitly. This thread also owns the UNLOCK, so an
        # exception here would strand the session as LOCKED.
        dialog_digest_agent_file = dma.resolve_support_agent(
            support_agent.get("DIALOG_DIGEST", ""), parent_agent_data)
        add_info = {}
        add_info["Memories_Selected"] = memories_selected
        timestamp_digest_start = str(datetime.now())
        _, _, digest_response, digest_model_name, _, digest_response_tokens = dmt.call_function_by_name(
            service_info, user_info, "dialog_digest",
            session_id, session_name, dialog_digest_agent_file, "", [], add_info)
        timestamp_digest = str(datetime.now())
        digest_vec_file = ""
        if cfg["memory_similarity"]:
            digest_vec = dmu.embed_text(digest_response.replace("\n", ""))
            digest_vec_file = session.save_vec_file(str(seq), str(sub_seq), "digest", digest_vec)
        digest_chat_dict = {
            "agent_file": dialog_digest_agent_file, "model": digest_model_name,
            "role": "assistant",
            "timestamp_start": timestamp_digest_start, "timestamp": timestamp_digest,
            "token": digest_response_tokens, "text": digest_response,
            "vec_file": digest_vec_file
        }
        session.save_history_batch(str(seq), {str(sub_seq): {"digest": digest_chat_dict}})
    except Exception as e:
        import logging
        # Full traceback so the actual cause (e.g. missing SUPPORT_AGENT file) is visible.
        logging.getLogger(__name__).exception(f"Background digest generation failed: {e}")
        # Mirror to per-session + global rotated error logs so this isn't swallowed silently.
        _ctx = {"phase": "digest_background", "session_id": session_id,
                "session_name": session_name, "seq": seq, "sub_seq": sub_seq,
                "dialog_digest_agent_file": (support_agent or {}).get("DIALOG_DIGEST", "")}
        try:
            dms.save_global_error_log(e, context=_ctx)
        except Exception:
            pass
        try:
            session.save_error_log(e, context=_ctx)
        except Exception:
            pass
    finally:
        if unlock_on_complete:
            session.save_status("UNLOCKED")

# Unlock once this session's digest threads are done, without holding up the
# caller. Skipped when something already unlocked (an error or a cancel), so
# its message is not wiped.
def _unlock_after_digests(session):
    _pending = djr.alive_threads(session.session_id, "digest")

    def _unlock():
        if session.get_status() == "LOCKED":
            session.save_status("UNLOCKED")

    if not _pending:
        _unlock()
        return

    def _wait():
        try:
            for _t in _pending:
                _t.join()
        finally:
            _unlock()

    threading.Thread(target=_wait, daemon=True).start()

# Function for one-shot execution
def DigiMatsuExecute(service_info, user_info, session_id, session_name, agent_file, model_type="LLM",
                     sub_seq=1, user_input="", contents=[], situation={}, overwrite_items={},
                     add_knowledge=[], prompt_temp_cd="", execution={}, seq_limit="", sub_seq_limit="",
                     persona=None, rag_query_text=""):
    export_files = []
    output_reference = {}
    timestamp_begin = str(datetime.now())
    timestamp_log = "[01.Execution start (session setup)]" + str(datetime.now()) + "<br>"

    # B-2: Load execution settings
    cfg = _parse_execution_settings(execution)

    # Declare the session
    _session_base_path = execution.get("_SESSION_BASE_PATH", "")
    session = dms.DigiMSession(session_id, session_name, base_path=_session_base_path)
    # seq prefers execution["_SEQ_OVERRIDE"] when set (avoids races during multi-persona parallel execution)
    _seq_override = execution.get("_SEQ_OVERRIDE")
    if _seq_override is not None:
        seq = _seq_override
    else:
        seq = session.get_seq_history() + 1 if sub_seq == 1 else session.get_seq_history()
    # A persona answers from the conversation as it stood before the turn.
    # The others save into the same seq as they finish, so whoever started
    # later read their answers (and lost the digest, which comes from the
    # newest seq). Its own earlier steps in the turn stay.
    if execution.get("_PERSONA_TURN"):
        _me = (persona or {}).get("persona_id", "")
        _hist = dict(session.chat_history_dict or {})
        _cur = _hist.pop(str(seq), None)
        # In a discussion its own earlier remarks are in the transcript it is
        # given; read again from memory they would come twice.
        if _cur and not execution.get("_DISCUSSION"):
            _own = {k: v for k, v in _cur.items()
                    if k == "SETTING" or ((v or {}).get("setting") or {}).get("persona_id") == _me}
            if len(_own) > 1:
                _hist[str(seq)] = _own
        session._refresh_history_cache(_hist)

    # Declare the agent (apply persona override if specified)
    timestamp_log += "[02.Agent setup start]" + str(datetime.now()) + "<br>"
    agent = dma.DigiM_Agent(agent_file, persona=persona)
    dma.apply_overwrite(agent, overwrite_items)
    # A persona with its own engine answers with it, whatever the run picked.
    _persona_engine = dma.apply_persona_engine(agent, agent_file, persona)
    # ... and with its own SKILLs on top of (or instead of) the turn's.
    user_input, execution = _run_persona_skills(service_info, user_info, session, session_id, session_name,
                                                agent_file, agent, persona, user_input, execution,
                                                rag_query_text)

    # Build content context
    contents_context = ""
    contents_records = []
    image_files = {}
    if contents:
        timestamp_log += "[03.Content-context loading start]" + str(datetime.now()) + "<br>"
        contents_context, contents_records, image_files = agent.set_contents_context(
            seq, sub_seq, contents, cache=execution.get("_CONTENTS_CACHE"))

    user_query = user_input + contents_context
    digest_text = ""
    model_name = agent.agent["ENGINE"][model_type]["MODEL"]
    tokenizer = agent.agent["ENGINE"][model_type]["TOKENIZER"]
    query_tokens = dmu.count_token(tokenizer, model_name, user_query)
    system_tokens = dmu.count_token(tokenizer, model_name, agent.system_prompt)

    # Set up the situation
    timestamp_log += "[04.Situation setup]" + str(datetime.now()) + "<br>"
    situation_prompt, situation_prompt_support = _situation_prompts(situation)

    # Read the conversation digest
    if cfg["memory_use"]:
        timestamp_log += "[05.Conversation-digest loading start]" + str(datetime.now()) + "<br>"
        if session.chat_history_active_dict:
            if seq_limit or sub_seq_limit:
                _, _, chat_history_digest_dict = session.get_history_digest(seq_limit, sub_seq_limit)
            else:
                _, _, chat_history_digest_dict = session.get_history_max_digest()
            if chat_history_digest_dict:
                digest_text = "会話履歴のダイジェスト:\n" + chat_history_digest_dict["text"] + "\n---\n"

    # Read the Thinking log (when passed through via Practice)
    thinking_log = execution.get("_THINKING_LOG", {})

    # Run web search
    web_context = ""
    web_search_log = {}
    # A CONTEXT-phase WebSearch SKILL has already run and appended its result
    # to user_query by this point. Firing the built-in path too would mean a
    # second paid API call whose search_text is polluted by the first result,
    # and two reference blocks in the prompt. The SKILL path wins (it carries
    # PHASE + ARGS_HINT), so skip the built-in one and say so in the log.
    _ctx_skill_logs = execution.get("_SKILL_CONTEXT_LOGS") or {}
    _ws_skill_names = [n for n in _ctx_skill_logs
                       if n == "WebSearch" or str(n).startswith("WebSearch_")]
    if cfg["web_search"] and _ws_skill_names:
        web_search_log = {
            "skipped_reason": "A CONTEXT SKILL web search already ran this turn",
            "skipped_by": _ws_skill_names,
        }
        timestamp_log += ("[06.Web search skipped — SKILL "
                          + ", ".join(_ws_skill_names) + " already ran]"
                          + str(datetime.now()) + "<br>")
    if cfg["web_search"] and not _ws_skill_names:
        # Prefer the Thinking-generated web search query (and themes), if any
        _thinking_result = execution.get("_THINKING_RESULT", {})
        _ws_plan = dmt.plan_web_search(
            user_query, _thinking_result, digest_text, situation_prompt, situation_prompt_support,
            dmt.web_search_max_queries(cfg["web_search_max_queries"]))
        search_text = dmt.plan_search_text(_ws_plan)
        _ws_plan_log = {}
        _st = (dmmsg.status(session, "web_search_multi", service_info, count=len(_ws_plan))
               if len(_ws_plan) > 1 else dmmsg.status(session, "web_search_start", service_info))
        yield service_info, user_info, "[STATUS]" + _st, [], []
        timestamp_log += "[06.Web search start]" + str(datetime.now()) + "<br>"
        _setting = system_setting_dict
        web_engine = cfg["web_search_engine"] or _setting.get("WEB_SEARCH_DEFAULT", "Perplexity")
        _web_model_map = {
            "Perplexity": _setting.get("PERPLEXITY_MODEL", "sonar"),
            "OpenAI": _setting.get("OPENAI_SEARCH_MODEL", "gpt-4.1-mini"),
            "AzureOpenAI": _setting.get("AZURE_OPENAI_SEARCH_MODEL", ""),
            "Bedrock": _setting.get("BEDROCK_SEARCH_MODEL", ""),
            "Google": _setting.get("GOOGLE_SEARCH_MODEL", "gemini-2.5-flash"),
        }
        web_model = _web_model_map.get(web_engine, "")
        # Multi-turn Thinking's preview action stashes a completed search
        # here. Reuse it when the engine + search_text match to avoid a
        # duplicate API call (the same query would return the same result
        # anyway, and Web search is the most expensive step in the pipeline).
        _wsc = execution.get("_WEB_SEARCH_CACHE") or {}
        _cache_hit = (_wsc.get("engine") == web_engine
                      and _wsc.get("search_text") == search_text
                      and _wsc.get("result_text") is not None)
        if _cache_hit:
            web_result_text = _wsc["result_text"]
            export_urls = _wsc.get("urls") or []
            web_duration = float(_wsc.get("duration_sec") or 0.0)
            _ws_plan_log = _wsc.get("plan") or {}
        else:
            t_web_start = datetime.now()
            if len(_ws_plan) > 1:
                web_result_text, export_urls, _ws_searches = dmt.run_web_search_plan(
                    service_info, user_info, session_id, session_name, agent_file,
                    _ws_plan, engine=web_engine)
                _ws_plan_log = dict(dmt.plan_log(_ws_plan, _thinking_result), searches=_ws_searches)
            else:
                _, _, web_result_text, export_urls = dmt.call_function_by_name(
                    service_info, user_info, "WebSearch",
                    session_id, session_name, agent_file, search_text, [], {}, engine=web_engine)
            web_duration = round((datetime.now() - t_web_start).total_seconds(), 2)
        # Guardrails around the raw search text — LLMs tend to over-defer to
        # large chunks of external text (tone drifts, conversation context is
        # forgotten). Wrapping the snippet with "this is reference material,
        # your persona and the running dialogue take priority" measurably
        # improves grounding, at a cost of a few dozen prompt tokens.
        # Toggleable via cfg["web_search_guardrail"] — off passes the raw
        # snippet through unwrapped, for callers who want the search result
        # to speak for itself.
        if cfg.get("web_search_guardrail", True):
            web_context = (
                "\n[Reference material — Web search result (start)]\n"
                + dmt.WEB_SEARCH_BLOCK_RULES +
                "---\n"
                + dmt.web_search_material(web_result_text, export_urls) +
                "\n---\n[Reference material END]\n"
            )
        else:
            web_context = "\n" + web_result_text + "\n"
        web_search_log = {"engine": web_engine, "model": web_model, "duration_sec": web_duration, "search_text": search_text, "urls": export_urls, "web_context": web_context}
        if _ws_plan_log:
            web_search_log["plan"] = _ws_plan_log
        timestamp_log += f"[06.Web search done ({web_engine}/{web_model}, {web_duration}s)]" + str(datetime.now()) + "<br>"

    # CONTEXT SKILLs that returned URL export_contents get merged into
    # web_search_log["urls"] so citation_inject and the "Reference URLs"
    # display treat them exactly like the built-in Web Search flow.
    _skill_ctx_from_exec = execution.get("_SKILL_CONTEXT_LOGS") or {}
    if _skill_ctx_from_exec:
        _merged_urls = list(web_search_log.get("urls") or [])
        for _sk_name, _sk_log in _skill_ctx_from_exec.items():
            for _u in (_sk_log.get("export_contents") or []):
                if isinstance(_u, dict) and _u.get("url"):
                    _merged_urls.append({"title": _u.get("title", ""), "url": _u.get("url"),
                                          "source": f"SKILL:{_sk_name}"})
                elif isinstance(_u, str) and _u.startswith("http"):
                    _merged_urls.append({"title": "", "url": _u,
                                          "source": f"SKILL:{_sk_name}"})
        if _merged_urls:
            if not isinstance(web_search_log, dict):
                web_search_log = {}
            web_search_log["urls"] = _merged_urls
            # Mark engine/source so citation_inject/Detail Info can label the
            # origin even when the built-in Web Search never ran.
            web_search_log.setdefault("engine", "SKILL")
            web_search_log.setdefault("model", "")
            web_search_log.setdefault("duration_sec", 0.0)
            _ws_input = next((_l.get("input") for _n, _l in _skill_ctx_from_exec.items()
                              if (_n == "WebSearch" or str(_n).startswith("WebSearch_")) and _l.get("input")), "")
            web_search_log.setdefault("search_text", _ws_input or user_query)
            web_search_log.setdefault("web_context", "")

    output_reference["Web_search"] = web_search_log
    user_query += f"\n{web_context}"

    # Vectorize the query (C-3: batch embedding)
    timestamp_log += "[07.Query vectorization start]" + str(datetime.now()) + "<br>"
    queries = [user_query]
    if digest_text or situation_prompt:
        user_query_ds = digest_text + user_query + situation_prompt
        queries.append(user_query_ds)
    # Boundary between the base queries (raw / history-augmented) and the
    # RAG-Query-Gen variations appended later — the history-augmented entry
    # is conditional, so index 1 is NOT always "input+history".
    _n_base_queries = len(queries)
    # The embeddings API rejects empty strings outright (400), which would
    # abort the whole turn. A chain step can legitimately produce an empty
    # input (a tool returned nothing, an unresolved OUTPUT_n reference), so
    # substitute a single space rather than letting one blank query kill the
    # request — the resulting vector is meaningless but harmless, and the
    # rest of the turn still runs.
    _embed_inputs = [(q or "").replace("\n", "").strip() or " " for q in queries]
    query_vecs = dmu.embed_texts_batch(_embed_inputs)
    query_vec = query_vecs[0]

    # Run conversation memory / RAG query generation / meta search in parallel
    timestamp_log += "[08-10.Conversation memory / RAG search query / meta search (parallel)]" + str(datetime.now()) + "<br>"
    memory_limit_tokens = agent.agent["ENGINE"][model_type]["MEMORY"]["limit"]
    if model_type != "LLM":
        memory_limit_tokens -= (system_tokens + query_tokens)
    memory_role = agent.agent["ENGINE"][model_type]["MEMORY"]["role"]
    memory_priority = agent.agent["ENGINE"][model_type]["MEMORY"]["priority"]
    memory_similarity_logic = agent.agent["ENGINE"][model_type]["MEMORY"]["similarity_logic"]
    memory_digest = agent.agent["ENGINE"][model_type]["MEMORY"]["digest"]
    support_agent = agent.agent["SUPPORT_AGENT"]

    # Compose user-memory layers into the "About the dialogue partner" context.
    # Built before RAG query generation so that user memory is included in the generator's input text.
    # Skipped for IMAGEGEN because the 3000-char image prompt limit otherwise saturates.
    # Priority: execution["USER_MEMORY_LAYERS"] (immediate UI override) > user master > system default
    user_memory_context = ""
    user_memory_used = []
    user_memory_meta = {"history_keywords": []}
    if cfg["memory_use"] and model_type == "LLM":
        try:
            _svc_id = (service_info or {}).get("SERVICE_ID", "")
            _usr_id = (user_info or {}).get("USER_ID", "")
            _override_layers = execution.get("USER_MEMORY_LAYERS")
            if _override_layers is not None:
                # Immediate UI override (empty list is also respected = all off)
                import DigiM_UserMemory as _dmum_local
                _active_layers = [l for l in _override_layers if l in _dmum_local.LAYERS]
            else:
                _active_layers = dmus.resolve_active_layers(_usr_id)
            if _active_layers:
                user_memory_context, user_memory_used, user_memory_meta = dmumb.build_context_text(
                    _svc_id, _usr_id, _active_layers, query_text=user_query,
                )
        except Exception as _um_err:
            timestamp_log += f"[user_memory composition failed: {_um_err}]" + str(datetime.now()) + "<br>"

    need_intent = cfg["RAG_query_gene"] and bool(
        _resolve_rag_query_generators(support_agent, agent.agent))
    need_meta = cfg["meta_search"] and ("META_EXTRACT" in support_agent or "EXTRACT_DATE" in support_agent)
    if need_intent or need_meta:
        _st = dmmsg.status(session, "rag_query_gene_start", service_info)
        yield service_info, user_info, "[STATUS]" + _st, [], []

    # Whose past answers count as "own" in the history handed to this call.
    _speaker = {"agent_file": dma.resolve_agent_file(agent_file),
                "persona_id": getattr(agent, "persona_id", "") or "", "name": agent.name}

    with ThreadPoolExecutor(max_workers=3) as executor:
        # Kick off memory retrieval in parallel
        future_memory = None
        if cfg["memory_use"]:
            future_memory = executor.submit(
                session.get_memory, query_vec, model_name, tokenizer, memory_limit_tokens,
                memory_role, memory_priority, cfg["memory_similarity"],
                memory_similarity_logic, memory_digest, seq_limit, sub_seq_limit, _speaker)
        # Kick off RAG query generation in parallel (pass the Thinking hint if any)
        # When include_query etc. has prefixed user_input with prior persona responses,
        # use rag_query_text (= original user input) for RAG / meta search when provided.
        _rag_input_text = rag_query_text if rag_query_text else user_query
        _thinking_result = execution.get("_THINKING_RESULT", {})
        _rag_query_hint = _thinking_result.get("rag_query_hint", "")
        _rag_generators_picked = _thinking_result.get("rag_query_generators") or []
        _gen_context_blocks = []   # generators with ADD_TO_CONTEXT; read after the knowledge context
        future_intent = executor.submit(
            _build_intent_queries, service_info, user_info, session_id, session_name,
            support_agent, _rag_input_text, [], situation_prompt_support, query_vec, cfg["RAG_query_gene"],
            _rag_query_hint, user_memory_context, cfg["memory_use"],
            agent, _rag_generators_picked, _gen_context_blocks)
        # Kick off meta search in parallel. It reads the user's question only:
        # an injected web search or a previous step's output brings dates of
        # its own, and every one of them became a search period.
        _meta_input_text = dmt.strip_skill_wraps(execution.get("_META_QUERY_TEXT") or _rag_input_text)
        future_meta = executor.submit(
            _build_meta_searches, service_info, user_info, session_id, session_name,
            support_agent, _meta_input_text, [], situation_prompt_support, query_vec, cfg["meta_search"],
            agent)

        memories_selected = future_memory.result() if future_memory else []
        intent_queries, intent_vecs, RAG_query_gene_log = future_intent.result()
        meta_searches, meta_search_log = future_meta.result()

    intent_dur = RAG_query_gene_log.get("duration_sec", "-") if RAG_query_gene_log else "-"
    meta_dur = meta_search_log.get("date", {}).get("duration_sec", "-") if meta_search_log else "-"
    timestamp_log += f"[08-10 done: memory / RAG query ({intent_dur}s) / meta search ({meta_dur}s)]" + str(datetime.now()) + "<br>"
    queries += intent_queries
    query_vecs += intent_vecs
    output_reference["RAG_query_gene_log"] = RAG_query_gene_log
    output_reference["meta_search"] = meta_search_log

    # Build the RAG context
    timestamp_log += "[11.RAG start]" + str(datetime.now()) + "<br>"
    _st = dmmsg.status(session, "rag_start", service_info)
    yield service_info, user_info, "[STATUS]" + _st, [], []
    if add_knowledge:
        agent.knowledge += add_knowledge
    # AgentSearch / FunctionSearch need session + parent agent_file to call
    # downstream Practice / tool registry. The AgentSearch counter is shared
    # across the whole request — seed it from in_execution (set by an upstream
    # AgentSearch retriever) or initialise from the agent's root default.
    exec_info = {"SERVICE_INFO": service_info, "USER_INFO": user_info,
                  "_SESSION_ID": session_id, "_SESSION_NAME": session_name,
                  "_AGENT_FILE": agent_file,
                  # Full list of queries the retriever should consider: the
                  # user's raw query, digest+situation-augmented variant, and
                  # the RAG_QUERY_GENERATOR output. Graph retrieval iterates
                  # all of them for seed detection; Vector retrieval already
                  # uses the parallel query_vecs list.
                  "_QUERIES": list(queries)}
    if execution.get("_AGENT_SEARCH_STATE") is not None:
        exec_info["_AGENT_SEARCH_STATE"] = execution["_AGENT_SEARCH_STATE"]
    else:
        try:
            _ag_max = int(agent.agent.get("AGENT_SEARCH_MAX_CALLS", 3))
        except (TypeError, ValueError):
            _ag_max = 3
        exec_info["_AGENT_SEARCH_STATE"] = {"calls": 0, "max": _ag_max}
    knowledge_context, knowledge_selected = agent.set_knowledge_context(
        user_query, query_vecs, exec_info, meta_searches, private_mode=cfg["private_mode"])
    # Query generators whose entry says ADD_TO_CONTEXT join the knowledge as
    # their own blocks (built with the queries, read here).
    for _blk in _gen_context_blocks:
        knowledge_context += _blk["context"]
        knowledge_selected = list(knowledge_selected) + list(_blk["selected"])
    # Graph retrieval stashes seed provenance for the Detail Information
    # [Seed for Graph] panel and the Analytics Results Graph header.
    graph_seed_traces = exec_info.get("_GRAPH_SEED_TRACES") or {}
    output_reference["graph_seed_traces"] = graph_seed_traces

    # Set up the prompt template and query
    timestamp_log += "[12.Prompt template setup]" + str(datetime.now()) + "<br>"
    prompt_template = agent.set_prompt_template(prompt_temp_cd)

    # Session-summary context block. Optional per-session dossier that the
    # operator maintains via the WebUI. Only injected when the feature is
    # enabled AND content exists — behaviour is identical to the previous
    # release for sessions without the toggle turned on.
    session_summary_context = ""
    try:
        _ss_enabled, _ss_template, _ss_content, _ss_updated_at = (
            session.get_session_summary()
        )
    except Exception:
        _ss_enabled, _ss_template, _ss_content, _ss_updated_at = False, "", "", ""
    if _ss_enabled and _ss_content:
        session_summary_context = (
            "\n[Current Session Summary]\n"
            "(Confirmed facts about this session so far. Prefer these values "
            "when they conflict with other retrieved context.)\n\n"
            f"{_ss_content}\n\n"
            "---\n"
        )

    # Formatting instructions ride at the tail so they apply to the whole turn
    # without displacing the persona/template voice set above.
    # Wording comes from `user/common/tool/output_format.py`; a missing plugin
    # must not take the turn down, so the flag just adds nothing.
    _format_instruction = getattr(dmt, "format_instruction", None)
    _format_prompt = ""
    if _format_instruction:
        if cfg.get("diagram_mode"):
            _format_prompt += _format_instruction("diagram")
        if cfg.get("emphasis_mode"):
            _format_prompt += _format_instruction("emphasis")

    # Cite-knowledge manifest: pre-build the (rag, id) -> meta lookup of
    # every non-book chunk in this turn. The primary prompt no longer
    # carries a self-declaration directive — a dedicated second-pass
    # selector agent (SUPPORT_AGENT.KNOWLEDGE_USAGE_SELECTOR) decides
    # which chunks were used after the primary answer is produced.
    _cite_chunk_lookup = {}
    if cfg.get("cite_knowledge") and model_type == "LLM":
        _cite_chunk_lookup = dmt.build_manifest(
            knowledge_selected, agent.agent)

    if model_type == "LLM":
        # Order: Session summary -> Dialogue partner info -> Knowledge ->
        #        Template -> User query -> Situation
        # Summary sits above user_memory because it captures session-scoped
        # confirmed facts that should override generic memory retrieval.
        _turn_others = _turn_others_text(execution.get("_TURN_OTHERS"), execution.get("_DISCUSSION"),
                                         (persona or {}).get("name", "") or agent.name)
        query = (
            f'{session_summary_context}{user_memory_context}{knowledge_context}'
            f'{prompt_template}{user_query}{_turn_others}{situation_prompt}{_format_prompt}'
        )
    else:
        query = f'{prompt_template}{user_query}{situation_prompt}{_format_prompt}'
    output_reference["prompt"] = {
        "query": query, "user_query": user_query, "contents_context": contents_context,
        "web_context": web_context, "knowledge_context": knowledge_context,
        "prompt_template": prompt_template, "situation_prompt": situation_prompt,
        "memories_selected": memories_selected,
        "user_memory_context": user_memory_context,
        "user_memory_used": user_memory_used,
        "user_memory_meta": user_memory_meta,
        "session_summary_context": session_summary_context,
        "session_summary_enabled": _ss_enabled,
    }

    if cfg["memory_use"] and model_type == "LLM":
        agent.system_prompt += session.get_speaker_note(_speaker, seq_limit, sub_seq_limit)

    # Execute the LLM
    prompt = ""
    response = ""
    completion = []
    dmmsg.status(session, "llm_running", service_info)
    timestamp_log += "[13.LLM execution start]" + str(datetime.now()) + "<br>"
    response_service_info = {}
    response_user_info = {}
    _last_stream_flush = time.time()
    _STREAM_FLUSH_INTERVAL = 2  # Pseudo-streaming flush interval (seconds)
    for prompt, response_chunk, completion in agent.generate_response(
            model_type, query, session.merge_memory_messages(memories_selected),
            image_files, cfg["stream_mode"]):
        if response_chunk:
            response += response_chunk
            response_service_info = service_info
            response_user_info = user_info
            yield response_service_info, response_user_info, response_chunk, export_files, knowledge_selected
            # Pseudo-streaming: periodically write the response into the status
            if cfg["stream_mode"] and time.time() - _last_stream_flush >= _STREAM_FLUSH_INTERVAL:
                dmmsg.status(session, "llm_running", service_info, response=response)
                _last_stream_flush = time.time()
    timestamp_end = str(datetime.now())
    timestamp_log += "[14.LLM execution done]" + str(datetime.now()) + "<br>"

    # Sanitize response text (strip control characters)
    response = dmu.sanitize_text(response)

    prompt_tokens = dmu.count_token(tokenizer, model_name, prompt) if prompt else 0
    response_tokens = dmu.count_token(tokenizer, model_name, response) if response else 0

    # Similarity evaluation
    timestamp_log += "[15.Result similarity calculation start]" + str(datetime.now()) + "<br>"
    response_vec = dmu.embed_text(response.replace("\n", "")[:8000])
    memory_ref = dmc.get_memory_reference(memories_selected, cfg["memory_similarity"], response_vec, memory_similarity_logic)
    knowledge_ref = dmc.get_knowledge_reference(response_vec, knowledge_selected)
    output_reference["memory_ref"] = memory_ref
    output_reference["knowledge_ref"] = knowledge_ref

    # Save content
    contents_record_to = []
    if cfg["contents_save"]:
        timestamp_log += "[16.Content save start]" + str(datetime.now()) + "<br>"
        for rec in contents_records:
            session.save_contents_file(rec["from"], rec["to"]["file_name"],
                                       keep_source=bool(execution.get("_KEEP_CONTENTS")))
            contents_record_to.append(rec["to"])

    # B-5: Bulk-save logs
    if cfg["memory_save"]:
        timestamp_log += "[17.Log save start]" + str(datetime.now()) + "<br>"

        # Save vector files (for similarity evaluation)
        query_vec_file = ""
        response_vec_file = ""
        if cfg["memory_similarity"]:
            query_vec_file = session.save_vec_file(str(seq), str(sub_seq), "query", query_vec)
            response_vec_file = session.save_vec_file(str(seq), str(sub_seq), "response", response_vec)

        # Every query variation (raw / +history / one per RAG-Query-Gen
        # generator) with a short preview, so Analytics Results can mark
        # each query's own position on the scatter and label it. Saved
        # unconditionally — the scatter needs these even when the
        # memory-similarity toggle is off.
        queries_vec_file = ""
        query_labels = []
        try:
            if query_vecs is not None and len(query_vecs):
                queries_vec_file = session.save_vec_file(
                    str(seq), str(sub_seq), "queries", query_vecs)
            for _qi, _qt in enumerate(queries):
                if _qi == 0:
                    _kind = "input"
                elif _qi < _n_base_queries:
                    _kind = "input+history"
                else:
                    _kind = "intent"
                query_labels.append({
                    "seq": _qi,
                    "kind": _kind,
                    "preview": dmt.strip_skill_wraps(str(_qt or "")).replace("\n", " ").strip()[:60],
                })
        except Exception as _qv_e:
            import logging as _lg_qv
            _lg_qv.getLogger(__name__).warning("query vector/label save failed: %s", _qv_e)

        # The answer is embedded above for the knowledge references and the
        # vector was then thrown away. Kept under its own name, the analytics
        # mirror gets it without a second embedding call. It is not written to
        # `vec_file`: that one switches memory similarity on for the turn.
        answer_vec_file = ""
        try:
            answer_vec_file = session.save_vec_file(str(seq), str(sub_seq), "answer", response_vec)
        except Exception as _av_e:
            import logging as _lg_av
            _lg_av.getLogger(__name__).warning("answer vector save failed: %s", _av_e)

        setting_chat_dict = {
            "session_id": session.session_id,
            "session_name": session.session_name,
            "type": model_type,
            "agent_file": agent_file,
            "name": agent.name,
            "engine": agent.agent["ENGINE"][model_type],
            "feedback": agent.agent["FEEDBACK"],
            "persona_id": getattr(agent, "persona_id", "") or "",
            "persona_name": getattr(agent, "persona_name", "") or "",
        }
        if _persona_engine:
            # Tells the reader of the session's engine that this one was not the pick.
            setting_chat_dict["persona_engine"] = _persona_engine
        _stored_query_text = dmt.strip_skill_wraps(user_query)
        # Re-counted rather than reused: this number is the memory budget for
        # the text actually stored, so it has to describe that text.
        _stored_query_tokens = (query_tokens if _stored_query_text == user_query
                                else dmu.count_token(tokenizer, model_name, _stored_query_text))
        prompt_chat_dict = {
            "role": "user",
            "timestamp": timestamp_begin,
            "token": prompt_tokens,
            "query": {
                # What a BEFORE skill injected is not part of the conversation:
                # it is reference material for this one generation. Stored
                # unstripped it came back as the user's own words on the next
                # turn, because memory retrieval reads this field verbatim.
                # The full block stays in `prompt.skills[<name>].wrapped`.
                "input": dmt.strip_skill_wraps(user_input),
                "token": _stored_query_tokens,
                "text": _stored_query_text,
                "contents": contents_record_to, "situation": situation,
                "tools": [], "vec_file": query_vec_file,
                "queries_vec_file": queries_vec_file, "query_labels": query_labels
            },
            "thinking": thinking_log,
            "web_search": web_search_log,
            "skills": execution.get("_SKILL_CONTEXT_LOGS") or {},
            "skills_selected": execution.get("_SELECTED_SKILLS") or {},
            "agent_search": exec_info.get("_AGENT_SEARCH_LOG", []),
            "function_search": exec_info.get("_FUNCTION_SEARCH_LOG", []),
            "RAG_query_genetor": RAG_query_gene_log,
            "meta_search": meta_search_log,
            "knowledge_rag": {"setting": agent.agent["KNOWLEDGE"]},
            "prompt_template": {"setting": prompt_temp_cd},
            "user_memory_context": user_memory_context,
            "user_memory_meta": user_memory_meta,
            # What this answer read of the turn so far (PERSONAS_MODE).
            "turn_others": [r.get("persona_name", "") + (f"#{r['round']}" if r.get("round") else f"@{r['remark']}" if r.get("remark") else "")
                            for r in _usable(execution.get("_TURN_OTHERS"))],
            "discussion": ({k: v for k, v in execution["_DISCUSSION"].items()
                            if k in ("round", "rounds", "remark", "remarks", "odds")}
                           if execution.get("_DISCUSSION") else {}),
            "text": prompt
        }
        response_chat_dict = {
            "role": "assistant",
            "timestamp": timestamp_end,
            "token": response_tokens,
            "text": response,
            "vec_file": response_vec_file,
            "answer_vec_file": answer_vec_file,
            "reference": {"memory": memory_ref, "knowledge_rag": knowledge_ref,
                          "user_memory": user_memory_used,
                          # Graph seed provenance keyed by RAG_NAME — the
                          # Detail Information [Seed for Graph] panel and
                          # the Chat Analytics Graph header read this.
                          "graph_seed_traces": graph_seed_traces}
        }

        # Insert citation markers into the response synchronously when the
        # user enabled the toggle AND Web search actually returned URLs.
        # The citation tool has its own internal fallback (append plain
        # `## Reference Info` to the original body) if the LLM step fails, so
        # the worst-case here is that the body is untouched.
        # Build the citation candidate list:
        #  - Web search URLs (always citable when present)
        #  - BOOK chunks (filtered by agent.BOOK RAG_NAMEs — KNOWLEDGE entries
        #    are the agent's internalised knowledge and are intentionally NOT
        #    cited per project policy). Two BOOK retriever types coexist:
        #    Vector → chunks land in knowledge_selected as dicts;
        #    PageIndex → chunks land as pre-formatted LOG_TEMPLATE strings.
        #    We extract from both.
        _ci_sources = []
        for _u in (web_search_log.get("urls") or []):
            if isinstance(_u, dict) and _u.get("url"):
                _ci_sources.append({"type": "web", "url": _u.get("url"),
                                     "title": _u.get("title", "")})
        _book_rag_names = {(_b or {}).get("RAG_NAME")
                            for _b in (agent.agent.get("BOOK") or [])
                            if isinstance(_b, dict) and _b.get("RAG_NAME")}
        if _book_rag_names and isinstance(knowledge_selected, list):
            import re as _re_ci
            _kv_re = _re_ci.compile(r"'([^']+)'\s*:\s*'((?:[^'\\]|\\.)*)'")
            _vector_chunks = []
            _pageindex_entries = []
            for _c in knowledge_selected:
                if isinstance(_c, dict):
                    if _c.get("rag") in _book_rag_names:
                        _vector_chunks.append(_c)
                elif isinstance(_c, str):
                    # Parse LOG_TEMPLATE 'key':'value' pairs (used for PageIndex BOOK)
                    _kv = dict(_kv_re.findall(_c))
                    if _kv.get("rag") in _book_rag_names:
                        _pageindex_entries.append(_kv)
            # Vector BOOK chunks: take top-K by similarity_response.
            # Snippet is sanitised: book chunk bodies frequently contain
            # markdown headers / tables / code fences that would otherwise
            # render inside Reference Info as nested widgets — flatten them.
            _vector_chunks.sort(key=lambda c: c.get("similarity_response", 0) or 0, reverse=True)
            for _c in _vector_chunks[:10]:
                _ci_sources.append({
                    "type": "book",
                    "rag_name": _c.get("rag", ""),
                    "title": _c.get("title", "") or _c.get("ID", ""),
                    "snippet": dmt.sanitize_reference_snippet(
                        _c.get("value_text_short") or _c.get("value_text") or "",
                        max_len=60),
                })
            # PageIndex BOOK entries: LLM already filtered (max_pages),
            # take all (typically ≤5) since they were explicitly selected.
            for _kv in _pageindex_entries[:10]:
                _ci_sources.append({
                    "type": "book",
                    "rag_name": _kv.get("rag", ""),
                    "title": _kv.get("title", "") or _kv.get("page_id", ""),
                    "snippet": dmt.sanitize_reference_snippet(
                        _kv.get("summary") or "", max_len=60),
                })

        # Reference sections are shown under the answer but kept out of
        # `text`: memory, the digest and the analytics read that as what the
        # agent said, and a source list read back that way is not.
        _ref_info = ""
        _ref_knowledge = ""
        if cfg["insert_citations"] and _ci_sources:
            citation_agent_file = dma.resolve_support_agent(
                (agent.agent.get("SUPPORT_AGENT") or {}).get("CITATION_INJECT", ""),
                agent.agent)
            import logging as _lg_ci
            _ci_counts = {"web": sum(1 for s in _ci_sources if s.get("type") == "web"),
                          "book": sum(1 for s in _ci_sources if s.get("type") == "book")}
            _ci_book_titles = [s.get("title", "")[:40] for s in _ci_sources if s.get("type") == "book"]
            _lg_ci.getLogger(__name__).info(
                f"[citation_inject] starting: web={_ci_counts['web']}, book={_ci_counts['book']}, "
                f"book_rag_names={sorted(_book_rag_names)}, "
                f"book_titles={_ci_book_titles}, "
                f"agent_file={citation_agent_file!r}, body_len={len(response)}"
            )
            try:
                dmmsg.status(session, "citations_inserting", service_info, response=response)
                _, _, _cited, _, _, _ = dmt.call_function_by_name(
                    service_info, user_info, "inject_citations",
                    session_id, session_name, citation_agent_file,
                    response, [], {"Sources": _ci_sources}
                )
                # Accept the injected output only when it actually inserted
                # citation markers or a References section. Otherwise the LLM
                # returned meta commentary ("no matches found, so I'm not
                # citing") that would replace the real answer with an apology
                # — even if the length passes the sanity check. Falling back
                # to the original body is the safe move: the user asked for
                # citations to be added, not for the response to be replaced
                # with an explanation of why they couldn't be.
                import re as _re_ci
                _has_marker = bool(_cited and (
                    _re_ci.search(r"\[\d+\]", _cited)
                    or "## Reference Info" in _cited
                    or "## References" in _cited
                ))
                if _cited and _has_marker and len(_cited) >= max(0.5 * len(response), 50):
                    # Normalize legacy `## References` header to the new name so
                    # UI + stripping code only need to know the new label.
                    if "## Reference Info" not in _cited and "## References" in _cited:
                        _cited = _cited.replace("## References", "## Reference Info")
                    # The inline [N] markers are part of the answer; the
                    # section the injector appends is not.
                    response, _ref_info = dmu.split_display_only_sections(_cited)
                    response = response.rstrip()
                    _ref_info = _ref_info.strip()
                    response_chat_dict["text"] = response
                    _lg_ci.getLogger(__name__).info(
                        f"[citation_inject] applied: new body_len={len(response)}, "
                        f"contains '[1]': {'[1]' in response}, "
                        f"contains '## Reference Info': {'## Reference Info' in _ref_info}"
                    )
                else:
                    # Injection was rejected (LLM returned meta commentary or
                    # too short). The user still wants to SEE what was
                    # searched — silently dropping Reference Info here is
                    # what caused the "Reference not showing" bug when Web
                    # Search + Reference Knowledge were both on. Fall back to
                    # a plain References block built directly from the source
                    # list, without inline [N] markers in the body.
                    _refs_block = dmt.build_plain_references_block(_ci_sources)
                    if _refs_block and not _ref_info:
                        _ref_info = _refs_block.strip()
                        _lg_ci.getLogger(__name__).info(
                            f"[citation_inject] kept original body but appended "
                            f"plain Reference Info block ({len(_ci_sources)} sources)"
                        )
                    else:
                        _lg_ci.getLogger(__name__).warning(
                            f"[citation_inject] kept original (no markers or length): "
                            f"cited_len={len(_cited) if _cited else 0}, body_len={len(response)}, "
                            f"has_marker={_has_marker}"
                        )
            except Exception as _ce:
                import logging as _lg
                _lg.getLogger(__name__).exception(f"Citation injection failed: {_ce}")
                _ctx = {"phase": "citation_inject", "session_id": session_id,
                        "session_name": session_name, "seq": seq, "sub_seq": sub_seq,
                        "citation_agent_file": citation_agent_file}
                try:
                    dms.save_global_error_log(_ce, context=_ctx)
                except Exception:
                    pass
                try:
                    session.save_error_log(_ce, context=_ctx)
                except Exception:
                    pass
                # Same fallback as the rejected-injection path — the user
                # asked to see references whenever Web/Book were searched,
                # so even on injector failure we surface the source list.
                _refs_block = dmt.build_plain_references_block(_ci_sources)
                if _refs_block and not _ref_info:
                    _ref_info = _refs_block.strip()

        # Referenced KNOWLEDGE — populated by a dedicated second-pass
        # selector agent that reads the primary answer + the Retrieved
        # Knowledge manifest and returns the chunks that were actually
        # referenced. This replaces earlier attempts (inline directive,
        # util-based heuristic) that under-reported or biased toward
        # whichever RAG had the most/longest chunks. On selector failure
        # we still emit a one-per-RAG util fallback so the section is
        # populated whenever cite_knowledge is on and chunks were retrieved.
        if cfg.get("cite_knowledge"):
            try:
                import logging as _lg_ks
                _log = _lg_ks.getLogger(__name__)
                _ck_dbg = {
                    "cite_knowledge_on":  True,
                    "manifest_size":      len(_cite_chunk_lookup),
                    "selector_agent":     "",
                    "selector_entries":   0,
                    "fallback_used":      False,
                    "emitted_rows":       0,
                    "response_tail_200":  response[-200:] if response else "",
                    "skip_reason":        "",
                }
                if not _cite_chunk_lookup:
                    _ck_dbg["skip_reason"] = "no manifest (cite_knowledge off at manifest-build time OR no non-book chunks retrieved)"
                    _log.info(f"[cite_knowledge] {_ck_dbg['skip_reason']} — Reference Knowledge suppressed")
                else:
                    # Refresh util now that similarity_response is stamped
                    # (Detail Information reads this from the debug dict).
                    dmt.refresh_chunk_util(_cite_chunk_lookup, knowledge_selected)
                    _selector_agent = dma.resolve_support_agent(
                        (agent.agent.get("SUPPORT_AGENT") or {}).get(
                            "KNOWLEDGE_USAGE_SELECTOR", "agent_58KnowledgeUsageSelector.json"),
                        agent.agent)
                    _ck_dbg["selector_agent"] = _selector_agent
                    _entries = dmt.detect_used_chunks(
                        service_info, user_info, session_id, session_name,
                        _selector_agent, response, _cite_chunk_lookup)
                    _ck_dbg["selector_entries"] = len(_entries)
                    _ck_dbg["llm_declared"] = [
                        {"rag": rag, "id": cid, "note": note,
                         "matched": (rag, cid) in _cite_chunk_lookup,
                         "title": (_cite_chunk_lookup.get((rag, cid), {}) or {}).get("title", "")}
                        for rag, cid, note in _entries
                    ]
                    if not _entries:
                        _entries = dmt.build_util_fallback_entries(_cite_chunk_lookup)
                        _ck_dbg["fallback_used"] = True
                        _log.info(
                            f"[cite_knowledge] fallback (one per RAG) -> "
                            f"{len(_entries)} entries"
                        )
                    _ks = dmt.build_knowledge_section(_entries, _cite_chunk_lookup)
                    if _ks:
                        # Shown after any ## Reference Info, so the two
                        # sections coexist:
                        #   ## Reference Info       (Web / Book)
                        #   ## Reference Knowledge  (internal KNOWLEDGE)
                        _ref_knowledge = _ks.strip()
                        # Count matched only — unmatched rows are dropped from
                        # the visible section by cite_knowledge.build_knowledge_section.
                        _ck_dbg["emitted_rows"] = sum(
                            1 for rag, cid, _n in _entries
                            if (rag, cid) in _cite_chunk_lookup)
                    else:
                        _ck_dbg["skip_reason"] = "no rows (selector empty OR every entry unmatched + fallback empty)"
                        _log.info(f"[cite_knowledge] {_ck_dbg['skip_reason']}")
                _ck_dbg["manifest"] = [
                    {"rag": m.get("rag", ""),
                     "id":  m.get("id", ""),
                     "title": m.get("title", ""),
                     "sim_q": m.get("sim_q", 0.0),
                     "sim_a": m.get("sim_a", 0.0),
                     "util":  m.get("util", 0.0)}
                    for m in (_cite_chunk_lookup or {}).values()
                ]
                response_chat_dict.setdefault("reference", {})["cite_knowledge_debug"] = _ck_dbg
            except Exception as _kse:
                import logging as _lg_ks
                _lg_ks.getLogger(__name__).exception(
                    f"Knowledge reference section skipped: {_kse}")

        _ref_sections = "\n\n".join(s for s in (_ref_info, _ref_knowledge) if s)
        if _ref_sections:
            response_chat_dict["ref_sections"] = _ref_sections

        # Image log (IMAGEGEN)
        img_dict = {}
        if model_type == "IMAGEGEN":
            for i, img_path in enumerate(completion):
                img_file_name = "[OUT]seq" + str(seq) + "-" + str(sub_seq) + "_" + os.path.basename(img_path)
                session.save_contents_file(img_path, img_file_name)
                # Each generation writes into a folder of its own (see
                # DigiM_FoundationModel._image_temp_dir); drop it once the
                # session holds its copy, or TEMP_FOLDER grows per image.
                _img_tmp = os.path.dirname(img_path)
                if (os.path.basename(_img_tmp).startswith("imggen_")
                        and os.path.exists(Path(session.session_contents_folder_path) / img_file_name)):
                    shutil.rmtree(_img_tmp, ignore_errors=True)
                _img_ext = os.path.splitext(img_file_name)[1].lstrip(".").lower()
                _img_mime = f"image/{_img_ext}" if _img_ext else "image/png"
                img_dict[i] = {"role": "image", "timestamp": timestamp_end,
                               "file_name": img_file_name, "file_type": _img_mime}
                export_files.append(str(Path(session.session_folder_path) / "contents" / img_file_name))

        timestamp_log += "[Done]" + str(datetime.now()) + "<br>"

        # B-5: Bulk write (digest is appended separately in the background)
        sub_seq_data = {
            str(sub_seq): {
                "setting": setting_chat_dict,
                "prompt": prompt_chat_dict,
                "response": response_chat_dict,
                "log": {"timestamp_log": timestamp_log}
            }
        }
        if model_type == "IMAGEGEN" and img_dict:
            sub_seq_data[str(sub_seq)]["image"] = img_dict
        session.save_history_batch(str(seq), sub_seq_data)
        session.save_user_dialog_session("UNSAVED")

        # Reflect the finalized response into the status (for pseudo-streaming)
        dmmsg.status(session, "digest_generating", service_info,
                     response=response + (f"\n\n{_ref_sections}" if _ref_sections else ""))

        # Kick off digest generation in the background (UNLOCK the session after completion)
        if cfg["save_digest"]:
            _unlock_on_complete = execution.get("_UNLOCK_ON_DIGEST", True)
            timestamp_log += "[18.Memory digest generation started in background]" + str(datetime.now()) + "<br>"

            # Incremental form: feed the previous digest + the current turn.
            # The `kind` field tags each item so dialog_digest can hand the
            # LLM two DISTINCT sections — the accumulated prior digest
            # (which must be preserved verbatim so old topics don't drop
            # out) and the latest turn (which the LLM appends to the
            # accumulation). Without the tag the tool used to concatenate
            # everything and let the LLM re-summarise, which quietly ate
            # older topics.
            _slim_memories = []
            try:
                _, _, _prev_digest = session.get_history_digest(str(seq), str(sub_seq))
                if _prev_digest and _prev_digest.get("text"):
                    _slim_memories.append({
                        "role": "assistant",
                        "kind": "prev_digest",
                        "text": _prev_digest["text"],
                    })
            except Exception:
                pass
            # Use user_info.NAME for the speaker; fall back to USER_ID when absent (no master lookup)
            _udisp = (user_info or {}).get("NAME") or (user_info or {}).get("USER_ID") or "(unknown)"
            _aname = getattr(agent, "name", "") or "AI"
            # The digest summarises the conversation, so it gets the user's
            # words — not the reference material a BEFORE skill injected.
            # Answers embedded in the input are other speakers' words too.
            _quoted, _asked = dmu.split_prev_answers(dmt.strip_skill_wraps(user_query))
            if _quoted:
                _slim_memories.append({"role": "assistant", "kind": "latest_turn",
                                         "text": f"[Answers by each persona in this turn]\n{_quoted}"})
            _slim_memories.append({"role": "user", "kind": "latest_turn",
                                     "text": f"[User: {_udisp}] {_asked}"})
            _slim_memories.append({"role": "assistant", "kind": "latest_turn",
                                     "text": f"[Agent: {_aname}] {response}"})

            _digest_job_id = djr.new_job_id()
            _digest_args = (session, service_info, user_info, session_id, session_name,
                            support_agent, _slim_memories,
                            seq, sub_seq, cfg, _unlock_on_complete,
                            getattr(agent, "agent", None))

            def _digest_wrapper():
                try:
                    _run_digest_background(*_digest_args)
                except (SystemExit, KeyboardInterrupt):
                    try:
                        session.save_status("UNLOCKED", error="Cancelled by user")
                    except Exception:
                        pass
                finally:
                    djr.unregister_job(_digest_job_id)

            _digest_thread = threading.Thread(target=_digest_wrapper, daemon=True)
            djr.register_job(_digest_job_id, _digest_thread, "digest",
                             f"Digest generation: {session_name}", session_id=session_id,
                             user_id=user_info.get("USER_ID") if isinstance(user_info, dict) else None)
            _digest_thread.start()
            output_reference["_digest_bg_started"] = True

        # ── Mirror the finished turn into the normalized export tables ───
        # digim_chat_history stays the fast runtime store; sessions / dialogs
        # / references are what analytics queries. Runs after the digest so
        # the exported row carries it, on its own thread so the chat return
        # path is unaffected. A failure leaves the session flagged UNDO and
        # the next turn re-exports the same range.
        try:
            import DigiM_DB_Export as _dbex
            if _dbex.auto_export_enabled():
                # The session row is written from status.yaml, whose metadata
                # is saved only after the whole turn (every chain step). The
                # first step's export got there first and the new session went
                # in with no user, which no later export filled in.
                _st_ids = dms.get_status_data(session_id) or {}
                _sv_id = service_info.get("SERVICE_ID") if isinstance(service_info, dict) else None
                _us_id = user_info.get("USER_ID") if isinstance(user_info, dict) else None
                if not _st_ids.get("service_id") and _sv_id:
                    session.save_service_id(_sv_id)
                if not _st_ids.get("user_id") and _us_id:
                    session.save_user_id(_us_id)
                _exp_job_id = djr.new_job_id()
                _exp_digest_thread = locals().get("_digest_thread")

                def _export_wrapper():
                    try:
                        if _exp_digest_thread is not None:
                            _exp_digest_thread.join(timeout=120)
                        _dbex.export_session_safe(session_id)
                    finally:
                        djr.unregister_job(_exp_job_id)

                _exp_thread = threading.Thread(target=_export_wrapper, daemon=True)
                djr.register_job(_exp_job_id, _exp_thread, "db_export",
                                 f"DB export: {session_name}", session_id=session_id,
                                 user_id=user_info.get("USER_ID") if isinstance(user_info, dict) else None)
                _exp_thread.start()
        except Exception as _exp_e:
            import logging as _lg_exp
            _lg_exp.getLogger(__name__).warning(
                "[db_export] could not start background export: %s", _exp_e)

        # ── Session Summary background update ────────────────────────────
        # Distinct from memory digest — this one fills a user-defined
        # template (see DigiM_Session.get_session_summary) that the operator
        # can read in the Detail Information → Session Summary tab. Runs in
        # its own background thread so the chat return path stays fast.
        try:
            _summary_enabled, _summary_tpl, _summary_prev, _ = (
                session.get_session_summary()
            )
        except Exception:
            _summary_enabled, _summary_tpl, _summary_prev = False, "", ""
        if _summary_enabled and _summary_tpl:
            _summ_job_id = djr.new_job_id()
            _summ_agent_file = _get_session_summary_agent_file(agent, agent_file)
            def _summary_wrapper():
                try:
                    _new_summary, _ = update_session_summary(
                        template=_summary_tpl,
                        prev_summary=_summary_prev,
                        user_input=user_query,
                        agent_response=response,
                        agent_file=_summ_agent_file,
                        service_info=service_info,
                        user_info=user_info,
                    )
                    if _new_summary:
                        session.save_session_summary_content(_new_summary)
                except Exception:
                    pass
                finally:
                    djr.unregister_job(_summ_job_id)
            _summary_thread = threading.Thread(target=_summary_wrapper, daemon=True)
            djr.register_job(_summ_job_id, _summary_thread, "session_summary",
                              f"Session Summary update: {session_name}",
                              session_id=session_id,
                              user_id=user_info.get("USER_ID") if isinstance(user_info, dict) else None)
            _summary_thread.start()
            output_reference["_session_summary_bg_started"] = True

    yield response_service_info, user_info, "", export_files, output_reference

# ── Session Summary — user-defined session dossier ────────────────────────
# The prompt sits in DigiM_Execute (not DigiM_Tool) because it operates on the
# same session state — this way the background hook right above stays local.

def _get_session_summary_agent_file(agent_obj, fallback_agent_file):
    """Return the agent file to use for summary updates.

    Priority:
      1. Chat agent's SUPPORT_AGENT.SESSION_SUMMARY slot (per-agent override)
      2. The generic lightweight agent (`agent_62SessionSummary.json`)
         — shipped default, uses Gemini-2.5-Flash for cheap/fast updates
      3. The chat agent itself (ultimate fallback so the feature always works
         even if the lightweight agent file was removed)
    """
    try:
        _sa = agent_obj.agent.get("SUPPORT_AGENT", {}) or {}
        _sess_sa = _sa.get("SESSION_SUMMARY")
        if _sess_sa:
            return dma.resolve_support_agent(_sess_sa, agent_obj.agent)
    except Exception:
        pass
    # Global default — the shipped lightweight generic agent. Kept as a
    # data-file lookup (not a hardcoded import) so operators can swap it
    # by dropping in a different `agent_65*.json`.
    try:
        _generic_name = "agent_62SessionSummary.json"
        _generic_path = os.path.join(dma.agent_folder_path, _generic_name)
        if os.path.exists(_generic_path):
            return _generic_name
    except Exception:
        pass
    return fallback_agent_file


def update_session_summary(template: str, prev_summary: str,
                            user_input: str, agent_response: str,
                            agent_file: str, service_info: dict,
                            user_info: dict):
    """Regenerate the session summary after a turn.

    Prompts the LLM with:
      - the template (structure to fill in)
      - the previous summary (starting point — LLM should preserve confirmed facts)
      - the latest user_input + agent_response (new information)
    and expects an updated Markdown document that conforms to the template.
    Returns (new_summary, model_name). Returns (prev_summary, "") on error so
    the stored content never regresses to empty on transient LLM failures.
    """
    try:
        agent = dma.DigiM_Agent(agent_file)
    except Exception:
        return prev_summary, ""
    model_type = "LLM"
    model_name = agent.agent.get("ENGINE", {}).get(model_type, {}).get("MODEL", "")
    prompt = (
        "あなたはセッション状態を管理するエージェントです。\n"
        "以下のフォーマットに従い、これまでのサマリーと最新の対話を統合して更新版を出力してください。\n\n"
        "【フォーマット (このヘッダー構造を維持)】\n"
        f"{template}\n\n"
        "【現在のサマリー】\n"
        f"{prev_summary or '(まだサマリーはありません)'}\n\n"
        "【最新の対話】\n"
        f"User: {user_input}\n"
        f"Agent: {agent_response}\n\n"
        "【指示】\n"
        "- フォーマットの見出し (## ...) はそのまま維持\n"
        "- これまでの対話と最新の対話を踏まえて各項目を更新\n"
        "- 前ターンで確定済みの情報は消さない (最新情報で上書きされない限り保持)\n"
        "- 情報がない項目は空のまま (「未確認」等の埋め草を書かない)\n"
        "- Markdown 形式で出力し、前後に説明文をつけない (コードフェンスも不要)\n"
    )
    try:
        raw = ""
        for _p, chunk, _c in agent.generate_response(model_type, prompt):
            if chunk:
                raw += chunk
        _out = raw.strip()
        # Strip stray fences if the LLM ignored the instruction.
        if _out.startswith("```"):
            import re as _re
            _out = _re.sub(r"^```(?:markdown|md)?\s*", "", _out)
            _out = _re.sub(r"\s*```\s*$", "", _out)
        return _out or prev_summary, model_name
    except Exception:
        return prev_summary, model_name

# Run via a practice
def DigiMatsuExecute_Practice(service_info, user_info, session_id, session_name, in_agent_file, user_query, in_contents=[], in_situation={}, in_overwrite_items={}, in_add_knowledge=[], in_execution={}, in_persona=None, in_rag_query_text="", in_personas=None, in_org=None):
    # Attachments are converted once per turn, like the web search
    # (_WEB_SEARCH_CACHE). A fresh dict for an empty one keeps the shared
    # default argument from carrying the cache into the next call.
    in_execution = in_execution or {}
    if in_contents and "_CONTENTS_CACHE" not in in_execution:
        in_execution["_CONTENTS_CACHE"] = dmc.ContentsCache()

    # Fill user_info.NAME once so the speaker name persists in SETTING (reflected in subsequent history).
    # Look up the master only once per request. Keep a copy so we don't mutate the caller's dict.
    user_info = dict(user_info or {})
    if user_info.get("USER_ID") and not user_info.get("NAME"):
        try:
            import DigiM_Auth as _dma_um
            _um = _dma_um.load_user_master() or {}
            _nm = (_um.get(user_info["USER_ID"]) or {}).get("Name")
            if _nm:
                user_info["NAME"] = _nm
        except Exception:
            pass

    # B-2: Load execution settings
    last_only = in_execution.get("LAST_ONLY", False)
    cfg = _parse_execution_settings(in_execution)
    # The period the user asked about is the same for every chain step, while a
    # step's own input (a previous output, an injected web search) is not.
    # Taken before the BEFORE skills append to user_query.
    _meta_query_text = in_rag_query_text or user_query

    session = dms.DigiMSession(session_id, session_name)
    # For multi-persona parallel execution, set the starting position via sub_seq_start (default 1)
    sub_seq = in_execution.get("_SUB_SEQ_START", 1)
    results = []
    response_service_info = service_info
    response_user_info = user_info
    _digest_bg_started = False  # If the background digest is launched, we do not UNLOCK here

    # Lock the session (pre_locked=True means the caller has already locked it)
    _pre_locked = in_execution.get("_PRE_LOCKED", False)
    if _pre_locked:
        session.save_status("LOCKED")
    elif not dms.acquire_session_lock(session.session_id, status_path=session.session_status_path):
        raise Exception("Session is locked. Please unlock the session before executing the practice.")

    try:
        agent = dma.DigiM_Agent(in_agent_file)
        thinking_result = {}

        # Thinking Mode: AI analyzes the question and decides execution parameters.
        # Optionally multi-turn (B-type loop): between turns we run the
        # preview action (Web search only for v1) requested by the current
        # turn's judgement, feed the raw result into the next turn's
        # Thinking prompt, and keep looping until `sufficient=true` or
        # MAX_THINKING_TURNS is reached. The preview search is cached in
        # `_WEB_SEARCH_CACHE` so the main execution's web-search path
        # reuses it (no double API call).
        if cfg["thinking_mode"] and "SUPPORT_AGENT" in agent.agent and "THINKING" in agent.agent["SUPPORT_AGENT"]:
            # Read the digest (for context-understanding by Thinking)
            _thinking_digest = ""
            if session.chat_history_active_dict:
                _, _, _digest_dict = session.get_history_max_digest()
                if _digest_dict:
                    _thinking_digest = _digest_dict["text"]

            # Read the situation. Falls back to the current real date when
            # the parent's TIME is empty ("No Date") so Thinking can still
            # judge freshness signals ("recent", "current", year-containing queries etc.)
            # instead of asking the LLM to reason without a clock.
            _sit = in_situation or {}
            _thinking_time = _sit.get("TIME") or datetime.now().strftime("%Y/%m/%d %H:%M:%S")
            _thinking_situation = (_sit.get("SITUATION", "") + " " + _thinking_time).strip()

            _max_turns = int(in_execution.get("MAX_THINKING_TURNS", 1) or 1)
            _max_turns = max(1, min(_max_turns, 5))  # hard cap to prevent runaway cost
            thinking_result = {}
            thinking_log = {}
            thinking_history = []
            _web_preview_for_next = ""
            _ws_max = dmt.web_search_max_queries(cfg["web_search_max_queries"])
            for _turn_idx in range(_max_turns):
                _label = "Thinking" if _max_turns == 1 else f"Thinking (turn {_turn_idx + 1}/{_max_turns})"
                _st = (dmmsg.status(session, "thinking", service_info) if _max_turns == 1 else
                       dmmsg.status(session, "thinking_turn", service_info,
                                    turn=_turn_idx + 1, max_turns=_max_turns))
                yield service_info, user_info, "[STATUS]" + _st, {}
                _tr, _tl = _run_thinking_agent(
                    service_info, user_info, session_id, session_name,
                    agent.agent["SUPPORT_AGENT"], agent, user_query,
                    _thinking_digest, _thinking_situation,
                    previous_thinking=(thinking_result if _turn_idx > 0 else None),
                    web_search_preview=_web_preview_for_next,
                    web_search_max=_ws_max,
                )
                if _tl is not None:
                    _tl = dict(_tl); _tl["turn"] = _turn_idx + 1
                    thinking_history.append(_tl)
                # Empty result → give up cleanly
                if not _tr:
                    thinking_log = _tl or {}
                    break
                thinking_result = _tr
                thinking_log = _tl or {}
                # Break out: LLM says its judgement is good enough, or we've
                # exhausted the turn budget. Default treats missing
                # `sufficient` as true so back-compat (single-turn) prompts
                # never trip the loop.
                _sufficient = bool(_tr.get("sufficient", True))
                if _sufficient or _turn_idx == _max_turns - 1:
                    break
                # Mid-loop action: preview Web search when this turn requested it.
                # Effective web toggle = user's UI ON OR Thinking's judgement.
                # (Applies the same "user-ON stays ON" rule as the final apply
                # below — only Thinking's engine choice can override cfg's.)
                _want_search = bool(_tr.get("web_search")) or bool(cfg["web_search"])
                _preview_engine = (_tr.get("web_search_engine")
                                    or cfg["web_search_engine"]
                                    or system_setting_dict.get("WEB_SEARCH_DEFAULT", "Perplexity"))
                if not _want_search:
                    _web_preview_for_next = ""
                    continue
                _ws_main, _ws_support = _situation_prompts(in_situation)
                _ws_plan = dmt.plan_web_search(
                    user_query, _tr, _thinking_digest, _ws_main, _ws_support, _ws_max)
                _search_text = dmt.plan_search_text(_ws_plan)
                _st = (dmmsg.status(session, "thinking_preview", service_info) if _max_turns == 1 else
                       dmmsg.status(session, "thinking_turn_preview", service_info,
                                    turn=_turn_idx + 1, max_turns=_max_turns))
                yield service_info, user_info, "[STATUS]" + _st + "...", {}
                try:
                    _t_start = datetime.now()
                    _ws_searches = []
                    if len(_ws_plan) > 1:
                        _ws_text, _ws_urls, _ws_searches = dmt.run_web_search_plan(
                            service_info, user_info, session_id, session_name, in_agent_file,
                            _ws_plan, engine=_preview_engine)
                    else:
                        _, _, _ws_text, _ws_urls = dmt.call_function_by_name(
                            service_info, user_info, "WebSearch",
                            session_id, session_name, in_agent_file, _search_text, [], {},
                            engine=_preview_engine)
                    _ws_dur = round((datetime.now() - _t_start).total_seconds(), 2)
                    in_execution["_WEB_SEARCH_CACHE"] = {
                        "engine": _preview_engine,
                        "search_text": _search_text,
                        "result_text": _ws_text,
                        "urls": _ws_urls or [],
                        "duration_sec": _ws_dur,
                        "plan": dict(dmt.plan_log(_ws_plan, _tr), searches=_ws_searches)
                                if _ws_searches else {},
                    }
                    _web_preview_for_next = _ws_text or ""
                except Exception as _ws_e:
                    import logging as _lg_th
                    _lg_th.getLogger(__name__).warning(
                        f"[thinking-loop] preview web search failed (turn {_turn_idx+1}): {_ws_e}")
                    _web_preview_for_next = ""

            # Apply Thinking output to execution settings (only items enabled by THINKING_TARGETS)
            _targets = in_execution.get("THINKING_TARGETS", {})
            if thinking_result:
                # Normalize: when Tools target is active and Thinking set
                # web_search=true but picked no tool, promote a matching
                # WebSearch entry from SKILL.TOOL_LIST into tools[] instead.
                # Keeps the two paths (execution.WEB_SEARCH vs TOOL_PICK)
                # from double-firing and stops the flag path from silently
                # pre-empting the tool path.
                if (_targets.get("tools")
                        and thinking_result.get("web_search")
                        and not (thinking_result.get("tools") or [])
                        and "TOOL_PICK" in agent.habit):
                    _skill_tools = list((getattr(agent, "skill", {}) or {}).get("TOOL_LIST") or [])
                    _ws = next((n for n in _skill_tools
                                if n == "WebSearch" or n.startswith("WebSearch_")), None)
                    if _ws:
                        thinking_result["tools"] = [_ws]
                        thinking_result["web_search"] = False
                        thinking_result["reasoning"] = (
                            (thinking_result.get("reasoning") or "")
                            + f" [auto-promoted: {_ws} tool available; routed via tools[] instead of web_search flag]"
                        )
                if _targets.get("web_search", True) and "web_search" in thinking_result:
                    # Thinking can promote OFF → ON, but should NOT silently
                    # disable a user-explicit ON toggle. Mirror semantics:
                    # the UI checkbox is a hard "yes please search" hint;
                    # Thinking can supplement, not veto, it.
                    if cfg["web_search"]:
                        # User already wants WebSearch — keep it on, but still
                        # let Thinking refine the engine choice (e.g. when it
                        # has a stronger signal about which engine fits).
                        if "web_search_engine" in thinking_result and thinking_result.get("web_search_engine"):
                            cfg["web_search_engine"] = thinking_result["web_search_engine"]
                    else:
                        cfg["web_search"] = thinking_result["web_search"]
                        if "web_search_engine" in thinking_result:
                            cfg["web_search_engine"] = thinking_result["web_search_engine"]
                if _targets.get("rag_query_gene", True) and "rag_query_gene" in thinking_result:
                    # Same mirror semantics as web_search above: Thinking may
                    # promote OFF → ON, but must not veto a user-explicit ON.
                    # Without this, a Thinking turn that decides "web search
                    # covers it" silently kills RAG query generation for the
                    # whole turn even though the user asked for it.
                    if not cfg["RAG_query_gene"]:
                        cfg["RAG_query_gene"] = thinking_result["rag_query_gene"]

            # Pass the Thinking log/result to the chain-run execution.
            # `_THINKING_LOG` carries the FINAL turn's log for backward-compat
            # (existing Detail Information consumers read a single log dict);
            # the full per-turn history is exposed as `_THINKING_HISTORY`.
            in_execution["_THINKING_LOG"] = thinking_log
            in_execution["_THINKING_HISTORY"] = thinking_history
            in_execution["_THINKING_RESULT"] = thinking_result
        else:
            in_execution["_THINKING_LOG"] = {}
            in_execution["_THINKING_HISTORY"] = []
            in_execution["_THINKING_RESULT"] = {}

        # Habit selection: prefer the Thinking output if available; otherwise judge by Magic Word
        _targets = in_execution.get("THINKING_TARGETS", {})
        habit = "DEFAULT"
        # A caller that runs this agent for its own purpose (AgentSearch) names
        # the habit; neither Thinking nor a magic word may switch it.
        _forced_habit = in_execution.get("HABIT")
        if isinstance(_forced_habit, str) and _forced_habit in agent.habit:
            habit = _forced_habit
        elif thinking_result and _targets.get("habit", True) and "habit" in thinking_result and thinking_result["habit"] in agent.habit:
            habit = thinking_result["habit"]
        elif cfg["magic_word_use"]:
            habit = agent.set_practice_by_command(user_query)

        # SKILL orchestrator selection: gather slash-picked skill (if any)
        # and Thinking-picked skills. Slash takes precedence, then Thinking,
        # dedup preserving order. Selections are split by PHASE inside
        # agent.skill_tools[name]["PHASE"]. Actual execution happens after
        # the practice is loaded — see the BEFORE / CONTEXT / AFTER hooks
        # below. Replaces the previous "force habit=TOOL_PICK" flow.
        # `THINKING_TARGETS.tools` defaults to True (matches habit / books /
        # web_search default) — Thinking's tool choice is honored unless the
        # user explicitly opts out via the multiselect.
        _slash_pick = in_execution.get("_SLASH_SKILL_PICK") or None
        _thinking_tools_target_on = bool(_targets.get("tools", True))
        # Only hand the decision over when Thinking actually produced one:
        # an empty result (Thinking off, or its call failed) must not strip
        # the agent's default skills.
        _candidate_picks = in_execution.get("_CANDIDATE_SKILL_PICKS") or []
        _thinking_decides = bool(_thinking_tools_target_on and thinking_result)
        _selected_skills = _collect_skill_selections(
            agent,
            thinking_result if _thinking_tools_target_on else None,
            slash_pick=_slash_pick,
            user_query=user_query,
            manual_picks=in_execution.get("_MANUAL_SKILL_PICKS") or [],
            candidate_picks=_candidate_picks,
            thinking_decides=_thinking_decides,
        )
        in_execution["_SELECTED_SKILLS"] = _selected_skills

        # The WebSearch flag path searches on its own behalf, so a declined
        # WebSearch SKILL has to take the flag down with it — otherwise the
        # turn searches anyway and only the attribution changes.
        if cfg["web_search"] and _thinking_decides:
            _sel_all = set(_selected_skills["BEFORE"]) | set(_selected_skills["AFTER"]) \
                        | set(_selected_skills["FLAGS"])
            if any((n == "WebSearch" or n.startswith("WebSearch_")) and n not in _sel_all
                    for n in _candidate_picks):
                cfg["web_search"] = False

        # Fold the selected flag skills into the settings every chain parses.
        # Done here rather than in the UI alone so a Thinking-picked or
        # magic-word-triggered flag reaches the chains too.
        for _fs in (_selected_skills.get("FLAGS") or []):
            _exec_key = (dma.FLAG_SKILLS.get(_fs) or {}).get("EXEC_KEY")
            if _exec_key:
                in_execution[_exec_key] = True
        if in_execution.get("MATCH_INPUT_LANGUAGE"):
            # The auto-language policy lives in the system prompt, so it has to
            # arrive as a PERSONALITY override. Rebind instead of mutating the
            # caller's dict.
            _pers_auto = dict((in_overwrite_items or {}).get("PERSONALITY") or {})
            _pers_auto["LANGUAGE"] = "__AUTO__"
            in_overwrite_items = {**(in_overwrite_items or {}), "PERSONALITY": _pers_auto}

        # Book selection: auto-add based on Thinking output
        if thinking_result and _targets.get("books", True) and "books" in thinking_result:
            for book_data in agent.agent.get("BOOK", []):
                if book_data["RAG_NAME"] in thinking_result["books"]:
                    if book_data not in in_add_knowledge:
                        in_add_knowledge.append(book_data)

        practice_file = agent.habit[habit]["PRACTICE"]
        habit_add_knowledge = agent.habit[habit].get("ADD_KNOWLEDGE", [])
        practice = dmu.read_json_file(practice_folder_path + practice_file)

        chains = practice["CHAINS"]
        last_idx = len(chains) - 1

        # Phase 7: if chain.PERSONAS="THINKING" appears in the practice, auto-select via PersonaSelector
        # Candidate pool is the picked personas; max count is execution["MAX_PERSONAS"] / setting.yaml
        # When THINKING_TARGETS.personas is False, skip selection (_resolve_step_personas falls back to UI selection)
        _personas_target_on = _targets.get("personas", True) if isinstance(_targets, dict) else True
        # PERSONAS_ALL: everyone selected answers, so there is nothing to pick
        # and MAX_PERSONAS does not apply.
        _personas_all = bool(in_execution.get("PERSONAS_ALL"))
        if (_personas_target_on or _personas_all) and any(c.get("PERSONAS") == "THINKING" for c in chains):
            _max_p = int(in_execution.get("MAX_PERSONAS",
                                           system_setting_dict.get("MAX_PERSONAS", 3)))
            # Someone left out of the pick must not answer, so the rest of the ORG
            # is never added. A caller with no list to pick from (the API without
            # `personas`) gets the whole ORG; the WebUI, where an empty list is
            # also a choice, sets PERSONAS_SELECTED_ONLY.
            _candidates = list(in_personas or ([in_persona] if in_persona else []))
            if (not _candidates and isinstance(in_org, dict) and in_org
                    and not in_execution.get("PERSONAS_SELECTED_ONLY")):
                try:
                    import DigiM_AgentPersona as dap
                    _candidates = dap.find_personas_by_org(in_org, template_agent=in_agent_file,
                                                           persona_files=agent.agent.get("PERSONA_FILES") or None,
                                                           source=agent.agent.get("PERSONA_SOURCE"))
                except Exception as _e:
                    _candidates = []
            if _personas_all:
                _selected_ids = [p.get("persona_id") for p in _candidates]
                _select_reason = "all selected personas answer (PERSONAS_ALL)"
            elif len(_candidates) <= 1:
                # Nothing to choose between.
                _selected_ids = [p.get("persona_id") for p in _candidates]
                _select_reason = "only one persona is selected" if _candidates else "no persona is selected"
            else:
                # Select via PersonaSelector
                dmmsg.status(session, "personas_selecting", service_info, max=_max_p)
                yield service_info, user_info, f"[STATUS]Selecting personas (up to {_max_p}, candidates: {len(_candidates)})", {}
                # A follow-up such as "what about their response?" names no topic,
                # so the selector reads it against the conversation digest.
                _sel_context = ""
                if cfg["memory_use"] and session.chat_history_active_dict:
                    _, _, _sel_dd = session.get_history_max_digest()
                    _sel_context = _sel_dd.get("text", "") if isinstance(_sel_dd, dict) else ""
                try:
                    _selected_ids, _select_reason, _, _, _ = dmt.call_function_by_name(
                        service_info, user_info, "select_personas",
                        session_id, session_name,
                        dma.resolve_support_agent(
                            agent.agent.get("SUPPORT_AGENT", {}).get(
                                "PERSONA_SELECTOR", "agent_65PersonaSelector.json"),
                            agent.agent),
                        user_query, _candidates, max_personas=_max_p,
                        context_text=_sel_context,
                    )
                except Exception as _e:
                    _selected_ids, _select_reason = [], f"selector error: {_e}"
            _by_id = {p.get("persona_id"): p for p in _candidates}
            _thinking_personas = [_by_id[pid] for pid in _selected_ids if pid in _by_id]
            # Save into the Thinking result (consumed by _resolve_step_personas in the chain loop)
            in_execution.setdefault("_THINKING_RESULT", {})
            in_execution["_THINKING_RESULT"]["personas"] = _thinking_personas
            in_execution["_THINKING_RESULT"]["personas_reason"] = _select_reason
            in_execution["_THINKING_RESULT"]["personas_selected_ids"] = _selected_ids
            yield service_info, user_info, f"[STATUS]Personas selected: {len(_thinking_personas)} ({', '.join(p.get('name','?') for p in _thinking_personas)})", {}

        # A closing step that compares the personas' answers has nothing to compare
        # when at most one answers. Only steps at the end are dropped, so OUTPUT_<n>
        # keeps its meaning and the last one left streams and starts the digest.
        if chains[-1].get("SKIP_IF_SINGLE_PERSONA") and all(
                len(_resolve_step_personas(c["PERSONAS"], in_personas, in_agent_file, in_execution)) <= 1
                for c in chains if c.get("PERSONAS")):
            while len(chains) > 1 and chains[-1].get("SKIP_IF_SINGLE_PERSONA"):
                chains = chains[:-1]
            last_idx = len(chains) - 1

        # -------- SKILL orchestrator (BEFORE) --------
        # One loop for every BEFORE skill, run in SKILL.ORDER. MERGE decides
        # where the result goes; none of them becomes a turn, so the practice
        # chain keeps the sub_seq it would have had with no skills selected.
        _sel = in_execution.get("_SELECTED_SKILLS") or {"BEFORE": [], "AFTER": []}
        _skill_ctx_logs = {}

        for _sk in _sel.get("BEFORE") or []:
            _cfg_sk = agent.skill_tools.get(_sk) or {}
            _merge = _cfg_sk.get("MERGE") or "CONTEXT"
            _st = dmmsg.skill(session, [_sk], "BEFORE", service_info)
            yield service_info, user_info, "[STATUS]" + _st, {}
            _add_info = dict(_cfg_sk.get("ARGS_HINT") or {})
            _skill_input = user_query
            _is_ws = _sk == "WebSearch" or str(_sk).startswith("WebSearch_")
            _ws_plan, _ws_plan_log = None, {}
            if _is_ws:
                # A WebSearch SKILL used to receive the bare question, with no
                # situation, date, digest or Thinking query — so "yesterday"
                # was resolved against the engine's own today.
                _ws_digest = ""
                if cfg["memory_use"] and session.chat_history_active_dict:
                    _, _, _dd = session.get_history_max_digest()
                    _ws_digest = _dd.get("text", "") if isinstance(_dd, dict) else ""
                _ws_main, _ws_support = _situation_prompts(in_situation)
                _ws_plan = dmt.plan_web_search(
                    user_query, thinking_result or {}, _ws_digest, _ws_main, _ws_support,
                    dmt.web_search_max_queries(cfg["web_search_max_queries"]))
                _skill_input = dmt.plan_search_text(_ws_plan)
                if _sk == "WebSearch":
                    _add_info.setdefault("engine", cfg["web_search_engine"]
                                         or system_setting_dict.get("WEB_SEARCH_DEFAULT", "Perplexity"))
            _wsc = in_execution.get("_WEB_SEARCH_CACHE") or {}
            if (_sk == "WebSearch" and _wsc.get("result_text") is not None
                    and _wsc.get("engine") == _add_info.get("engine")
                    and _wsc.get("search_text") == _skill_input):
                _skill_out = _wsc["result_text"]
                _skill_exp = _wsc.get("urls") or []
                _skill_meta = {"model": "", "prompt_token": 0, "response_token": 0,
                               "error": False, "cached": True}
                _ws_plan_log = _wsc.get("plan") or {}
            elif _ws_plan and len(_ws_plan) > 1:
                _st = dmmsg.status(session, "web_search_multi", service_info, count=len(_ws_plan))
                yield service_info, user_info, "[STATUS]" + _st, {}
                _t0 = time.perf_counter()
                _skill_out, _skill_exp, _ws_searches = dmt.run_web_search_plan(
                    service_info, user_info, session_id, session_name, in_agent_file,
                    _ws_plan, engine=_add_info.get("engine"), skill=_sk)
                _skill_meta = {"model": "", "prompt_token": 0, "response_token": 0,
                               "error": not _skill_out,
                               "duration_sec": round(time.perf_counter() - _t0, 3)}
                if not _skill_out:
                    _skill_out = f"[Error running SKILL:{_sk}] " + "; ".join(
                        s["error"] for s in _ws_searches if s.get("error"))
                _ws_plan_log = dict(dmt.plan_log(_ws_plan, thinking_result), searches=_ws_searches)
            else:
                _skill_out, _skill_exp, _skill_meta = _invoke_skill(
                    service_info, user_info, session_id, session_name,
                    in_agent_file, _sk, _skill_input, add_info=_add_info,
                )
            _wrapped = ""
            if _skill_out and not _skill_meta.get("error"):
                if _merge == "CONTEXT":
                    _wrapped = dmt.wrap_skill_context(_sk, _skill_out, _cfg_sk.get("HEADER"), _skill_exp)
                elif _merge == "PROMPT":
                    _wrapped = dmt.wrap_skill_prompt(_sk, _skill_out, _cfg_sk.get("HEADER"))
            if _wrapped:
                user_query = f"{user_query}\n{_wrapped}"
            _skill_ctx_logs[_sk] = {
                "phase": "BEFORE",
                "merge": _merge,
                "order": _cfg_sk.get("ORDER"),
                "header": _cfg_sk.get("HEADER") or "",
                "as_reference": bool(_cfg_sk.get("AS_REFERENCE", True)),
                "raw": _skill_out,
                "wrapped": _wrapped,
                "export_contents": _skill_exp or [],
                "input": _skill_input,
                "model": _skill_meta.get("model", ""),
                "prompt_token": _skill_meta.get("prompt_token", 0),
                "response_token": _skill_meta.get("response_token", 0),
                "duration_sec": _skill_meta.get("duration_sec"),
                "error": bool(_skill_meta.get("error")),
            }
            if _ws_plan_log:
                _skill_ctx_logs[_sk]["plan"] = _ws_plan_log
        # Stash BEFORE logs on the practice-execution so downstream can
        # persist them into `prompt.skills` (mirrors how `web_search_log`
        # is persisted via `prompt.web_search`).
        in_execution["_SKILL_CONTEXT_LOGS"] = _skill_ctx_logs

        for i, chain in enumerate(chains):
            # Reflect chain progress in the status
            if len(chains) > 1:
                _st = dmmsg.status(session, "chain_running", service_info,
                                   index=i + 1, count=len(chains), type=chain['TYPE'])
                yield service_info, user_info, "[STATUS]" + _st, {}
            result = {}
            model_type = chain["TYPE"]
            input = ""
            output = ""
            import_contents = []
            export_contents = []
            # Record the step's starting sub_seq so that even multi-persona runs can be referenced from the next step as OUTPUT_<starting sub_seq>
            _step_start_sub_seq = sub_seq

            # When TYPE is "LLM"
            if model_type in ["LLM", "IMAGEGEN"]:
                setting = chain["SETTING"]
                agent_file = setting["AGENT_FILE"] if setting["AGENT_FILE"] != "USER" else in_agent_file
                if setting["OVERWRITE_ITEMS"] == "USER":
                    overwrite_items = in_overwrite_items
                else:
                    # Merge practice settings on top of in_overwrite_items (engine selection etc.); practice wins
                    overwrite_items = dict(in_overwrite_items)
                    if setting["OVERWRITE_ITEMS"]:
                        dmu.update_dict(overwrite_items, setting["OVERWRITE_ITEMS"])
                add_knowledge = []
                for ak in setting["ADD_KNOWLEDGE"]:
                    if "USER" in setting["ADD_KNOWLEDGE"]:
                        add_knowledge.extend(habit_add_knowledge)
                    else:
                        add_knowledge.append(ak)
                for ak in in_add_knowledge:
                    add_knowledge.append(ak)

                prompt_temp_cd = setting["PROMPT_TEMPLATE"]

                # B-3: USER_INPUT resolution
                user_input = _resolve_user_input(setting["USER_INPUT"], user_query, results)

                # B-3: Content resolution
                import_contents = _resolve_contents(setting["CONTENTS"], in_contents, results)

                # Set up the situation
                situation = {}
                if setting["SITUATION"] == "USER":
                    situation = in_situation
                else:
                    situation["TIME"] = in_situation["TIME"] if setting["SITUATION"]["TIME"] == "USER" else setting["SITUATION"]["TIME"]
                    situation["SITUATION"] = in_situation["SITUATION"] if setting["SITUATION"]["SITUATION"] == "USER" else setting["SITUATION"]["SITUATION"]

                seq_limit = chain.get("PreSEQ", "")
                sub_seq_limit = chain.get("PreSubSEQ", "")

                # Mid-chain digest background threads do not UNLOCK (only the last chain UNLOCKs)
                _is_last_chain = (i == last_idx)
                execution = {
                    "CONTENTS_SAVE":     cfg["contents_save"],
                    "MEMORY_USE":        cfg["memory_use"] and setting.get("MEMORY_USE", True),
                    "MEMORY_SAVE":       cfg["memory_save"],
                    "MEMORY_SIMILARITY": cfg["memory_similarity"],
                    "MAGIC_WORD_USE":    cfg["magic_word_use"],
                    "STREAM_MODE":       cfg["stream_mode"],
                    "SAVE_DIGEST":       cfg["save_digest"],
                    "META_SEARCH":       cfg["meta_search"] and setting.get("META_SEARCH", True),
                    "RAG_QUERY_GENE":    cfg["RAG_query_gene"] and setting.get("RAG_QUERY_GENE", True),
                    "WEB_SEARCH":        setting.get("WEB_SEARCH", cfg["web_search"]),
                    "WEB_SEARCH_ENGINE": cfg["web_search_engine"],
                    "WEB_SEARCH_GUARDRAIL": setting.get("WEB_SEARCH_GUARDRAIL", cfg["web_search_guardrail"]),
                    "INSERT_CITATIONS":  setting.get("INSERT_CITATIONS", cfg["insert_citations"]),
                    # Formatting/citation toggles from the WebUI. Without
                    # these lines the per-chain execution dict silently
                    # dropped them and `_parse_execution_settings` fell
                    # back to False — Diagrams / Emphasis / Reference
                    # Knowledge never fired even when the boxes were on.
                    "CITE_KNOWLEDGE":    cfg["cite_knowledge"],
                    "DIAGRAM_MODE":      cfg["diagram_mode"],
                    "EMPHASIS_MODE":     cfg["emphasis_mode"],
                    "PRIVATE_MODE":      cfg["private_mode"],
                    "THINKING_MODE":     cfg["thinking_mode"],
                    "_THINKING_LOG":     in_execution.get("_THINKING_LOG", {}),
                    "_THINKING_RESULT":  in_execution.get("_THINKING_RESULT", {}),
                    # CONTEXT-phase SKILL logs — mirrors _THINKING_LOG so the
                    # per-chain DigiMatsuExecute can persist them into
                    # `prompt.skills` (visible in Detail Info → User query).
                    "_SKILL_CONTEXT_LOGS": in_execution.get("_SKILL_CONTEXT_LOGS", {}),
                    # The whole per-phase selection, so the turn records which
                    # SKILLs ran — including the flag ones, which leave no log
                    # of their own because they are never invoked.
                    "_SELECTED_SKILLS":  in_execution.get("_SELECTED_SKILLS", {}),
                    # Practice unlocks itself once the digest is done too:
                    # AFTER skills and the turn's SETTING row are written
                    # after the last chain, and a reader that sees UNLOCKED
                    # reloads the turn as final.
                    "_UNLOCK_ON_DIGEST": False,
                    # User Memory: propagate the immediate UI override downstream (None=unspecified -> downstream falls back to user master / system default)
                    "USER_MEMORY_LAYERS": in_execution.get("USER_MEMORY_LAYERS"),
                    # Propagate the multi-persona parallel-execution flags to the downstream DigiMatsuExecute
                    "_SEQ_OVERRIDE":     in_execution.get("_SEQ_OVERRIDE"),
                    "_PERSONA_TURN":     in_execution.get("_PERSONA_TURN"),
                    "_TURN_OTHERS":      in_execution.get("_TURN_OTHERS"),
                    "_DISCUSSION":       in_execution.get("_DISCUSSION"),
                    "_KEEP_CONTENTS":    in_execution.get("_KEEP_CONTENTS"),
                    "_CONTENTS_CACHE":   in_execution.get("_CONTENTS_CACHE"),
                    "_SUB_SEQ_START":    in_execution.get("_SUB_SEQ_START"),
                    "_SESSION_BASE_PATH": in_execution.get("_SESSION_BASE_PATH", ""),
                    "_META_QUERY_TEXT":  _meta_query_text,
                    # AgentSearch shared recursion counter — pass-through so nested
                    # AgentSearch calls keep honoring the same cap.
                    "_AGENT_SEARCH_STATE": in_execution.get("_AGENT_SEARCH_STATE"),
                }

                # Phase 6/7: Decide multi-persona parallel execution within a step based on chain.PERSONAS
                step_personas = _resolve_step_personas(chain.get("PERSONAS"), in_personas, in_agent_file, in_execution)
                # A persona engine the agent lacks stops the turn before anyone answers.
                dma.check_persona_engines(agent_file, step_personas)

                response = ""
                # Use rag_query_text only for the first chain step
                _rag_query_text_for_step = in_rag_query_text if i == 0 else ""

                if len(step_personas) >= 2:
                    # ---- Multi-persona execution, by PERSONAS_MODE ----
                    _p_mode = personas_mode(in_execution)
                    yield service_info, user_info, (
                        f"[STATUS]chain[{i}] {len(step_personas)} personas: "
                        + {"INDEPENDENT": "answering in parallel...", "SEE_OTHERS": "answering in turn...",
                           "DISCUSSION": "discussing...", "FREE_TALK": "talking freely..."}[_p_mode]), {}
                    # Lock in the seq up-front (when _SEQ_OVERRIDE is unset)
                    if execution.get("_SEQ_OVERRIDE") is None:
                        _step_seq = session.get_seq_history() + 1 if sub_seq == 1 else session.get_seq_history()
                        execution["_SEQ_OVERRIDE"] = _step_seq
                    _persona_responses = []

                    def _run_step_persona(p_idx, persona, others, discussion):
                        local_sub_seq = sub_seq + p_idx
                        local_resp = ""
                        _p_exec = dict(execution, _PERSONA_TURN=True, _TURN_OTHERS=others or None,
                                       _DISCUSSION=discussion, _KEEP_CONTENTS=True)
                        try:
                            for _r_svc, _r_usr, _chunk, _exp, _oref in DigiMatsuExecute(
                                    service_info, user_info, session_id, session_name, agent_file, model_type,
                                    local_sub_seq, user_input, import_contents, situation, overwrite_items,
                                    add_knowledge, prompt_temp_cd, _p_exec, seq_limit, sub_seq_limit,
                                    persona=persona, rag_query_text=_rag_query_text_for_step):
                                if _chunk and not _chunk.startswith("[STATUS]"):
                                    local_resp += _chunk
                        except Exception as _e:
                            local_resp = f"[ERROR] {_e}"
                        return {"persona_id": persona.get("persona_id", ""), "persona_name": persona.get("name", ""),
                                "sub_seq": local_sub_seq, "text": local_resp}

                    _eng = agent.agent["ENGINE"].get("LLM") or {}

                    def _count(text):
                        try:
                            return dmu.count_token(_eng.get("TOKENIZER"), _eng.get("MODEL"), text)
                        except Exception:
                            return len(text)

                    for _rec in _run_personas(step_personas, in_execution, _run_step_persona, _count,
                                              query=_rag_query_text_for_step or user_input):
                        _rnd, _rmk = _rec.get("round"), _rec.get("remark")
                        # The merged text says which remark it was: one persona speaks more than once.
                        _persona_responses.append(dict(_rec, persona_name=(
                            f"{_rec['persona_name']}（{_rnd}巡目）" if _rnd
                            else f"{_rec['persona_name']}（発言{_rmk}）" if _rmk else _rec["persona_name"])))
                        yield service_info, user_info, (f"[STATUS]chain[{i}] {_rec['persona_name']} done"
                                                        + (f" (round {_rnd})" if _rnd else f" (remark {_rmk})" if _rmk else "")), {}

                    # Sort by sub_seq (stabilize save order)
                    _persona_responses.sort(key=lambda r: r["sub_seq"])
                    # A persona step yields only status lines and hands the next step a
                    # merged text, so a caller that needs who said what (AgentSearch)
                    # reads the answers from here.
                    in_execution.setdefault("_PERSONA_RESULTS", []).extend(
                        {"chain": i, "persona_id": _r.get("persona_id", ""),
                         "persona_name": _r.get("persona_name", ""), "text": _r.get("text", "")}
                        for _r in _persona_responses)

                    # Attach setting.memory_flg="N" / chain_index / chain_role to each persona sub_seq
                    _seq_str = str(execution["_SEQ_OVERRIDE"])
                    for _r in _persona_responses:
                        try:
                            session.update_subseq_setting(_seq_str, str(_r["sub_seq"]), {
                                "memory_flg": "N",
                                "chain_index": i,
                                "chain_role": "persona",
                            })
                        except Exception:
                            pass

                    # Apply PERSONA_MERGE (output text = the output passed to the next step)
                    _merge_method = chain.get("PERSONA_MERGE", "summary")
                    _merge_level = chain.get("PERSONA_MERGE_LEVEL", "medium")
                    response = _apply_persona_merge(
                        _merge_method, _persona_responses, user_input, _merge_level,
                        service_info, user_info, session_id, session_name, agent.support_agent
                    )

                    # Advance sub_seq by the number of answers (a discussion has more than one per persona)
                    sub_seq += len(_persona_responses) - 1   # The loop tail adds +1
                    _consume_uploads(import_contents)

                else:
                    # ---- Existing path: single-persona execution (or in_persona) ----
                    # A step that resolved to exactly one persona (PersonaSelector
                    # picked one, or a one-ID list) must run as that persona; in_persona
                    # is unset on this path, so the template agent answered instead.
                    _single_persona = step_personas[0] if len(step_personas) == 1 else in_persona
                    for response_service_info, response_user_info, response_chunk, export_contents, output_reference in DigiMatsuExecute(
                            service_info, user_info, session_id, session_name, agent_file, model_type,
                            sub_seq, user_input, import_contents, situation, overwrite_items,
                            add_knowledge, prompt_temp_cd, execution, seq_limit, sub_seq_limit,
                            persona=_single_persona, rag_query_text=_rag_query_text_for_step):
                        if not last_only or i == last_idx:
                            yield response_service_info, response_user_info, response_chunk, output_reference
                        if response_chunk and not response_chunk.startswith("[STATUS]"):
                            response += response_chunk
                    if _is_last_chain and output_reference.get("_digest_bg_started", False):
                        _digest_bg_started = True

                input = user_input
                output = response

            elif model_type == "TOOL":
                seq = session.get_seq_history() + 1 if sub_seq == 1 else session.get_seq_history()
                setting = chain["SETTING"]

                # B-3: USER_INPUT resolution
                user_input = _resolve_user_input(
                    setting["USER_INPUT"], user_query, results) if "USER_INPUT" in setting else ""
                input = user_input

                # B-3: Content resolution
                import_contents = _resolve_contents(
                    setting["CONTENTS"], in_contents, results) if "CONTENTS" in setting else []

                agent_file = setting["AGENT_FILE"] if "AGENT_FILE" in setting and setting["AGENT_FILE"] != "USER" else in_agent_file
                add_info = setting.get("ADD_INFO", {})

                timestamp_begin = str(datetime.now())
                tool_result = dmt.call_function_by_name(
                    service_info, user_info, setting["FUNC_NAME"],
                    session_id, session_name, agent_file, input, import_contents, add_info)
                output = ""
                export_contents = []
                if inspect.isgenerator(tool_result):
                    for resp_svc, resp_usr, chunk, exp in tool_result:
                        output += dmu.sanitize_text(str(chunk)) if chunk else ""
                        if exp is not None:
                            export_contents = exp
                        if not last_only or i == last_idx:
                            yield resp_svc, resp_usr, chunk, {}
                    response_service_info = resp_svc
                    response_user_info = resp_usr
                else:
                    response_service_info, response_user_info, output, export_contents = tool_result
                    if not last_only or i == last_idx:
                        yield response_service_info, response_user_info, output, {}
                timestamp_end = str(datetime.now())

                # B-5: Bulk-save TOOL execution logs
                session.save_history_batch(str(seq), {
                    str(sub_seq): {
                        "setting": {
                            "response_service_info": response_service_info,
                            "response_user_info": response_user_info,
                            "session_name": session.session_name,
                            "situation": in_situation,
                            "type": model_type,
                            "agent_file": in_agent_file,
                            "name": practice["NAME"],
                            "tool": setting["FUNC_NAME"]
                        },
                        "prompt": {
                            "role": "neither",
                            "timestamp": timestamp_begin,
                            "text": input,
                            "query": {"token": 0, "input": input, "text": input,
                                      "contents": import_contents, "situation": {}}
                        },
                        "response": {
                            "role": "neither",
                            "timestamp": timestamp_end,
                            "token": 0,
                            "text": output,
                            "export_contents": export_contents
                        }
                    }
                })

            elif model_type == "TOOL_PICK":
                # Engine-agnostic SKILL dispatch: ask the agent's LLM which tool(s) to call
                # via a JSON reply, then run each picked tool through call_function_by_name.
                # Works on any provider — no provider-native function-calling required.
                seq = session.get_seq_history() + 1 if sub_seq == 1 else session.get_seq_history()
                setting = chain["SETTING"]

                user_input = _resolve_user_input(
                    setting["USER_INPUT"], user_query, results) if "USER_INPUT" in setting else user_query
                input = user_input

                import_contents = _resolve_contents(
                    setting["CONTENTS"], in_contents, results) if "CONTENTS" in setting else []

                agent_file = setting["AGENT_FILE"] if "AGENT_FILE" in setting and setting["AGENT_FILE"] != "USER" else in_agent_file
                add_info_base = setting.get("ADD_INFO", {})
                # SETTING.TOOL_LIST overrides the agent's SKILL.TOOL_LIST when
                # present. Otherwise, if Thinking picked a narrower list, use
                # that (in_execution["_THINKING_TOOL_LIST"] set upstream).
                allowed_names = setting.get("TOOL_LIST")
                if allowed_names is None:
                    _tt = in_execution.get("_THINKING_TOOL_LIST")
                    if _tt:
                        allowed_names = list(_tt)

                timestamp_begin = str(datetime.now())
                pick_agent = dma.DigiM_Agent(agent_file)
                tool_calls, raw_response, _model_name, _pt, _rt = dmt.pick_tools(
                    pick_agent, user_input,
                    allowed_names=allowed_names,
                    situation_prompt=str(in_situation) if in_situation else "",
                )

                output_parts = []
                export_contents = []
                for call in tool_calls:
                    call_name = call.get("name", "")
                    call_input, call_add_info = dmtr.split_args_to_uniform_signature(call.get("args", {}))
                    merged_add_info = {**add_info_base, **call_add_info}
                    tool_result = dmt.call_function_by_name(
                        service_info, user_info, call_name,
                        session_id, session_name, agent_file,
                        call_input or input, import_contents, merged_add_info)
                    if inspect.isgenerator(tool_result):
                        _out = ""
                        for resp_svc, resp_usr, chunk, exp in tool_result:
                            _out += dmu.sanitize_text(str(chunk)) if chunk else ""
                            if exp is not None:
                                export_contents = exp
                        response_service_info, response_user_info = resp_svc, resp_usr
                        output_parts.append(f"[{call_name}] {_out}")
                    else:
                        response_service_info, response_user_info, _out, _exp = tool_result
                        if _exp:
                            export_contents = _exp
                        output_parts.append(f"[{call_name}] {_out}")

                output = "\n\n".join(output_parts) if output_parts else raw_response
                if not last_only or i == last_idx:
                    yield service_info, user_info, output, {}
                timestamp_end = str(datetime.now())

                session.save_history_batch(str(seq), {
                    str(sub_seq): {
                        "setting": {
                            "response_service_info": service_info,
                            "response_user_info": user_info,
                            "session_name": session.session_name,
                            "situation": in_situation,
                            "type": model_type,
                            "agent_file": agent_file,
                            "name": practice["NAME"],
                            "tool_calls": tool_calls,
                            "raw_response": raw_response,
                        },
                        "prompt": {
                            "role": "neither",
                            "timestamp": timestamp_begin,
                            "text": input,
                            "query": {"token": 0, "input": input, "text": input,
                                      "contents": import_contents, "situation": {}}
                        },
                        "response": {
                            "role": "neither",
                            "timestamp": timestamp_end,
                            "token": 0,
                            "text": output,
                            "export_contents": export_contents
                        }
                    }
                })

            # Collect results into the list
            # For multi-persona execution, use the step's starting sub_seq (stabilizes OUTPUT_<n> references)
            result["SubSEQ"] = _step_start_sub_seq
            result["TYPE"] = model_type
            result["INPUT"] = input
            chat_history_dict = session.get_history()
            seq = session.get_seq_history()
            # This turn is in history only when MEMORY_SAVE is on. An AgentSearch
            # child runs with MEMORY_SAVE=False, so on the parent's first turn
            # there is no seq to read back at all (KeyError: '0'), and on later
            # turns the lookup silently lands on an unrelated turn.
            _turn = {}
            if cfg["memory_save"]:
                _turn = (chat_history_dict.get(str(seq)) or {}).get(str(sub_seq)) or {}
            _turn_contents = ((_turn.get("prompt") or {}).get("query") or {}).get("contents") or []
            result["IMPORT_CONTENTS"] = [
                str(Path(session.session_folder_path) / "contents" / item["file_name"])
                for item in _turn_contents
            ]
            result["OUTPUT"] = output
            result["EXPORT_CONTENTS"] = export_contents
            results.append(result)
            sub_seq += 1

        # -------- SKILL orchestrator (AFTER) --------
        # Nothing here becomes a turn. REPLACE skills edit the answer of
        # record; APPEND / RECORD skills are stored beside it so memory,
        # digests and analytics keep seeing the answer the agent gave.
        _after_seq = session.get_seq_history()
        # Two views of the same answer, because they are not interchangeable.
        # A rewriter has to edit the answer of record, and citation markers and
        # the `## Reference Info` section are added while the entry is written
        # — so the in-memory output is only a pre-citation draft. Skills that
        # produce something new keep receiving that draft, as they always did.
        _after_input_text = (results[-1]["OUTPUT"] if results else "") or user_query
        _answer_sub_seq, _answer_text = _saved_answer(session, _after_seq) if cfg["memory_save"] \
            else (None, "")
        _after_all = list(_sel.get("AFTER") or [])
        _replace_names = [n for n in _after_all
                           if (agent.skill_tools.get(n) or {}).get("MERGE") == "REPLACE"]
        _other_names = [n for n in _after_all if n not in _replace_names]
        _skill_resp_logs = {}

        # REPLACE — a rewriter never sees the citation list or the knowledge
        # dump: those rows are parsed elsewhere and must survive verbatim.
        if _replace_names:
            _body, _tail = dmu.split_display_only_sections(
                _answer_text or _after_input_text)
            # One line for the whole REPLACE group, so the UI does not look
            # like it is doing N separate things.
            # The answer stays on screen while it is being rewritten.
            _st = dmmsg.skill(session, list(_replace_names), "AFTER", service_info,
                              response=_answer_text or _after_input_text)
            yield service_info, user_info, "[STATUS]" + _st, {}
            _new_body, _replace_logs = _run_replace_skills(
                service_info, user_info, session_id, session_name, in_agent_file,
                agent, _replace_names, _body)
            _skill_resp_logs.update(_replace_logs)
            if _new_body and _new_body.strip() != _body.strip():
                _rewritten = _new_body.rstrip() + _tail
                _answer_text = _rewritten
                _after_input_text = _new_body.rstrip()
                if results:
                    results[-1]["OUTPUT"] = _rewritten
                if _answer_sub_seq is not None:
                    session.set_response_text_history(
                        str(_after_seq), str(_answer_sub_seq), _rewritten,
                        rewrite={"skill": "+".join(_replace_names),
                                 "skills": _replace_names,
                                 "original": _body,
                                 "chars": len(_new_body.rstrip()),
                                 "timestamp": str(datetime.now())},
                    )

        # APPEND / RECORD — recorded next to the answer, never inside it.
        for _sk in _other_names:
            _cfg_sk = agent.skill_tools.get(_sk) or {}
            _st = dmmsg.skill(session, [_sk], "AFTER", service_info,
                              response=_answer_text or _after_input_text)
            yield service_info, user_info, "[STATUS]" + _st, {}
            _skill_out, _skill_exp, _skill_meta = _invoke_skill(
                service_info, user_info, session_id, session_name,
                in_agent_file, _sk, _after_input_text,
                add_info=(_cfg_sk.get("ARGS_HINT") or {}),
            )
            _skill_resp_logs[_sk] = {
                "phase": "AFTER",
                "merge": _cfg_sk.get("MERGE") or "APPEND",
                "order": _cfg_sk.get("ORDER"),
                "header": dmt.render_skill_header(_cfg_sk.get("HEADER"), _sk,
                                                f"## SKILL:{_sk}"),
                "text": _skill_out,
                "export_contents": _skill_exp or [],
                "model": _skill_meta.get("model", ""),
                "prompt_token": _skill_meta.get("prompt_token", 0),
                "response_token": _skill_meta.get("response_token", 0),
                "duration_sec": _skill_meta.get("duration_sec"),
                "error": bool(_skill_meta.get("error")),
            }
        if _skill_resp_logs and _answer_sub_seq is not None:
            session.set_response_skills_history(
                str(_after_seq), str(_answer_sub_seq), _skill_resp_logs)

        # B-5: Bulk-save SEQ-level logs
        seq = session.get_seq_history()
        # A MEMORY_SAVE=False run in a session that has no saved turns (the
        # scheduler's throwaway compose session) has nothing to describe.
        # Writing the SETTING anyway leaves a seq 0 with no entries, and
        # activating the session lists it in the WebUI, whose history loader
        # then fails on the empty turn.
        if cfg["memory_save"] or session.get_history():
            session.save_history_batch(str(seq), seq_setting_data={
                "service_info": service_info,
                "user_info": user_info,
                "practice": practice
            })

            # Bulk-update the session status (collapses 7 YAML read/write cycles into 1)
            session.save_session_metadata(
                id=session.session_id,
                name=session.session_name,
                service_id=service_info["SERVICE_ID"],
                user_id=user_info["USER_ID"],
                agent=in_agent_file,
                last_update_date=str(datetime.now()),
                active="Y",
            )

    except Exception as e:
        # Persist a detailed error log (traceback + context) into the session folder
        # and into the global backend error log.
        _ctx = {
            "where": "DigiMatsuExecute_Practice",
            "session_id": session_id,
            "agent_file": in_agent_file,
            "persona_id": (in_persona or {}).get("persona_id") if isinstance(in_persona, dict) else "",
            "persona_name": (in_persona or {}).get("name") if isinstance(in_persona, dict) else "",
            "user_query_head": (user_query or "")[:200],
        }
        try:
            session.save_error_log(e, context=_ctx)
        except Exception:
            pass
        try:
            dms.save_global_error_log(e, context=_ctx)
        except Exception:
            pass
        if not in_execution.get("_NO_UNLOCK"):
            session.save_status("UNLOCKED", error=str(e))
        raise e

    finally:
        # During multi-persona parallel execution, the caller (MultiPersona) UNLOCKs collectively, so the inner Practice does not
        if not in_execution.get("_NO_UNLOCK"):
            if not _digest_bg_started:
                session.save_status("UNLOCKED")
            else:
                _unlock_after_digests(session)


# Wrapper generator for multi-persona parallel execution.
# personas empty / single -> single call to DigiMatsuExecute_Practice (existing behavior).
# 2+ -> parallel via ThreadPoolExecutor. Each persona is saved under the same seq with a different sub_seq;
#       after completion the seq's MEMORY_FLG="N" is set (to suppress automatic memory reference next turn).
#       Digest generation is skipped (SAVE_DIGEST=False). The parallel path does not stream;
#       each worker drains its generator and yields a [STATUS] chunk per finished persona.
def DigiMatsuExecute_MultiPersona(service_info, user_info, session_id, session_name,
                                   in_agent_file, user_query,
                                   in_contents=[], in_situation={}, in_overwrite_items={},
                                   in_add_knowledge=[], in_execution={}, in_personas=None,
                                   in_rag_query_text="", in_org=None):
    in_personas = list(in_personas or [])
    # Made here so the parallel personas, each running a Practice of its own,
    # share one cache for the attachments.
    in_execution = in_execution or {}
    if in_contents and "_CONTENTS_CACHE" not in in_execution:
        in_execution["_CONTENTS_CACHE"] = dmc.ContentsCache()

    # 0/1 persona: forward to the existing path (fully matches legacy behavior)
    if len(in_personas) <= 1:
        single_persona = in_personas[0] if in_personas else None
        yield from DigiMatsuExecute_Practice(
            service_info, user_info, session_id, session_name,
            in_agent_file, user_query, in_contents, in_situation,
            in_overwrite_items, in_add_knowledge, in_execution,
            in_persona=single_persona, in_rag_query_text=in_rag_query_text,
            in_org=in_org,
        )
        return

    # Phase 6: if the practice has chain.PERSONAS, delegate to the chain-level parallelism inside Practice.
    # (MultiPersona does not loop over the whole practice; pass in_personas to Practice instead.)
    # Magic-word-triggered habits' practices can also have chain.PERSONAS, so we scan every habit's practice.
    # Only the detection is guarded: an error inside the chain-level run must
    # surface, not fall through and run every persona's whole practice again.
    has_chain_personas = False
    try:
        agent_for_inspect = dma.DigiM_Agent(in_agent_file)
        # Determine the habit actually triggered by the magic word and check it first
        candidate_habits = []
        try:
            magic_habit = agent_for_inspect.set_practice_by_command(user_query)
            if magic_habit:
                candidate_habits.append(magic_habit)
        except Exception:
            pass
        # Also scan all habits' practices as a fallback
        for h_key in (agent_for_inspect.habit or {}):
            if h_key not in candidate_habits:
                candidate_habits.append(h_key)

        for h_key in candidate_habits:
            habit_practice_file = (agent_for_inspect.agent.get("HABIT", {})
                                   .get(h_key, {}).get("PRACTICE"))
            if not habit_practice_file:
                continue
            try:
                practice_data = dmu.read_json_file(str(Path(practice_folder_path) / habit_practice_file))
            except Exception:
                continue
            if practice_data and any(c.get("PERSONAS") for c in practice_data.get("CHAINS", [])):
                has_chain_personas = True
                break
    except Exception:
        pass

    if has_chain_personas:
        yield from DigiMatsuExecute_Practice(
            service_info, user_info, session_id, session_name,
            in_agent_file, user_query, in_contents, in_situation,
            in_overwrite_items, in_add_knowledge, in_execution,
            in_persona=None, in_rag_query_text=in_rag_query_text,
            in_personas=in_personas, in_org=in_org,
        )
        return

    # ---- 2+ personas: parallel execution ----
    max_workers_setting = system_setting_dict.get("MAX_PARALLEL_PERSONAS", 4)
    max_workers = min(len(in_personas), max(1, int(max_workers_setting)))

    # Lock the session and fix the seq up-front (avoid races between parallel workers)
    _session_base_path = in_execution.get("_SESSION_BASE_PATH", "")
    session = dms.DigiMSession(session_id, session_name, base_path=_session_base_path)
    _pre_locked = in_execution.get("_PRE_LOCKED", False)
    if _pre_locked:
        session.save_status("LOCKED")
    elif not dms.acquire_session_lock(session.session_id, status_path=session.session_status_path):
        raise Exception("Session is locked. Please unlock the session before executing.")
    seq = session.get_seq_history() + 1

    # Build per-persona execution settings (suppress serialized processing)
    def _make_exec(idx):
        e = dict(in_execution)
        e["_PRE_LOCKED"] = True
        e["_SEQ_OVERRIDE"] = seq
        e["_SUB_SEQ_START"] = idx + 1   # split sub_seq per persona
        e["SAVE_DIGEST"] = False         # multi-persona skips digest generation
        e["_NO_UNLOCK"] = True            # each persona's Practice does not UNLOCK (this wrapper does it once at the end)
        e["_PERSONA_TURN"] = True
        e["_KEEP_CONTENTS"] = True
        return e

    _p_mode = personas_mode(in_execution)

    def _run_one(idx, persona, others=None, discussion=None):
        last_oref = {}
        _e = _make_exec(idx)
        if others:
            _e["_TURN_OTHERS"] = others
        if discussion:
            _e["_DISCUSSION"] = discussion
        _text = ""
        rec = {"persona_id": persona.get("persona_id", ""), "persona_name": persona.get("name", ""),
               "persona": persona, "err": None}
        try:
            # Practice yields a 4-tuple (service_info, user_info, response_chunk, output_reference)
            for _yielded in DigiMatsuExecute_Practice(
                    service_info, user_info, session_id, session_name,
                    in_agent_file, user_query, in_contents, in_situation,
                    in_overwrite_items, in_add_knowledge, _e,
                    in_persona=persona, in_rag_query_text=in_rag_query_text):
                if isinstance(_yielded, tuple) and len(_yielded) >= 4:
                    _oref = _yielded[3]
                    if _oref:
                        last_oref = _oref
                    _chunk = _yielded[2]
                    if isinstance(_chunk, str) and _chunk and not _chunk.startswith("[STATUS]"):
                        _text += _chunk
        except Exception as e:
            _ctx = {
                "where": "DigiMatsuExecute_MultiPersona._run_one",
                "session_id": session_id,
                "agent_file": in_agent_file,
                "persona_id": persona.get("persona_id", ""),
                "persona_name": persona.get("name", ""),
                "user_query_head": (user_query or "")[:200],
            }
            try:
                session.save_error_log(e, context=_ctx)
            except Exception:
                pass
            try:
                dms.save_global_error_log(e, context=_ctx)
            except Exception:
                pass
            rec["err"] = str(e)
        rec["text"], rec["oref"] = _text, last_oref
        return rec

    yield service_info, user_info, (f"[STATUS]Running {len(in_personas)} personas: "
                                    + {"INDEPENDENT": "answering in parallel...", "SEE_OTHERS": "answering in turn...",
                                       "DISCUSSION": "discussing...", "FREE_TALK": "talking freely..."}[_p_mode]), {}

    try:
        _eng = (dma.DigiM_Agent(in_agent_file).agent["ENGINE"].get("LLM") or {})
    except Exception:
        _eng = {}

    def _count(text):
        try:
            return dmu.count_token(_eng.get("TOKENIZER"), _eng.get("MODEL"), text)
        except Exception:
            return len(text)

    errors = []
    try:
        # Inside the try, so the lock still comes off.
        dma.check_persona_engines(in_agent_file, in_personas)
        done_count = 0
        for rec in _run_personas(in_personas, in_execution, _run_one, _count,
                                 query=in_rag_query_text or user_query):
            done_count += 1
            pid, pname, err = rec["persona_id"], rec["persona_name"], rec["err"]
            if err:
                errors.append((pid, err))
                yield service_info, user_info, f"[STATUS]{pid}({pname}) error: {err}", {}
            else:
                yield service_info, user_info, (f"[STATUS]{pid}({pname}) done ({done_count}"
                                                + (f", round {rec['round']})" if rec.get("round")
                                                   else f", remark {rec['remark']})" if rec.get("remark")
                                                   else f"/{len(in_personas)})")), {}

        # After completion: mark this seq with MEMORY_FLG="N" (so multi-persona responses are excluded from next-turn memory)
        try:
            session.chg_seq_memory_flg(str(seq), "N")
        except Exception as e:
            yield service_info, user_info, f"[STATUS]MEMORY_FLG update failed: {e}", {}
    finally:
        _consume_uploads(in_contents)
        session.save_status("UNLOCKED")

    if errors:
        yield service_info, user_info, f"[STATUS]Done ({len(errors)} errors)", {"_persona_errors": errors}
    else:
        yield service_info, user_info, f"[STATUS]All personas done", {}
