"""Editing the agent files from the WebUI (Agent Maintenance).

The screen works on the text of AGENT_FOLDER/agent_*.json, not on a parsed copy:
a saved part replaces only its own span, so the rest of a hand-formatted file
keeps its layout and the diff stays the size of the edit.

A save is refused when the file changed after the editor opened it, or when it
fails validate(). The previous text is first copied to
AGENT_FOLDER/_backup/<agent>/. There is no rename and no delete: saved sessions,
practices and other agents refer to an agent by its file name (hide one with
DISPLAY: false).
"""
import hashlib
import json
import os
import re
import shutil
from datetime import datetime
from json.decoder import scanstring
from typing import Any, Dict, List, Tuple

import DigiM_Agent as dma
import DigiM_MstStore as dmms
import DigiM_Util as dmu

BACKUP_KEEP = 30
FILE_RE = re.compile(r"agent_[0-9A-Z][0-9A-Z][A-Za-z0-9_]+\.json")

# key: (type, required, what it holds)
SECTIONS = {
    "DISPLAY": (bool, True, "Whether the agent is offered in Select Agent."),
    "DISPLAY_NAME": (str, True, "Name shown in Select Agent."),
    "NAME": (str, True, "Name the agent calls itself."),
    "ACT": (str, True, "Role given in the system prompt."),
    "PURPOSE": (str, False, "What the agent is for (read by Thinking and Agent Search)."),
    "GROUP": (list, False, "User groups that can select the agent. Without it, everyone can."),
    "ORG": (list, False, "ORG / persona filters offered in the sidebar."),
    "PERSONA_SOURCE": ((str, list), False, "EXCEL / RDB / NOTION / BOTH (a list combines them)."),
    "PERSONA_FILES": (list, False, "Persona xlsx files in persona_data/."),
    "PERSONA_NOTION_DBS": (list, False, "Persona databases (notion_db master keys)."),
    "PERSONALITY": (dict, True, "Profile, speaking style and CHARACTER text."),
    "ENGINE": (dict, True, "Models by type (LLM / IMAGEGEN / TTS); DEFAULT names the one used."),
    "HABIT": (dict, True, "Magic words and the practice each one runs. DEFAULT is required."),
    "KNOWLEDGE": (list, True, "RAG entries searched every turn."),
    "BOOK": (list, False, "RAG entries picked by Thinking or by hand."),
    "DEFINE_CODE": (dict, False, "Values used as RAG filters."),
    "SKILL": (dict, True, "SKILL tools, their phase and defaults."),
    "THINKING": (dict, False, "Thinking Mode defaults."),
    "EXECUTION_DEFAULTS": (dict, False, "Initial values of Conversation Settings."),
    "FEEDBACK": (dict, True, "Where comments on answers are saved, and the columns."),
    "SUPPORT_AGENT": (dict, True, "Agents used for digests, queries, thinking and so on."),
    "RAG_QUERY_GENERATOR_MAX_CALLS": (int, False, "Old place of SUPPORT_AGENT.RAG_QUERY_GENERATOR.MAX_CALLS (used only by the list form)."),
    "AGENT_SEARCH_MAX_CALLS": (int, False, "Upper bound on Agent Search calls."),
}
_FEEDBACK_KEYS = {"ACTIVE", "SAVE_MODE", "SAVE_DB", "DEFAULT_CATEGORY", "FEEDBACK_ITEM_LIST", "FIELD_MAP"}
_FIELD_TYPES = {"title", "text", "number", "date", "category", "checkbox"}
_RETRIEVERS = {"Vector": "DB", "Graph": "GRAPH", "PageIndex": "PAGE_INDEX",
               "AgentSearch": "AGENT_SEARCH", "FunctionSearch": "FUNCTION_SEARCH"}
_BIG5 = ("Openness", "Conscientiousness", "Extraversion", "Agreeableness", "Neuroticism")


class Conflict(Exception):
    pass


# --------------------------------------------------------------- files --
def _folder() -> str:
    return dma.agent_folder_path


def _setting(key: str, default: str) -> str:
    return (dmu.read_yaml_file("setting.yaml") or {}).get(key, default)


def path(file: str) -> str:
    # The name comes from the browser; it must not be able to leave the folder.
    if not FILE_RE.fullmatch(file or ""):
        raise ValueError(f"not an agent file name: {file!r}")
    return os.path.join(_folder(), file)


def files() -> List[str]:
    return [f for f in dmu.get_files(_folder(), ".json") if FILE_RE.fullmatch(f)]


def label(file: str) -> str:
    try:
        d = dma._read_agent_json(file)
    except Exception:
        return f"{file}  (unreadable)"
    return f"{file}  {d.get('DISPLAY_NAME', '')}" + ("" if d.get("DISPLAY") else "  [hidden]")


def read_text(file: str) -> str:
    with open(path(file), encoding="utf-8", newline="") as f:
        return f.read()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse(text: str):
    """json.loads that also refuses a key written twice: JSON keeps the last
    one, so the first would be dropped without a word."""
    def _pairs(pairs):
        seen = set()
        for k, _ in pairs:
            if k in seen:
                raise ValueError(f"key {k!r} is written twice in one object")
            seen.add(k)
        return dict(pairs)
    return json.loads(text, object_pairs_hook=_pairs)


# --------------------------------------------------------------- spans --
_WS = re.compile(r"[ \t\r\n]*")


class _Node:
    def __init__(self, start, end, kids=None, is_list=False):
        self.start, self.end, self.kids, self.is_list = start, end, kids, is_list


def _ws(t, i):
    return _WS.match(t, i).end()


def _scan(t: str, i: int = 0) -> _Node:
    """Span of the value at `i` and, for a container, of each child. `t` must
    already be valid JSON."""
    i = _ws(t, i)
    if t[i] not in "{[":
        return _Node(i, json.JSONDecoder().raw_decode(t, i)[1])
    is_list, close = t[i] == "[", "]" if t[i] == "[" else "}"
    kids, j = [], _ws(t, i + 1)
    while t[j] != close:
        if is_list:
            key = len(kids)
        else:
            key, j = scanstring(t, j + 1)
            j = _ws(t, j) + 1
        kid = _scan(t, j)
        kids.append((key, kid))
        j = _ws(t, kid.end)
        if t[j] == ",":
            j = _ws(t, j + 1)
    return _Node(i, j + 1, kids, is_list)


def _find(t: str, p) -> _Node:
    node = _scan(t)
    for k in p:
        node = next(n for key, n in node.kids if key == k)
    return node


def _base_indent(t: str, i: int) -> str:
    line = t[t.rfind("\n", 0, i) + 1:i]
    return line[:len(line) - len(line.lstrip(" \t"))]


def sections(text: str) -> List[str]:
    return [k for k, _ in _scan(text).kids]


def parts(text: str, section: str) -> List[Tuple[Tuple, str]]:
    """[(path, label)] of the units of a section: the whole, then each nested
    object or list worth editing on its own."""
    data, out = parse(text), [((section,), "(whole section)")]

    def _label(v, k):
        if isinstance(k, str):
            return k
        name = (v.get("RAG_NAME") or v.get("name") or v.get("AGENT_FILE")) if isinstance(v, dict) else ""
        return f"#{k + 1} {name or ''}".strip()

    top = _find(text, (section,))
    for k, n in top.kids or []:
        v = data[section][k]
        if not isinstance(v, (dict, list)) or not v:
            continue
        out.append(((section, k), _label(v, k)))
        # ENGINE.LLM.<model> and SKILL.TOOLS.<tool> sit one level deeper.
        if isinstance(v, dict) and section in ("ENGINE", "SKILL"):
            out += [((section, k, k2), f"{k} / {k2}") for k2, _ in n.kids if isinstance(v[k2], dict)]
    return out


def get_part(text: str, p) -> str:
    n = _find(text, p)
    base = _base_indent(text, n.start)
    lines = text[n.start:n.end].replace("\r\n", "\n").split("\n")
    return "\n".join([lines[0]] + [l[len(base):] if base and l.startswith(base) else l for l in lines[1:]])


def set_part(text: str, p, new: str) -> str:
    new = new.strip()
    parse(new)
    n = _find(text, p)
    base = _base_indent(text, n.start)
    lines = new.replace("\r\n", "\n").split("\n")
    body = "\n".join([lines[0]] + [base + l if l.strip() else l for l in lines[1:]])
    return text[:n.start] + (body.replace("\n", "\r\n") if "\r\n" in text else body) + text[n.end:]


def add_section(text: str, key: str, new: str) -> str:
    parse(new.strip())
    root = _scan(text)
    if any(k == key for k, _ in root.kids):
        raise ValueError(f"{key} already exists")
    nl = "\r\n" if "\r\n" in text else "\n"
    last = root.kids[-1][1]
    base = _base_indent(text, root.kids[0][1].start)
    out = text[:last.end] + f",{nl}{base}{json.dumps(key)}: null" + text[last.end:]
    return set_part(out, (key,), new)


def delete_section(text: str, key: str) -> str:
    kids = _scan(text).kids
    i = next(i for i, (k, _) in enumerate(kids) if k == key)
    if len(kids) == 1:
        raise ValueError("the last section cannot be removed")
    if i:
        return text[:kids[i - 1][1].end] + text[kids[i][1].end:]
    nxt = text.index('"', text.index(",", kids[0][1].end))
    return text[:text.index('"')] + text[nxt:]


# ---------------------------------------------------------- validation --
def _support_files(v):
    if isinstance(v, dict) and "AGENT_FILE" not in v and ("FIXED" in v or "RANDOM" in v):
        v = _as_entry_list(v.get("FIXED")) + _as_entry_list(_rqg_random_agents(v.get("RANDOM")))
    for e in v if isinstance(v, list) else [v]:
        yield dma.support_agent_file(e) if isinstance(e, (str, dict)) else None


def _rqg_random_group(v):
    return isinstance(v, dict) and "AGENT_FILE" not in v


def _rqg_random_agents(v):
    return v.get("AGENTS") if _rqg_random_group(v) else v


def _as_entry_list(v):
    return [] if v is None else ([v] if isinstance(v, (str, dict)) else (v if isinstance(v, list) else [None]))


_RQG_SECTION_KEYS = {"MAX_CALLS", "FIXED", "RANDOM"}
_RQG_RANDOM_KEYS = {"MAX_CALLS", "AGENTS"}
_RQG_ENTRY_KEYS = {"AGENT_FILE", "INHERIT", "ACTIVE", "ADD_TO_CONTEXT", "RAG_NAME",
                   "HEADER_TEMPLATE", "CHUNK_TEMPLATE", "LOG_TEMPLATE", "TEXT_LIMITS"}
_RQG_FIELDS = {"rag_name": "", "agent_name": "", "agent_file": "", "query": "", "response": "", "response_tokens": 0}


def _check_rag_query_generator(data, errors, warns):
    raw = (data.get("SUPPORT_AGENT") or {}).get("RAG_QUERY_GENERATOR")
    if raw is None:
        return
    w = "SUPPORT_AGENT.RAG_QUERY_GENERATOR"
    if isinstance(raw, dict) and "AGENT_FILE" not in raw:
        for k in sorted(set(raw) - _RQG_SECTION_KEYS):
            warns.append(f"{w}.{k}: not a known key (FIXED / RANDOM)")
        rnd = raw.get("RANDOM")
        if _rqg_random_group(rnd):
            for k in sorted(set(rnd) - _RQG_RANDOM_KEYS):
                warns.append(f"{w}.RANDOM.{k}: not a known key (MAX_CALLS / AGENTS)")
            if "MAX_CALLS" in rnd and "MAX_CALLS" in raw:
                warns.append(f"{w}.MAX_CALLS: ignored, {w}.RANDOM.MAX_CALLS is used")
        # Where MAX_CALLS is read from: RANDOM, else the section (older layout).
        max_at, max_val = ((f"{w}.RANDOM.MAX_CALLS", rnd["MAX_CALLS"]) if _rqg_random_group(rnd) and "MAX_CALLS" in rnd
                           else (f"{w}.MAX_CALLS", raw["MAX_CALLS"]) if "MAX_CALLS" in raw else (None, None))
        if max_at and not (isinstance(max_val, int) and not isinstance(max_val, bool) and max_val >= 0):
            errors.append(f"{max_at}: must be an integer of 0 or more")
        if "RAG_QUERY_GENERATOR_MAX_CALLS" in data:
            warns.append(f"RAG_QUERY_GENERATOR_MAX_CALLS: ignored in the section form (MAX_CALLS goes under {w}.RANDOM)")
        groups = {"FIXED": _as_entry_list(raw.get("FIXED")),
                  ("RANDOM.AGENTS" if _rqg_random_group(rnd) else "RANDOM"): _as_entry_list(_rqg_random_agents(rnd))}
        if not any(groups.values()):
            warns.append(f"{w}: neither FIXED nor RANDOM lists a generator")
    else:
        groups = {"": _as_entry_list(raw)}
    seen = {}
    for g, entries in groups.items():
        for i, e in enumerate(entries):
            at = f"{w}.{g}[{i}]" if g else (f"{w}[{i}]" if isinstance(raw, list) else w)
            if not isinstance(e, dict):
                if isinstance(e, str) and e:
                    seen.setdefault(e, []).append(g)
                continue
            for k in sorted(set(e) - _RQG_ENTRY_KEYS):
                warns.append(f"{at}.{k}: not a known key")
            if e.get("AGENT_FILE"):
                seen.setdefault(e["AGENT_FILE"], []).append(g)
            for k in ("ACTIVE", "ADD_TO_CONTEXT"):
                if k in e and not isinstance(e[k], bool):
                    errors.append(f"{at}.{k}: must be true or false")
            for k in ("RAG_NAME", "HEADER_TEMPLATE", "CHUNK_TEMPLATE", "LOG_TEMPLATE"):
                if k in e and not isinstance(e[k], str):
                    errors.append(f"{at}.{k}: must be text")
            if "TEXT_LIMITS" in e and not (isinstance(e["TEXT_LIMITS"], int) and not isinstance(e["TEXT_LIMITS"], bool)
                                           and e["TEXT_LIMITS"] > 0):
                errors.append(f"{at}.TEXT_LIMITS: must be a positive integer")
            for k in ("CHUNK_TEMPLATE", "LOG_TEMPLATE"):
                if isinstance(e.get(k), str):
                    try:
                        e[k].format(**_RQG_FIELDS, similarity_prompt=0, similarity_response=0, bucket="",
                                    id="", query_seq="", query_mode="", title="")
                    except (KeyError, IndexError, ValueError) as _x:
                        errors.append(f"{at}.{k}: {_x!r} — usable fields: " + ", ".join(sorted(_RQG_FIELDS)))
            ctx_keys = [k for k in ("RAG_NAME", "HEADER_TEMPLATE", "CHUNK_TEMPLATE", "LOG_TEMPLATE", "TEXT_LIMITS") if k in e]
            if ctx_keys and not e.get("ADD_TO_CONTEXT"):
                warns.append(f"{at}: {', '.join(ctx_keys)} not used while ADD_TO_CONTEXT is not true")
    for f, where in seen.items():
        if len(where) > 1:
            warns.append(f"{w}: {f!r} is listed more than once" + (" (FIXED and RANDOM)" if "FIXED" in where and any(x.startswith("RANDOM") for x in where) else ""))


def _check_engine(data, errors, warns):
    import DigiM_FoundationModel as dmfm
    for mt, conf in data["ENGINE"].items():
        if not isinstance(conf, dict):
            errors.append(f"ENGINE.{mt}: must be an object"); continue
        models = {k: v for k, v in conf.items() if k != "DEFAULT"}
        if "FUNC_NAME" in conf:
            models = {"": conf}
        for k, m in models.items():
            w = f"ENGINE.{mt}.{k}".rstrip(".")
            if not isinstance(m, dict):
                errors.append(f"{w}: must be an object"); continue
            # A speech engine has no prompt, so no tokenizer or memory.
            need = ("FUNC_NAME", "MODEL", "PARAMETER") if mt == "TTS" else ("FUNC_NAME", "MODEL", "TOKENIZER", "MEMORY", "PARAMETER")
            miss = [x for x in need if x not in m]
            if miss:
                errors.append(f"{w}: missing {', '.join(miss)}")
            if m.get("FUNC_NAME") and not hasattr(dmfm, m["FUNC_NAME"]):
                errors.append(f"{w}.FUNC_NAME: {m['FUNC_NAME']!r} is not defined in DigiM_FoundationModel")
            elif mt == "TTS" and m.get("FUNC_NAME") and not str(m["FUNC_NAME"]).startswith("generate_speech_"):
                errors.append(f"{w}.FUNC_NAME: a TTS engine needs a generate_speech_* function")
            mem = m.get("MEMORY")
            if isinstance(mem, dict):
                miss = [x for x in ("limit", "role", "priority", "similarity_logic", "digest") if x not in mem]
                if miss:
                    errors.append(f"{w}.MEMORY: missing {', '.join(miss)}")
            elif mem is not None:
                errors.append(f"{w}.MEMORY: must be an object")
        if "FUNC_NAME" in conf:
            continue
        default = conf.get("DEFAULT")
        if default not in models:
            errors.append(f"ENGINE.{mt}.DEFAULT: {default!r} is not one of {', '.join(models) or 'its models'}")
        elif not dma.is_entry_active(models[default]):
            warns.append(f"ENGINE.{mt}.DEFAULT: {default!r} is ACTIVE: false")
    if not isinstance(data["ENGINE"].get("LLM"), dict):
        errors.append("ENGINE.LLM is required")


def _check_rag(data, errors, warns):
    rags = dmms.load("rags", {}) or {}
    for sec in ("KNOWLEDGE", "BOOK"):
        seen = set()
        for i, e in enumerate(data.get(sec) or []):
            if not isinstance(e, dict):
                errors.append(f"{sec} #{i + 1}: must be an object"); continue
            name, w = e.get("RAG_NAME"), f"{sec} #{i + 1} {e.get('RAG_NAME') or ''}".strip()
            if not name:
                errors.append(f"{w}: RAG_NAME is empty")
            elif name in seen:
                errors.append(f"{w}: RAG_NAME {name!r} is used twice in {sec}")
            seen.add(name)
            ret = e.get("RETRIEVER")
            if ret not in _RETRIEVERS:
                errors.append(f"{w}.RETRIEVER: {ret!r} is not one of {', '.join(_RETRIEVERS)}"); continue
            ds = e.get("DATA")
            if not isinstance(ds, list) or not all(isinstance(d, dict) for d in ds):
                errors.append(f"{w}.DATA: must be a list of objects"); continue
            for d in ds:
                if d.get("DATA_TYPE") != _RETRIEVERS[ret]:
                    warns.append(f"{w}.DATA: DATA_TYPE {d.get('DATA_TYPE')!r} is not read by {ret} "
                                 f"(expects {_RETRIEVERS[ret]})")
                elif ret == "Vector" and d.get("DATA_NAME") not in rags:
                    warns.append(f"{w}.DATA: {d.get('DATA_NAME')!r} is not in the rags master")
                elif ret == "AgentSearch" and not os.path.isfile(
                        os.path.join(_folder(), dma.resolve_agent_file(d.get("AGENT_FILE")) or "")):
                    warns.append(f"{w}.DATA: agent {d.get('AGENT_FILE')!r} does not exist")
                elif ret == "AgentSearch":
                    _check_agent_search_data(w, d, errors, warns)
            if ret == "Vector":
                miss = [k for k in dma._VECTOR_EXPECTED_KEYS if k not in e]
                if miss:
                    warns.append(f"{w}: missing {', '.join(miss)} (defaults are used)")


def _check_agent_search_data(w, d, errors, warns):
    try:
        target = dma._read_agent_json(dma.resolve_agent_file(d.get("AGENT_FILE")))
    except Exception:
        return
    habit = d.get("HABIT")
    if habit and habit not in (target.get("HABIT") or {}):
        errors.append(f"{w}.DATA.HABIT: {habit!r} is not a habit of {d.get('AGENT_FILE')}")
    mp = d.get("MAX_PERSONAS")
    if mp is not None and (not isinstance(mp, int) or isinstance(mp, bool) or mp < 1):
        errors.append(f"{w}.DATA.MAX_PERSONAS: must be an integer of 1 or more")
    want = d.get("PERSONAS")
    if want is not None:
        if not (isinstance(want, list) or (isinstance(want, str) and want.upper() in ("DEFAULT", "ALL"))):
            errors.append(f"{w}.DATA.PERSONAS: \"DEFAULT\", \"ALL\" or a list of persona_ids / names")
        elif not (d.get("ORG") or target.get("ORG")):
            warns.append(f"{w}.DATA.PERSONAS: {d.get('AGENT_FILE')} has no ORG, so no persona answers")
    if d.get("INSTRUCTION") is not None and not isinstance(d.get("INSTRUCTION"), str):
        errors.append(f"{w}.DATA.INSTRUCTION: must be text")


def _check_skill(data, errors, warns):
    import DigiM_Tool as dmt
    tools = data["SKILL"].get("TOOLS")
    if tools is None:
        return
    if not isinstance(tools, dict):
        errors.append("SKILL.TOOLS: must be an object"); return
    for name, c in tools.items():
        if not isinstance(c, dict):
            errors.append(f"SKILL.TOOLS.{name}: must be an object"); continue
        if name not in dma.FLAG_SKILLS and not callable(getattr(dmt, name, None)):
            warns.append(f"SKILL.TOOLS.{name}: no such tool")
        phase = str(c.get("PHASE") or "").strip().upper()
        if phase == "CONTEXT":
            warns.append(f"SKILL.TOOLS.{name}.PHASE: write BEFORE with MERGE CONTEXT")
        elif phase not in dma._VALID_SKILL_PHASES:
            errors.append(f"SKILL.TOOLS.{name}.PHASE: must be BEFORE or AFTER")
        else:
            merge, ok = str(c.get("MERGE") or "").strip().upper(), dma._SKILL_MERGE_MODES[phase]
            if merge and merge not in ok and name not in dma.FLAG_SKILLS:
                errors.append(f"SKILL.TOOLS.{name}.MERGE: {merge} is not valid in {phase} ({', '.join(ok)})")


def _check_feedback(data, errors, warns):
    import DigiM_GeneFeedback as dmgf
    fb = data["FEEDBACK"]
    unknown = [k for k in fb if k not in _FEEDBACK_KEYS]
    if unknown:
        warns.append(f"FEEDBACK: {', '.join(unknown)} is not read")
    if fb.get("ACTIVE") != "Y":
        return
    # The chat screen indexes these directly, so a missing one breaks every
    # turn this agent answered from then on.
    items = fb.get("FEEDBACK_ITEM_LIST")
    if not isinstance(items, list) or not items or not all(isinstance(x, str) and x for x in items):
        errors.append("FEEDBACK.FEEDBACK_ITEM_LIST: must be a list of item names")
    if fb.get("SAVE_MODE") not in ("CSV", "Notion"):
        errors.append("FEEDBACK.SAVE_MODE: must be CSV or Notion")
    for k in ("SAVE_DB", "DEFAULT_CATEGORY"):
        if not isinstance(fb.get(k), str) or not fb[k]:
            errors.append(f"FEEDBACK.{k}: is required")
    if fb.get("SAVE_MODE") == "Notion" and fb.get("SAVE_DB") not in (dmms.load("notion_db", {}) or {}):
        warns.append(f"FEEDBACK.SAVE_DB: {fb.get('SAVE_DB')!r} is not in the notion_db master (nothing will be saved)")
    fm = fb.get("FIELD_MAP")
    if fm is None:
        return
    if not isinstance(fm, list) or not all(isinstance(f, dict) for f in fm):
        errors.append("FEEDBACK.FIELD_MAP: must be a list of objects"); return
    known = {f["key"] for f in dmgf.DEFAULT_FIELD_MAP}
    for i, f in enumerate(fm):
        w = f"FEEDBACK.FIELD_MAP #{i + 1} {f.get('key') or ''}".strip()
        miss = [k for k in ("key", "name", "type") if not f.get(k)]
        if miss:
            errors.append(f"{w}: missing {', '.join(miss)}")
        elif f["type"] not in _FIELD_TYPES:
            errors.append(f"{w}: type must be one of {', '.join(sorted(_FIELD_TYPES))}")
        elif f["key"] not in known and "default" not in f:
            warns.append(f"{w}: nothing fills this key (add a default or use one of {', '.join(sorted(known))})")
    if sum(f.get("type") == "title" for f in fm) != 1:
        errors.append("FEEDBACK.FIELD_MAP: exactly one entry must have type title")


def validate(file: str, data) -> Tuple[List[str], List[str]]:
    errors, warns = [], []
    if not isinstance(data, dict):
        return ["the file must be a JSON object"], []
    for k, (typ, required, _) in SECTIONS.items():
        if k not in data:
            if required:
                errors.append(f"{k} is required")
        elif not isinstance(data[k], typ) or (typ is int and isinstance(data[k], bool)):
            errors.append(f"{k}: must be " + {bool: "true or false", str: "text", list: "a list", dict: "an object",
                                              int: "a number"}.get(typ, "text or a list"))
    warns += [f"{k}: not a key agents use" for k in data if k not in SECTIONS]
    if errors:
        return errors, warns

    for k in ("DISPLAY_NAME", "NAME"):
        if not data[k].strip():
            errors.append(f"{k} is empty")
    # Select Agent finds an agent by this name, so the second one with the
    # same name cannot be reached.
    if data["DISPLAY"]:
        for f in files():
            if f == file:
                continue
            try:
                d = dma._read_agent_json(f)
            except Exception:
                continue
            if d.get("DISPLAY") and d.get("DISPLAY_NAME") == data["DISPLAY_NAME"]:
                errors.append(f"DISPLAY_NAME: {data['DISPLAY_NAME']!r} is already used by {f}")

    pers = data["PERSONALITY"]
    styles = (dmms.load("prompt_templates", {}) or {}).get("SPEAKING_STYLE") or {}
    if pers.get("SPEAKING_STYLE") and pers["SPEAKING_STYLE"] not in styles:
        errors.append(f"PERSONALITY.SPEAKING_STYLE: {pers['SPEAKING_STYLE']!r} is not in the prompt_templates master")
    if pers.get("BIG5") and not (isinstance(pers["BIG5"], dict) and all(
            isinstance(pers["BIG5"].get(k), (int, float)) for k in _BIG5)):
        errors.append(f"PERSONALITY.BIG5: needs a number for each of {', '.join(_BIG5)}")
    ch = pers.get("CHARACTER")
    if isinstance(ch, str) and ch.strip().lower().endswith((".txt", ".md")):
        if not os.path.isfile(os.path.join(_setting("CHARACTER_FOLDER", "user/common/agent/character/"), ch.strip())):
            warns.append(f"PERSONALITY.CHARACTER: {ch.strip()!r} is not in the character folder")
    icon = pers.get("ICON")
    if icon and not dma._icon_source(icon):
        warns.append(f"PERSONALITY.ICON: {icon!r} is not an image under the app root or the character folder")
    voice = pers.get("VOICE")
    if voice is not None:
        tts = (data["ENGINE"].get("TTS") or {}) if isinstance(data["ENGINE"].get("TTS"), dict) else {}
        if not isinstance(voice, dict):
            errors.append("PERSONALITY.VOICE: must be an object (VOICE_NAME / STYLE / BY_ENGINE)")
        else:
            by = voice.get("BY_ENGINE") or {}
            if not isinstance(by, dict):
                errors.append("PERSONALITY.VOICE.BY_ENGINE: must be an object keyed by ENGINE.TTS names")
            else:
                for k in by:
                    if k not in tts:
                        warns.append(f"PERSONALITY.VOICE.BY_ENGINE.{k}: not an engine in ENGINE.TTS")
            if not tts:
                warns.append("PERSONALITY.VOICE: the agent has no ENGINE.TTS, so the voice is not used")

    if "DEFAULT" not in data["HABIT"]:
        errors.append("HABIT.DEFAULT is required")
    pr_dir = _setting("PRACTICE_FOLDER", "user/common/practice/")
    for k, h in data["HABIT"].items():
        if not isinstance(h, dict) or not isinstance(h.get("PRACTICE"), str):
            errors.append(f"HABIT.{k}: must be an object with a PRACTICE file name")
        elif h["PRACTICE"] and not os.path.isfile(os.path.join(pr_dir, h["PRACTICE"])):
            # Empty is normal for a support agent that is never run by a habit.
            warns.append(f"HABIT.{k}.PRACTICE: {h['PRACTICE']!r} does not exist")

    _check_engine(data, errors, warns)
    _check_rag(data, errors, warns)
    _check_skill(data, errors, warns)
    _check_feedback(data, errors, warns)

    _check_rag_query_generator(data, errors, warns)
    for k, v in data["SUPPORT_AGENT"].items():
        for f in _support_files(v):
            if f is None:
                errors.append(f"SUPPORT_AGENT.{k}: must be a file name, {{\"AGENT_FILE\", \"INHERIT\"}} or a list of them")
            elif f and not os.path.isfile(os.path.join(_folder(), dma.resolve_agent_file(f))):
                warns.append(f"SUPPORT_AGENT.{k}: {f!r} does not exist")

    ps = (data.get("EXECUTION_DEFAULTS") or {}).get("PERSONAS_SELECTED")
    if ps is not None and not (isinstance(ps, str)
                               or isinstance(ps, list) and all(isinstance(x, str) for x in ps)):
        errors.append('EXECUTION_DEFAULTS.PERSONAS_SELECTED: must be "ALL" or a list of persona ids / names')
    import DigiM_Execute as dme
    ed = data.get("EXECUTION_DEFAULTS") or {}
    if "PERSONAS_MODE" in ed and str(ed["PERSONAS_MODE"]).upper() not in dme.PERSONAS_MODES:
        errors.append(f"EXECUTION_DEFAULTS.PERSONAS_MODE: must be one of {', '.join(dme.PERSONAS_MODES)}")
    for k, lo, hi in (("DISCUSSION_MAX_ROUNDS", 1, dme.DISCUSSION_MAX_ROUNDS_LIMIT), ("DISCUSSION_MAX_TOKENS", 0, None),
                      ("DISCUSSION_MAX_REMARKS", 2, dme.FREE_TALK_MAX_REMARKS_LIMIT)):
        if k in ed and (not isinstance(ed[k], int) or isinstance(ed[k], bool) or ed[k] < lo or (hi and ed[k] > hi)):
            errors.append(f"EXECUTION_DEFAULTS.{k}: must be a whole number from {lo}" + (f" to {hi}" if hi else ""))
    b = ed.get("DISCUSSION_SPEAKER_BIAS")
    if b is not None and (not isinstance(b, (int, float)) or isinstance(b, bool) or not 0 <= b <= dme.SPEAKER_BIAS_LIMIT):
        errors.append(f"EXECUTION_DEFAULTS.DISCUSSION_SPEAKER_BIAS: must be a number from 0 to {dme.SPEAKER_BIAS_LIMIT}")
    if "DISCUSSION_RULES" in ed and not isinstance(ed["DISCUSSION_RULES"], str):
        errors.append("EXECUTION_DEFAULTS.DISCUSSION_RULES: must be text")
    if "PERSONAS_ALL" in ed and not isinstance(ed["PERSONAS_ALL"], bool):
        errors.append("EXECUTION_DEFAULTS.PERSONAS_ALL: must be true or false")
    if "WEB_SEARCH_MAX_QUERIES" in ed:
        import DigiM_Tool as dmt
        _wl = getattr(dmt, "WEB_SEARCH_MAX_QUERIES_LIMIT", 6)
        _wv = ed["WEB_SEARCH_MAX_QUERIES"]
        if not isinstance(_wv, int) or isinstance(_wv, bool) or not 1 <= _wv <= _wl:
            errors.append(f"EXECUTION_DEFAULTS.WEB_SEARCH_MAX_QUERIES: must be a whole number from 1 to {_wl}")
    if data.get("PERSONA_SOURCE"):
        import DigiM_AgentPersona as dap
        for s in dap._source_list(data["PERSONA_SOURCE"]):
            if s not in ("EXCEL", "RDB", "NOTION"):
                errors.append(f"PERSONA_SOURCE: {s!r} is not EXCEL / RDB / NOTION / BOTH")
    for f in data.get("PERSONA_FILES") or []:
        if not os.path.isfile(os.path.join(_folder(), "persona_data", str(f))):
            warns.append(f"PERSONA_FILES: {f!r} is not in persona_data/")
    for n in data.get("PERSONA_NOTION_DBS") or []:
        if n not in (dmms.load("notion_db", {}) or {}):
            warns.append(f"PERSONA_NOTION_DBS: {n!r} is not in the notion_db master")
    return errors, warns


# ---------------------------------------------------------------- save --
def _backup_dir(file: str) -> str:
    path(file)
    return os.path.join(_folder(), "_backup", file[:-len(".json")])


def backups(file: str) -> List[str]:
    d = _backup_dir(file)
    if not os.path.isdir(d):
        return []
    return sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json")), reverse=True)


def read_backup(file: str, name: str) -> str:
    p = next((b for b in backups(file) if os.path.basename(b) == name), None)
    if not p:
        raise ValueError(f"no such backup: {name!r}")
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def _write_backup(file: str, text: str, actor: str) -> str:
    d = _backup_dir(file)
    os.makedirs(d, exist_ok=True)
    who = re.sub(r"[^\w.-]", "_", actor or "unknown")
    p = os.path.join(d, f"{datetime.now():%Y%m%d_%H%M%S_%f}_{who}.json")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    for old in backups(file)[BACKUP_KEEP:]:
        try:
            os.remove(old)
        except OSError:
            pass
    return p


def _write(file: str, text: str):
    # Replaced in one step: a turn starting in another process must never read
    # half a file.
    dst = path(file)
    tmp = f"{dst}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    if os.path.exists(dst):
        shutil.copymode(dst, tmp)
    os.replace(tmp, dst)


def _checked(file: str, text: str) -> Tuple[str, List[str]]:
    text = text.rstrip() + ("\r\n" if "\r\n" in text else "\n")
    try:
        data = parse(text)
    except ValueError as e:
        raise ValueError(f"Invalid JSON: {e}")
    errors, warns = validate(file, data)
    if errors:
        raise ValueError("; ".join(errors))
    return text, warns


def save(file: str, new_text: str, base_digest: str, actor: str = "") -> Dict[str, Any]:
    """Validate, check nobody changed the file since `base_digest`, back up the
    current text, then write. Raises Conflict / ValueError."""
    current = read_text(file)
    if base_digest and digest(current) != base_digest:
        raise Conflict(f"{file} was changed after you opened it. Reload and apply your edit again.")
    new_text, warns = _checked(file, new_text)
    if new_text == current:
        return {"backup": "", "warnings": warns, "digest": digest(current), "changed": False}
    backup = _write_backup(file, current, actor)
    _write(file, new_text)
    return {"backup": backup, "warnings": warns, "digest": digest(new_text), "changed": True}


def is_distributed(file: str) -> bool:
    """Bands tracked by git (1X / 2X / 5X / 6X); the others are private."""
    return file[len("agent_"):][:1] in "1256"


def check_new_name(file: str) -> str:
    """Why `file` cannot be created ("" when it can)."""
    if not FILE_RE.fullmatch(file or ""):
        return "The name must be agent_<2 characters 0-9 A-Z><Name>.json (letters, digits, _)."
    if os.path.exists(path(file)):
        return f"{file} already exists."
    # A new file under an old name would be picked up by every session and
    # agent that still refers to that name.
    if file in dma.AGENT_FILE_ALIASES:
        return f"{file} is the old name of {dma.AGENT_FILE_ALIASES[file]} and cannot be reused."
    return ""


def create(file: str, source: str, display_name: str, actor: str = "") -> List[str]:
    """Copy `source` to a new agent file. Returns the warnings."""
    why = check_new_name(file)
    if why:
        raise ValueError(why)
    text = set_part(read_text(source), ("DISPLAY_NAME",), json.dumps(display_name.strip(), ensure_ascii=False))
    text, warns = _checked(file, text)
    _write(file, text)
    return warns
