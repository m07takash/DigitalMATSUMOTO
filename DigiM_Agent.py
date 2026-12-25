import os
import copy
from pathlib import Path
from dotenv import load_dotenv
import DigiM_Util as dmu
import DigiM_MstStore as dmms
import DigiM_FoundationModel as dmfm
import DigiM_Context as dmc

# Load folder paths and other settings from setting.yaml
system_setting_dict = dmu.read_yaml_file("setting.yaml")
character_folder_path = system_setting_dict["CHARACTER_FOLDER"]
mst_folder_path = system_setting_dict["MST_FOLDER"]
agent_folder_path = system_setting_dict["AGENT_FOLDER"]

# Load system.env and set environment variables
if os.path.exists("system.env"):
    load_dotenv("system.env")
prompt_template_mst_file = os.getenv("PROMPT_TEMPLATE_MST_FILE")
prompt_temp_mst_path = str(Path(mst_folder_path) / prompt_template_mst_file)

# Agent JSON cache (file path -> data)
_agent_cache = {}

# Support-agent renumbering compatibility (2026-08 reorg).
# The bands were reorganised so that a derivative's number is always
# `generic + 20` (2X→4X user-facing, 5X→7X knowledge/RAG, 6X→8X
# dialogue/persona). Saved sessions, other users' private agent JSONs
# (0X/3X/7X/8X/9X/AX/RX are gitignored, so they are invisible to this
# repo) and personal practice files still reference the old filenames —
# resolve those transparently instead of breaking them. Safe to drop
# once the deprecation window closes.
AGENT_FILE_ALIASES = {
    # 2X — user-facing generic agents
    "agent_52ArtCritic.json":                   "agent_24ArtCritic.json",
    "agent_53CompareTexts.json":                "agent_25CompareTexts.json",
    # 4X — derivatives of 2X
    "agent_71DigiMEthicalCheck.json":           "agent_41DigiMEthicalCheck.json",
    # 5X — knowledge retrieval & interpretation
    "agent_58Thinking.json":                    "agent_50Thinking.json",
    "agent_56RAGQueryGenerator.json":           "agent_5AQGenUserIntent.json",
    "agent_51RAGQueryGenerator.json":           "agent_5AQGenUserIntent.json",
    "agent_5ARAGQueryGenerator.json":           "agent_5AQGenUserIntent.json",
    "agent_5AFactQueryGenerator.json":          "agent_5BQGenGeneralKeywords.json",
    "agent_52FactQueryGenerator.json":          "agent_5BQGenGeneralKeywords.json",
    "agent_5BFactQueryGenerator.json":          "agent_5BQGenGeneralKeywords.json",
    "agent_55MetaExtract.json":                 "agent_53MetaExtract.json",
    "agent_55ExtractDate.json":                 "agent_54ExtractDate.json",
    "agent_59PageIndexSearch.json":             "agent_55PageIndexSearch.json",
    "agent_67GraphExtract.json":                "agent_56GraphExtract.json",
    "agent_63KnowledgeInterpret.json":          "agent_57KnowledgeInterpret.json",
    # 6X — dialogue / session / persona
    "agent_51DialogDigest.json":                "agent_60DialogDigest.json",
    "agent_57SessionName.json":                 "agent_61SessionName.json",
    "agent_65SessionSummary.json":              "agent_62SessionSummary.json",
    "agent_50PersonaMerge.json":                "agent_64PersonaMerge.json",
    "agent_54PersonaSelector.json":             "agent_65PersonaSelector.json",
    "agent_60UserMemoryPersona.json":           "agent_66UserMemoryPersona.json",
    "agent_61UserMemoryNowaday.json":           "agent_67UserMemoryNowaday.json",
    "agent_62UserMemoryHistory.json":           "agent_68UserMemoryHistory.json",
    "agent_66Evaluation.json":                  "agent_69Evaluation.json",
    # 7X — derivatives of 5X (70DigiMThinking already matches 50+20)
    "agent_76DigiMRAGQueryGenerator.json":      "agent_7ADigiMQGenUserIntent.json",
    "agent_71DigiMRAGQueryGenerator.json":      "agent_7ADigiMQGenUserIntent.json",
    "agent_7ADigiMRAGQueryGenerator.json":      "agent_7ADigiMQGenUserIntent.json",
    "agent_75DigiMExtractDate.json":            "agent_74DigiMExtractDate.json",
    "agent_78DigiMKnowledgeInterpret.json":     "agent_77DigiMKnowledgeInterpret.json",
    "agent_80DigiMKnowledgeUsageSelector.json": "agent_78DigiMKnowledgeUsageSelector.json",
    # 8X — derivatives of 6X
    "agent_79DigiMCitationInject.json":         "agent_83DigiMCitationInject.json",
    # RX — series
    "agent_R3TheRound.json":                    "agent_R0TheRound.json",
}


def resolve_agent_file(agent_file):
    """Map a legacy agent filename onto its current name. The alias only
    applies when the requested file is genuinely absent, so a user who
    keeps their own file under an old number still wins."""
    if not agent_file:
        return agent_file
    if os.path.exists(str(Path(agent_folder_path) / agent_file)):
        return agent_file
    return AGENT_FILE_ALIASES.get(agent_file, agent_file)


ICON_PX = 128
_ICON_SRC_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def _icon_source(icon):
    """`PERSONALITY.ICON` is a path from the app root or from the character
    folder (the same base CHARACTER files use)."""
    if not isinstance(icon, str) or not icon.strip().lower().endswith(_ICON_SRC_EXT):
        return ""
    icon = icon.strip()
    for cand in (icon, str(Path(character_folder_path) / icon)):
        if os.path.isfile(cand):
            return cand
    return ""


def _icon_fetch(ref, force=False):
    """Local file for an icon reference: a path (see _icon_source) or an
    http(s) URL such as a Notion file column. A URL is downloaded once and kept
    under TEMP_FOLDER/icons/src, keyed by the URL without its query: Notion
    signs a new query on every read, while the path stays the same file.
    `force` downloads it again."""
    if not isinstance(ref, str) or not ref.strip():
        return ""
    ref = ref.strip()
    if not ref.lower().startswith(("http://", "https://")):
        return _icon_source(ref)
    import hashlib
    from urllib.parse import urlsplit
    parts = urlsplit(ref)
    stable = parts._replace(query="", fragment="").geturl()
    ext = os.path.splitext(parts.path)[1].lower()
    if ext not in _ICON_SRC_EXT:
        ext = ".img"
    out_dir = Path(system_setting_dict.get("TEMP_FOLDER", "user/common/temp/")) / "icons" / "src"
    out = out_dir / f"{hashlib.md5(stable.encode()).hexdigest()[:16]}{ext}"
    if force or not out.is_file():
        import requests
        r = requests.get(ref, timeout=20)
        r.raise_for_status()
        if len(r.content) > 30 * 1024 * 1024:
            raise ValueError(f"icon source too large: {len(r.content)} bytes")
        out_dir.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_bytes(r.content)
        os.replace(tmp, out)
    return str(out)


def icon_thumbnail(src):
    """A square ICON_PX PNG of `src` under TEMP_FOLDER/icons, made once per
    source version. Avatars are drawn at about 32px, and the source images are
    often multi-megabyte portraits that Streamlit would re-send every rerun."""
    import hashlib
    from PIL import Image
    st_ = os.stat(src)
    key = hashlib.md5(f"{os.path.abspath(src)}|{st_.st_mtime_ns}|{st_.st_size}|{ICON_PX}".encode()).hexdigest()[:16]
    out_dir = Path(system_setting_dict.get("TEMP_FOLDER", "user/common/temp/")) / "icons"
    out = out_dir / f"{key}.png"
    if not out.is_file():
        out_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("RGB")
            w, h = im.size
            side = min(w, h)
            # Portraits keep the face near the top, so a non-square source is
            # cropped from the top rather than the middle.
            box = ((w - side) // 2, 0 if h > w else (h - side) // 2)
            im = im.crop((box[0], box[1], box[0] + side, box[1] + side))
            im = im.resize((ICON_PX, ICON_PX), Image.LANCZOS)
            tmp = out.with_suffix(".tmp")
            im.save(tmp, format="PNG", optimize=True)
            os.replace(tmp, out)
    return str(out)


def icon_lookup(agent_file, persona_id="", force=False):
    """(thumbnail path or "", where it came from, problems) for the WebUI
    avatar of an answer. Looked up in order: the persona's character_icon, its
    character_image, then PERSONALITY.ICON (a persona's personality replaces
    the agent's, as in _apply_persona). `force` downloads URLs again."""
    agent_file = resolve_agent_file(agent_file)
    if not agent_file:
        return "", "", []
    refs, personality = [], None
    if persona_id:
        import DigiM_AgentPersona as dap
        for p in dap.load_personas(template_agent=agent_file):
            if p.get("persona_id") == persona_id:
                refs += [("character_icon", p.get("character_icon")),
                         ("character_image", p.get("character_image"))]
                personality = p.get("personality") or None
                break
    if personality is None:
        data = dmu.read_json_file(agent_file, agent_folder_path) or {}
        personality = data.get("PERSONALITY") or {}
    refs.append(("PERSONALITY.ICON", (personality or {}).get("ICON")))
    problems = []
    for where, ref in refs:
        if not ref:
            continue
        try:
            src = _icon_fetch(ref, force=force)
        except Exception as e:
            import logging
            # Without this an unreachable file would look like "no icon set".
            logging.getLogger(__name__).warning(f"icon {str(ref)[:80]!r} for {agent_file}/{persona_id}: {e}")
            problems.append(f"{where}: {e}")
            continue
        if src:
            return icon_thumbnail(src), where, problems
        problems.append(f"{where}: {str(ref)[:80]!r} is not an image file that exists")
    return "", "", problems


def agent_icon(agent_file, persona_id=""):
    """Thumbnail path for the WebUI avatar of an answer, or "" when nothing is set."""
    return icon_lookup(agent_file, persona_id)[0]


def _icon_stamp_path():
    return Path(system_setting_dict.get("TEMP_FOLDER", "user/common/temp/")) / "icons" / "refresh.stamp"


def icon_stamp():
    """Changes when someone presses Update icons. Every WebUI session keys its
    avatar cache on it, so the new icons show without a browser reload."""
    try:
        return os.stat(_icon_stamp_path()).st_mtime_ns
    except OSError:
        return 0


def refresh_icons(agent_file):
    """Read the icons of an agent and of its personas again: the Notion persona
    lists are re-queried and URLs downloaded again. Returns one row per icon,
    {"label", "persona_id", "icon", "source", "problems"}, for the screen."""
    import DigiM_AgentPersona as dap
    dap.clear_notion_cache()
    agent_file = resolve_agent_file(agent_file)
    data = dmu.read_json_file(agent_file, agent_folder_path) or {}
    rows = [("", f"{data.get('NAME') or agent_file} (agent)")]
    # Personas only answer for agents with an ORG; listing them for any other
    # agent would show unrelated personas without a template_agent.
    if data.get("ORG"):
        for p in dap.load_personas(template_agent=agent_file):
            rows.append((p.get("persona_id", ""), f"{p.get('persona_id', '')}: {p.get('name', '')}"))
    out = []
    for persona_id, label in rows:
        icon, source, problems = icon_lookup(agent_file, persona_id, force=True)
        out.append({"label": label, "persona_id": persona_id, "icon": icon,
                    "source": source, "problems": problems})
    stamp = _icon_stamp_path()
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.touch()
    return out


class SupportAgentRef(str):
    """A support-agent filename that also carries an inheritance overlay
    taken from the parent (main) agent.

    Subclasses `str` on purpose: every existing consumer — `if not
    agent_file`, log dicts, `json.dumps`, `os.path.exists`, dict keys —
    keeps treating it as the plain filename, so the overlay rides along
    without touching the ~10 tool entry points that pass it through."""
    def __new__(cls, agent_file, overlay=None):
        obj = super().__new__(cls, str(agent_file))
        obj.overlay = overlay or {}
        return obj


def support_agent_file(entry):
    """Plain filename for a SUPPORT_AGENT entry (str or dict form)."""
    if isinstance(entry, dict):
        return entry.get("AGENT_FILE") or ""
    return entry or ""


def resolve_support_agent(entry, parent_agent_data=None):
    """Turn a SUPPORT_AGENT entry into something `DigiM_Agent(...)` accepts.

    Entry forms:
        "agent_50Thinking.json"                       # as before, no inheritance
        {"AGENT_FILE": "agent_50Thinking.json",
         "INHERIT": {"PERSONALITY": ["CHARACTER"],     # true = every field
                     "KNOWLEDGE":  ["Identity"],       # RAG_NAMEs to ADD
                     "BOOK":       ["History"]}}

    PERSONALITY fields are copied over the support agent's own values;
    KNOWLEDGE / BOOK entries are **appended** (never replacing what the
    support agent already declares) and de-duplicated by RAG_NAME. This
    lets a generic support agent borrow the main agent's character and
    knowledge instead of maintaining a hand-copied derivative."""
    name = support_agent_file(entry)
    inherit = entry.get("INHERIT") if isinstance(entry, dict) else None
    if not name or not inherit or not isinstance(parent_agent_data, dict):
        return name

    overlay = {}
    _p_pers = parent_agent_data.get("PERSONALITY") or {}
    _fields = inherit.get("PERSONALITY")
    if _fields and _p_pers:
        if _fields is True:
            overlay["PERSONALITY"] = dict(_p_pers)
        elif isinstance(_fields, (list, tuple)):
            _sel = {k: _p_pers[k] for k in _fields if k in _p_pers}
            if _sel:
                overlay["PERSONALITY"] = _sel

    for _sec in ("KNOWLEDGE", "BOOK"):
        _want = inherit.get(_sec)
        if not _want:
            continue
        _src = parent_agent_data.get(_sec) or []
        if _want is True:
            _add = list(_src)
        else:
            _names = set(_want)
            _add = [e for e in _src
                    if isinstance(e, dict) and e.get("RAG_NAME") in _names]
        if _add:
            overlay[_sec] = _add

    # Inherited entries filter by DEFINE_CODE (FILTER, SELF_FROM_DEFINE_CODE),
    # and the support agent's own codes name nobody: without the parent's, a
    # persona's knowledge searches every persona's rows, or none.
    if (overlay.get("KNOWLEDGE") or overlay.get("BOOK")) and isinstance(parent_agent_data.get("DEFINE_CODE"), dict):
        overlay["DEFINE_CODE"] = dict(parent_agent_data["DEFINE_CODE"])

    return SupportAgentRef(name, overlay) if overlay else name


def _apply_support_overlay(agent_data, overlay):
    """Merge a `SupportAgentRef.overlay` onto freshly-loaded agent data."""
    if not overlay:
        return agent_data
    _pers = overlay.get("PERSONALITY")
    if _pers:
        merged = dict(agent_data.get("PERSONALITY") or {})
        merged.update(_pers)
        agent_data["PERSONALITY"] = merged
    if overlay.get("DEFINE_CODE"):
        merged = dict(agent_data.get("DEFINE_CODE") or {})
        merged.update(overlay["DEFINE_CODE"])
        agent_data["DEFINE_CODE"] = merged
    for _sec in ("KNOWLEDGE", "BOOK"):
        _add = overlay.get(_sec)
        if not _add:
            continue
        existing = list(agent_data.get(_sec) or [])
        seen = {e.get("RAG_NAME") for e in existing if isinstance(e, dict)}
        for e in _add:
            if isinstance(e, dict) and e.get("RAG_NAME") in seen:
                continue
            existing.append(e)
            if isinstance(e, dict):
                seen.add(e.get("RAG_NAME"))
        agent_data[_sec] = existing
    return agent_data


def _read_agent_json(agent_file):
    """Load the agent JSON with caching (return a deep copy so caller mutations do not pollute the cache)."""
    # Guard against empty / whitespace-only agent_file: `Path(folder) / ""`
    # yields the folder path itself, which passes `os.path.exists` (it's a
    # real directory) — but subsequent open() would raise IsADirectoryError.
    # Convert that to a clean FileNotFoundError so callers can handle it
    # uniformly.
    if not agent_file or not str(agent_file).strip():
        raise FileNotFoundError("Agent file name is empty")
    agent_file = resolve_agent_file(agent_file)
    path = str(Path(agent_folder_path) / agent_file)
    if not os.path.exists(path) or os.path.isdir(path):
        raise FileNotFoundError(f"Agent file not found: {path}")
    mtime = os.path.getmtime(path)
    cached = _agent_cache.get(agent_file)
    if cached and cached[0] == mtime:
        return copy.deepcopy(cached[1])
    data = dmu.read_json_file(agent_file, agent_folder_path)
    _agent_cache[agent_file] = (mtime, data)
    return copy.deepcopy(data)

# Get the list of all agents
def get_all_agents():
    agent_files = dmu.get_files(agent_folder_path, ".json")
    agents = []
    for agent_file in agent_files:
        agent_data = _read_agent_json(agent_file)
        agents.append({"AGENT": agent_data["NAME"], "FILE": agent_file})
    return agents

# Get the list of agents the user can select.
# group_cd is one string or a list of strings; when a list, agents are matched by OR.
def get_display_agents(group_cd="All"):
    if isinstance(group_cd, str):
        user_groups = [group_cd] if group_cd else []
    else:
        user_groups = [g for g in (group_cd or []) if g]
    has_all_or_admin = any(g in ("All", "Admin") for g in user_groups)

    agent_files = dmu.get_files(agent_folder_path, ".json")
    agents = []
    for agent_file in agent_files:
        agent_data = _read_agent_json(agent_file)
        if not agent_data.get("DISPLAY"):
            continue
        if "GROUP" not in agent_data:
            agents.append({"AGENT": agent_data["DISPLAY_NAME"], "FILE": agent_file})
            continue
        if has_all_or_admin:
            agents.append({"AGENT": agent_data["DISPLAY_NAME"], "FILE": agent_file})
            continue
        # OR match: any of the user's groups being in the agent's GROUP makes it selectable
        if any(g in agent_data["GROUP"] for g in user_groups):
            agents.append({"AGENT": agent_data["DISPLAY_NAME"], "FILE": agent_file})
    return agents

# Get the list of engines an agent has (model names under LLM; takes raw JSON data)
def get_engine_list(agent_data, model_type="LLM"):
    engine_config = agent_data.get("ENGINE", {}).get(model_type, {})
    return [k for k, v in engine_config.items()
            if k != "DEFAULT" and isinstance(v, dict) and is_entry_active(v)]


# ACTIVE flag helpers.
# JSON convention: any dict entry inside HABIT / KNOWLEDGE / BOOK / ENGINE.*
# may carry an optional "ACTIVE": true/false (default true when absent). An
# inactive entry is invisible to runtime — habit matching skips it, RAG loops
# skip it, engine dropdowns hide it. SKILL uses a separate "INACTIVE_TOOLS"
# blocklist on SKILL because TOOL_LIST is a list of bare strings.
def is_entry_active(entry, default=True):
    if not isinstance(entry, dict):
        return default
    v = entry.get("ACTIVE", default)
    if isinstance(v, str):
        return v.strip().lower() not in ("false", "no", "n", "0", "")
    return bool(v)


# Keys select_rag_vector reads off a Vector entry. A missing one used to
# surface as a bare KeyError from deep inside retrieval, naming neither the
# agent nor the RAG entry — warn at load time instead, where RAG_NAME is known.
_VECTOR_EXPECTED_KEYS = ("TIMESTAMP", "TIMESTAMP_STYLE", "CHUNK_TEMPLATE",
                          "LOG_TEMPLATE", "HEADER_TEMPLATE", "TEXT_LIMITS")


def _warn_incomplete_vector_entries(agent_file, entries, section):
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("RETRIEVER") != "Vector":
            continue
        missing = [k for k in _VECTOR_EXPECTED_KEYS if k not in entry]
        if missing:
            import logging as _lg_v
            _lg_v.getLogger(__name__).warning(
                "[%s] %s.%s is RETRIEVER=Vector but missing %s; defaults will be used",
                agent_file, section, entry.get("RAG_NAME", "(unnamed)"), ", ".join(missing))


def _filter_active_habit(habit_dict):
    if not isinstance(habit_dict, dict):
        return habit_dict
    return {k: v for k, v in habit_dict.items() if k == "DEFAULT" or is_entry_active(v)}


def _filter_active_list(items):
    if not isinstance(items, list):
        return items
    return [x for x in items if is_entry_active(x)]


def _filter_active_skill(skill):
    if not isinstance(skill, dict):
        return skill
    tool_list = skill.get("TOOL_LIST") or []
    inactive = set(skill.get("INACTIVE_TOOLS") or [])
    if not inactive:
        return skill
    out = dict(skill)
    out["TOOL_LIST"] = [t for t in tool_list if t not in inactive]
    return out


# A SKILL runs inside one generation, so there are only two places it can go:
# before the answer is produced or after. The old third phase said *how* a
# BEFORE result was merged (wrapped as reference material), which is now MERGE.
_VALID_SKILL_PHASES = ("BEFORE", "AFTER")
_SKILL_PHASE_ALIASES = {"CONTEXT": "BEFORE"}

# What happens to the tool's output.
#   BEFORE  CONTEXT  wrap as reference material and append to the prompt
#           PROMPT   append to the prompt as-is (an instruction, not material)
#           RECORD   inject nothing; the call ran for its side effect
#   AFTER   REPLACE  the result becomes the answer (proofreading, citations)
#           APPEND   shown after the answer under HEADER, kept out of
#                    `response.text` so memory and digests stay clean
#           RECORD   recorded only; the answer is untouched
_SKILL_MERGE_MODES = {
    "BEFORE": ("CONTEXT", "PROMPT", "RECORD"),
    "AFTER": ("REPLACE", "APPEND", "RECORD"),
}
_SKILL_MERGE_DEFAULT = {"BEFORE": "CONTEXT", "AFTER": "APPEND"}
# Skills with no ORDER land here, so an explicitly ordered one can be placed
# either side of the unordered ones.
_SKILL_ORDER_DEFAULT = 100


def normalize_skill_phase(phase, default="BEFORE"):
    """Fold a stored or authored PHASE onto the two-phase model."""
    _p = str(phase or "").strip().upper()
    _p = _SKILL_PHASE_ALIASES.get(_p, _p)
    return _p if _p in _VALID_SKILL_PHASES else default

# Conversation-Setting toggles surfaced as SKILL.TOOLS entries, so one picker
# covers every capability an agent has instead of a row of loose checkboxes.
# They are NOT registry tools: nothing is invoked and no SKILL turn is written
# — selecting one just turns its execution flag on. PHASE places them in the
# picker by what they act on; BEFORE shapes the request, AFTER edits the
# finished answer.
FLAG_SKILLS = {
    "diagram_mode": {
        "PHASE": "BEFORE",
        "EXEC_KEY": "DIAGRAM_MODE",
        "LABEL": "Diagrams",
        "DESCRIPTION": ("Ask for Markdown tables and Mermaid diagrams where they "
                        "clarify the explanation."),
    },
    "emphasis_mode": {
        "PHASE": "BEFORE",
        "EXEC_KEY": "EMPHASIS_MODE",
        "LABEL": "Emphasis",
        "DESCRIPTION": ("Ask for the points that carry the answer in bold, with "
                        "headings and bullets once the reply gets long."),
    },
    "match_input_language": {
        "PHASE": "BEFORE",
        "EXEC_KEY": "MATCH_INPUT_LANGUAGE",
        "LABEL": "Match input language",
        "DESCRIPTION": ("Reply in the language the user wrote in, overriding "
                        "PERSONALITY.LANGUAGE. An explicit in-prompt request for "
                        "another language still wins."),
    },
    "cite_knowledge": {
        "PHASE": "AFTER",
        "EXEC_KEY": "CITE_KNOWLEDGE",
        "LABEL": "Reference Knowledge",
        "DESCRIPTION": ("Append a '## Reference Knowledge' section listing the "
                        "KNOWLEDGE chunks the turn actually used."),
    },
}


def normalize_skill_tools(skill_raw):
    """Return {name: {PHASE, ACTIVE, DEFAULT, FLAG, MERGE, HEADER, ORDER,
    AS_REFERENCE, ARGS_HINT, MAGIC_WORDS}}.

    Accepts both the new `SKILL.TOOLS` (dict of dicts) and the legacy
    `SKILL.TOOL_LIST` (list of str) + `INACTIVE_TOOLS` shape. Legacy entries
    land on BEFORE/CONTEXT, mirroring the historical Web Search prepend.
    `PHASE: "CONTEXT"` and `REWRITE: true` are read as `BEFORE` + `MERGE`, so
    agent files and saved sessions written against the three-phase model keep
    working. Inactive entries are dropped."""
    if not isinstance(skill_raw, dict):
        return {}
    out = {}
    tools_dict = skill_raw.get("TOOLS")
    if isinstance(tools_dict, dict):
        for name, cfg in tools_dict.items():
            if not isinstance(name, str) or not name:
                continue
            cfg = cfg if isinstance(cfg, dict) else {}
            _declared = str(cfg.get("PHASE") or "").strip().upper()
            phase = normalize_skill_phase(_declared)
            active = cfg.get("ACTIVE", True)
            if isinstance(active, str):
                active = active.strip().lower() not in ("false", "no", "n", "0", "")
            if not bool(active):
                continue
            # A flag skill's phase comes from FLAG_SKILLS, not the agent JSON:
            # it decides which picker column the toggle belongs in, and a typo
            # in one agent file should not be able to move it.
            if name in FLAG_SKILLS:
                phase = FLAG_SKILLS[name]["PHASE"]
            out[name] = {
                "PHASE": phase,
                "ACTIVE": True,
                # ACTIVE says the skill is available on this agent; DEFAULT says
                # it starts out selected in the Skills picker. Kept apart so
                # "available but off by default" is expressible and so the
                # per-session Temporary Override keeps owning ACTIVE. None means
                # the agent did not declare one, which leaves the user's own
                # default (users.json) in charge.
                "DEFAULT": (bool(cfg["DEFAULT"]) if "DEFAULT" in cfg else None),
                "FLAG": name in FLAG_SKILLS,
                "MERGE": _normalize_skill_merge(
                    {**cfg, "_FLAG": name in FLAG_SKILLS}, phase, _declared),
                "HEADER": str(cfg.get("HEADER") or ""),
                "ORDER": _normalize_skill_order(cfg.get("ORDER")),
                "AS_REFERENCE": bool(cfg.get("AS_REFERENCE", True)),
                "ARGS_HINT": cfg.get("ARGS_HINT") or {},
                "MAGIC_WORDS": list(cfg.get("MAGIC_WORDS") or []),
            }
    else:
        tool_list = skill_raw.get("TOOL_LIST") or []
        inactive = set(skill_raw.get("INACTIVE_TOOLS") or [])
        for name in tool_list:
            if not isinstance(name, str) or not name or name in inactive:
                continue
            _phase = FLAG_SKILLS[name]["PHASE"] if name in FLAG_SKILLS else "BEFORE"
            out[name] = {
                "PHASE": _phase,
                "ACTIVE": True,
                "DEFAULT": False,
                "FLAG": name in FLAG_SKILLS,
                "MERGE": ("RECORD" if name in FLAG_SKILLS
                          else _SKILL_MERGE_DEFAULT[_phase]),
                "HEADER": "",
                "ORDER": _SKILL_ORDER_DEFAULT,
                "AS_REFERENCE": True,
                "ARGS_HINT": {},
                "MAGIC_WORDS": [],
            }
    return out


def _normalize_skill_merge(cfg, phase, declared_phase=""):
    """MERGE for this entry, honouring the shapes that came before it.

    `REWRITE: true` predates MERGE and meant exactly REPLACE. A BEFORE skill
    authored as `PHASE: "CONTEXT"` wanted its result wrapped as reference
    material, which is MERGE=CONTEXT — the same default, stated explicitly so
    the intent survives even if the default ever changes.
    """
    _valid = _SKILL_MERGE_MODES[phase]
    _merge = str(cfg.get("MERGE") or "").strip().upper()
    if _merge in _valid:
        return _merge
    if cfg.get("_FLAG"):
        # A flag skill produces no text, so there is nothing to merge; its
        # effect is the execution key it sets.
        return "RECORD"
    if phase == "AFTER" and bool(cfg.get("REWRITE", False)):
        return "REPLACE"
    if phase == "BEFORE" and declared_phase == "CONTEXT":
        return "CONTEXT"
    return _SKILL_MERGE_DEFAULT[phase]


def _normalize_skill_order(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return _SKILL_ORDER_DEFAULT


def sort_skill_names(names, skill_tools):
    """ORDER ascending, declaration order breaking ties."""
    _idx = {n: i for i, n in enumerate(skill_tools or {})}
    return sorted(names, key=lambda n: (
        _normalize_skill_order((skill_tools.get(n) or {}).get("ORDER")),
        _idx.get(n, 1 << 30)))


def thinking_targets_to_flags(labels):
    """`THINKING.TARGETS` labels -> the `THINKING_TARGETS` flag dict the
    executor reads. Kept here because the labels come from the agent JSON and
    the WebUI multiselect alike, and both have to map them the same way."""
    _l = set(labels or [])
    return {
        "habit":          "Habit" in _l,
        "web_search":     "Web Search" in _l,
        "rag_query_gene": "RAG Query" in _l,
        "books":          "Books" in _l,
        # UI label is "Skills"; "Tools" is accepted for agent JSONs / saved
        # sessions written before the rename. The execution key and the
        # Thinking JSON field both stay `tools`.
        "tools":          ("Skills" in _l) or ("Tools" in _l),
        "personas":       "Personas" in _l,
    }


def default_skill_names(skill_tools):
    """Names a turn starts with: the SKILL.TOOLS entries declaring DEFAULT.

    An omitted DEFAULT counts as off here. The WebUI falls back to the user's
    `Defaults` for a flag skill, which only exists as Streamlit session state,
    so a caller without one (the API) has nothing to inherit.
    """
    return [n for n, c in (skill_tools or {}).items()
            if isinstance(c, dict) and c.get("DEFAULT")]


def skill_tool_list_from_normalized(skill_tools):
    """Flat list of active tool names for callers that still expect
    `SKILL.TOOL_LIST` (Thinking prompt renderer, slash-command validator,
    TOOL_PICK chain fallback). Flag skills are left out: they have no registry
    entry, so anything that dispatches by name would only fail on them."""
    return [n for n in (skill_tools or {}).keys() if n not in FLAG_SKILLS]

# Set the properties of the LLM agent
def get_agent_item(agent_file, item):
    agent_data = _read_agent_json(agent_file)
    return agent_data[item]

def apply_overwrite(agent, overwrite_items):
    """Apply overwrite_items to a built agent. An ENGINE.<type> that is a whole
    engine config (it has FUNC_NAME, as the WebUI's engine pick does) replaces
    the engine the agent was flattened to. Merged into it instead, the default
    engine's PARAMETER (quality, max_tokens, ...) leaked into the picked engine,
    and a provider that does not take that parameter refused the call."""
    if not overwrite_items:
        return
    import copy
    items = dict(overwrite_items)
    engines = items.pop("ENGINE", None)
    dmu.update_dict(agent.agent, items)
    if isinstance(engines, dict):
        target = agent.agent.setdefault("ENGINE", {})
        for model_type, conf in engines.items():
            if isinstance(conf, dict) and "FUNC_NAME" in conf:
                target[model_type] = copy.deepcopy(conf)
            else:
                dmu.update_dict(target, {model_type: conf})
    agent.set_property(agent.agent)


# Set the properties of the LLM agent
def set_normal_agent(agent):
    overwrite_items = {}
    overwrite_items["NAME"] = "AI"
    overwrite_items["ACT"] = "Chat with User"
    overwrite_items["PERSONALITY"] = ""
    overwrite_items["HABIT"] = ""
    overwrite_items["KNOWLEDGE"] = []
    overwrite_items["SKILL"] = {
        "TOOL_LIST": [
            {"type": "function", "function": {"name": "default_tool"}}
        ],
        "CHOICE": "none"
    }
    dmu.update_dict(agent.agent, overwrite_items)
    agent.set_property(agent.agent)

# Execute the vanilla LLM
def generate_pureLLM(base_agent, query, memories_selected=[], prompt_temp_cd="No Template"):
    agent = base_agent

    model_type = "LLM"
    model_name = agent.agent["ENGINE"][model_type]["MODEL"]
    tokenizer = agent.agent["ENGINE"][model_type]["TOKENIZER"]

    # Apply normal-LLM configuration
    set_normal_agent(agent)

    # Resolve the prompt template assigned to the agent
    prompt_template = agent.set_prompt_template(prompt_temp_cd)

    # Set up the prompt
    prompt = f'{prompt_template}{query}'

    # Execute the LLM
    response = ""
    for prompt, response_chunk, completion in agent.generate_response(model_type, prompt, memories_selected):
        if response_chunk:
            response += response_chunk

    prompt_tokens = dmu.count_token(tokenizer, model_name, prompt)
    response_tokens = dmu.count_token(tokenizer, model_name, response)

    return response, model_name, prompt_tokens, response_tokens

# Execute the vanilla LLM (external call)
def ext_generate_pureLLM(agent_file, query, memories_selected=[], prompt_temp_cd="No Template"):
    base_agent = DigiM_Agent(agent_file)
    response, model_name, prompt_tokens, response_tokens = generate_pureLLM(base_agent, query, memories_selected=[], prompt_temp_cd=prompt_temp_cd)
    return response, model_name, prompt_tokens, response_tokens

# Override agent data from a persona dict (returned by DigiM_AgentPersona.load_personas).
# Overridden: NAME / ACT / PERSONALITY (including character_text/character_file) / HABIT (filter) / KNOWLEDGE (filter) / DEFINE_CODE
# Immutable:  ENGINE / SUPPORT_AGENT / BOOK / SKILL / FEEDBACK / GROUP / ORG / PERSONA_FILES / PERSONA_SOURCE / PERSONA_NOTION_DBS
def _apply_persona(agent_data, persona):
    if not persona:
        return agent_data

    if persona.get("name"):
        agent_data["NAME"] = persona["name"]
    if persona.get("act"):
        agent_data["ACT"] = persona["act"]

    # PERSONALITY: replace entirely with persona.personality. CHARACTER priority is character_file > character_text > CHARACTER inside personality
    if persona.get("personality"):
        new_personality = dict(persona["personality"])
    else:
        new_personality = dict(agent_data.get("PERSONALITY") or {})
    if persona.get("character_file"):
        new_personality["CHARACTER"] = persona["character_file"]
    elif persona.get("character_text"):
        new_personality["CHARACTER"] = persona["character_text"]
    agent_data["PERSONALITY"] = new_personality

    # HABIT: pass through when ["ALL"]; otherwise treat as a whitelist
    habits_filter = persona.get("habits") or ["ALL"]
    if "ALL" not in habits_filter:
        habit_dict = agent_data.get("HABIT") or {}
        agent_data["HABIT"] = {k: v for k, v in habit_dict.items() if k in habits_filter}

    # KNOWLEDGE: pass through when ["ALL"]; otherwise filter by RAG_NAME
    knowledge_filter = persona.get("knowledge") or ["ALL"]
    if "ALL" not in knowledge_filter:
        knowledge_list = agent_data.get("KNOWLEDGE") or []
        agent_data["KNOWLEDGE"] = [k for k in knowledge_list
                                    if k.get("RAG_NAME") in knowledge_filter]

    # DEFINE_CODE: full replacement (an explicit empty dict on the persona side is allowed)
    if persona.get("define_code") is not None:
        agent_data["DEFINE_CODE"] = persona["define_code"]

    return agent_data


def persona_engine_name(persona):
    """The LLM engine a persona answers with: one of the agent's ENGINE.LLM
    names. "" (empty or USER) means the engine the run picked."""
    name = str((persona or {}).get("engine") or "").strip()
    return "" if name.upper() == "USER" else name


def _named_llm_engines(agent_file):
    # Read from the JSON: a built agent keeps only the engine it was flattened to.
    # Inactive engines are left out: in a closed network they are the ones that
    # would call outside.
    conf = ((_read_agent_json(agent_file) or {}).get("ENGINE") or {}).get("LLM") or {}
    if not isinstance(conf, dict) or "FUNC_NAME" in conf:
        return {}
    return {k: v for k, v in conf.items() if k != "DEFAULT" and isinstance(v, dict) and is_entry_active(v)}


def check_persona_engines(agent_file, personas):
    """Raise when a persona names an LLM engine the agent does not define."""
    named = _named_llm_engines(agent_file)
    bad = [f"{p.get('name') or p.get('persona_id')}: {persona_engine_name(p)!r}"
           for p in personas or [] if persona_engine_name(p) and persona_engine_name(p) not in named]
    if bad:
        raise ValueError(
            f"Persona engine not an active engine in ENGINE.LLM of {resolve_agent_file(agent_file)} — "
            + "; ".join(bad)
            + (f" (engines: {', '.join(named)})" if named else " (the agent has no named engines)"))


def apply_persona_engine(agent, agent_file, persona):
    """Swap the persona's own engine in over the run's pick (WebUI / API).
    Returns its name, or "" when the persona keeps the pick."""
    name = persona_engine_name(persona)
    if not name:
        return ""
    check_persona_engines(agent_file, [persona])
    import copy
    agent.agent.setdefault("ENGINE", {})["LLM"] = copy.deepcopy(_named_llm_engines(agent_file)[name])
    agent.set_property(agent.agent)
    return name


# Agent
class DigiM_Agent:
    def __init__(self, agent_file, persona=None):
        agent_data = _read_agent_json(agent_file)
        # A SupportAgentRef carries PERSONALITY / KNOWLEDGE / BOOK inherited
        # from the main agent (see resolve_support_agent). Applied before
        # persona so an explicit persona still wins on PERSONALITY.
        agent_data = _apply_support_overlay(
            agent_data, getattr(agent_file, "overlay", None))
        if persona:
            agent_data = _apply_persona(agent_data, persona)
            self.persona_id = persona.get("persona_id", "")
            self.persona_name = persona.get("name", "")
        else:
            self.persona_id = ""
            self.persona_name = ""
        self.set_property(agent_data)

    # Configure the agent properties
    def set_property(self, agent_data):
        self.agent = agent_data
        # Resolve the nested ENGINE structure: ENGINE.LLM.DEFAULT="GPT" -> ENGINE.LLM = the flat GPT config (clean)
        # Named model configs are kept separately in self._engine_named_configs (so chat_memory.json stays clean)
        self._engine_named_configs = {}
        for model_type in list(self.agent.get("ENGINE", {}).keys()):
            config = self.agent["ENGINE"][model_type]
            if not isinstance(config, dict):
                continue
            # If FUNC_NAME is present directly, the config is already flat (avoid double resolution)
            if "FUNC_NAME" in config:
                continue
            named_configs = {k: v for k, v in config.items() if k != "DEFAULT" and isinstance(v, dict)}
            if not named_configs:
                continue
            # Use the DEFAULT-specified model if provided; otherwise pick the first one
            default_name = config.get("DEFAULT") if isinstance(config.get("DEFAULT"), str) else next(iter(named_configs))
            if default_name in named_configs:
                self.agent["ENGINE"][model_type] = dict(named_configs[default_name])
                self._engine_named_configs[model_type] = named_configs
        self.name = self.agent['NAME']
        self.act = self.agent['ACT']
        self.personality = self.agent['PERSONALITY']
        # ACTIVE-flag filter: hide entries marked ACTIVE=false from runtime,
        # and subtract SKILL.INACTIVE_TOOLS from SKILL.TOOL_LIST. Session-
        # level Temporary Override reaches here via overwrite_items applied
        # before set_property, so re-activating a JSON-inactive entry works
        # too. We keep self.agent unmutated so a second set_property call
        # (post-update_dict) sees the full raw structure — direct readers
        # of self.agent[...] should prefer the filtered views below.
        self.habit = _filter_active_habit(self.agent.get('HABIT') or {})
        self.knowledge = _filter_active_list(self.agent.get('KNOWLEDGE') or [])
        _af = self.agent.get("AGENT_FILE") or getattr(self, "agent_file", "") or self.agent.get("NAME", "")
        _warn_incomplete_vector_entries(_af, self.knowledge, "KNOWLEDGE")
        self.skill = _filter_active_skill(self.agent.get('SKILL') or {})
        # Normalized per-tool skill config (PHASE / ACTIVE / AS_REFERENCE /
        # ARGS_HINT / MAGIC_WORDS). Handles both new SKILL.TOOLS and legacy
        # SKILL.TOOL_LIST — the orchestrator in DigiM_Execute reads this.
        self.skill_tools = normalize_skill_tools(self.agent.get('SKILL') or {})
        # Keep self.skill.TOOL_LIST in sync so slash-command validation,
        # Thinking's ToolInfo builder, and the TOOL_PICK chain type all
        # continue to see a flat name list regardless of source shape.
        if isinstance(self.skill, dict) and self.skill_tools:
            self.skill = dict(self.skill)
            self.skill["TOOL_LIST"] = skill_tool_list_from_normalized(self.skill_tools)
        self.feedback = self.agent["FEEDBACK"]
        self.support_agent = self.agent["SUPPORT_AGENT"]
        self.define_code = self.agent["DEFINE_CODE"] if "DEFINE_CODE" in self.agent else {}
        self.book = _filter_active_list(self.agent.get('BOOK') or []) if 'BOOK' in self.agent else []
        _warn_incomplete_vector_entries(_af, self.book, "BOOK")
        self.system_prompt = self.set_system_prompt()

    # Build the system prompt
    def set_system_prompt(self):
        system_prompt = ""
        if self.name:
            system_prompt += f"あなたの名前は「{self.name}」です。"
        if self.act:
            system_prompt += f"{self.act}として振る舞ってください。"

        # Personality
        if self.personality:
            if 'SEX' in self.personality:
                system_prompt += f"\n性別:{self.personality['SEX']}" if self.personality['SEX'] else ""
            if 'BIRTHDAY' in self.personality:
                system_prompt += f"\n誕生日:{self.personality['BIRTHDAY']}" if self.personality['BIRTHDAY'] else ""
            if 'IS_ALIVE' in self.personality:
                system_prompt += "\n存命: " + "Yes" if self.personality['IS_ALIVE'] else "No"
            if 'NATIONALITY' in self.personality:
                system_prompt += f"\n国籍:{self.personality['NATIONALITY']}" if self.personality['NATIONALITY'] else ""
            # Physical / lifestyle attributes. Emitted only when set so
            # unspecified agents (e.g. utility support-agents) don't get
            # noise appended to their system prompt.
            _p = self.personality
            _phys_fields = [
                ("BLOOD_TYPE",    "血液型"),
                ("RESIDENCE",     "居住地"),
                ("HEIGHT",        "身長"),
                ("WEIGHT",        "体重"),
                ("FOOT_SIZE",     "足のサイズ"),
                ("DOMINANT_HAND", "利き手"),
                ("DOMINANT_FOOT", "利き足"),
                ("HAIRSTYLE",     "髪型"),
                ("GLASSES",       "メガネ"),
                ("PERSONAL_COLOR", "パーソナルカラー"),
            ]
            for _key, _label in _phys_fields:
                _val = _p.get(_key)
                if _val:
                    system_prompt += f"\n{_label}:{_val}"
            _family = _p.get("FAMILY")
            if _family:
                if isinstance(_family, list):
                    system_prompt += f"\n家族構成:{ '、'.join(str(f) for f in _family if f) }"
                else:
                    system_prompt += f"\n家族構成:{_family}"
            if 'BIG5' in self.personality:
                if self.personality['BIG5']:
                    system_prompt += f"\nビックファイブ:[Openness:{self.personality['BIG5']['Openness']*100:.2f}%, Conscientiousness:{self.personality['BIG5']['Conscientiousness']*100:.2f}%, Extraversion:{self.personality['BIG5']['Extraversion']*100:.2f}%, Agreeableness:{self.personality['BIG5']['Agreeableness']*100:.2f}%, Neuroticism:{self.personality['BIG5']['Neuroticism']*100:.2f}%]"

            # Speaking style
            if 'LANGUAGE' in self.personality:
                _lang = self.personality['LANGUAGE']
                if _lang == "__AUTO__":
                    # Auto-match mode: mirror the user's input language, but
                    # still honor an explicit in-prompt request for a
                    # different language (e.g. Japanese input that asks
                    # "Reply in English" should get an English reply).
                    system_prompt += (
                        "\nLanguage policy: Reply in the same language as the user's "
                        "most recent input. If the user explicitly asks in that input "
                        "for a reply in a specific language, honor that request instead."
                    )
                elif _lang:
                    # Explicit forced language.
                    system_prompt += (
                        f"\nLanguage: {_lang} "
                        f"(you MUST respond in this language)."
                    )
            if 'SPEAKING_STYLE' in self.personality:
                if self.personality['SPEAKING_STYLE']:
                    prompt_temps_json = dmms.load("prompt_templates")
                    speaking_style = prompt_temps_json['SPEAKING_STYLE'][self.personality['SPEAKING_STYLE']]
                    system_prompt += f"\n口調:{speaking_style}"

            # Character profile
            if 'CHARACTER' in self.personality:
                character = self.personality["CHARACTER"]
                if character:
                    _ch = character.strip().lower()
                    if _ch.endswith(".txt") or _ch.endswith(".md"):
                        character = dmu.read_text_file(character.strip(), character_folder_path)
                    system_prompt += f"\n\nあなたのキャラクター設定:\n{character}"

        return system_prompt

    # Build the contents context
    def set_contents_context(self, seq, sub_seq, contents, cache=None):
        context, records, image_files = dmc.create_contents_context(self.agent, contents, seq, sub_seq, cache)
        return context, records, image_files

    # Fetch the prompt template
    def set_prompt_template(self, prompt_temp_cd):
        prompt_template = dmc.set_prompt_template(prompt_temp_cd)
        return prompt_template

    # Build the knowledge (RAG) context
    def set_knowledge_context(self, query, query_vecs=[], exec_info={}, meta_searches=[], private_mode=False):
        knowledge_context, knowledge_selected = dmc.create_rag_context(query, query_vecs=query_vecs, rags=self.knowledge, exec_info=exec_info, meta_searches=meta_searches, define_code=self.define_code, private_mode=private_mode)
        return knowledge_context, knowledge_selected

    # Execute the LLM
    def generate_response(self, model_type, query, memories=[], image_paths={}, stream_mode=True):
        for prompt, response, completion in dmfm.call_function_by_name(self.agent["ENGINE"][model_type]["FUNC_NAME"], query, self.system_prompt, self.agent["ENGINE"][model_type], memories, image_paths, self.skill, stream_mode):
            yield prompt, response, completion

    # Execute the vanilla LLM (no persona)
    def generate_pureLLM(self, query, memories=[], prompt_temp_cd="No Template"):
        response, model_name, prompt_tokens, response_tokens = generate_pureLLM(self.agent, query, memories, prompt_temp_cd)
        return response, model_name, prompt_tokens, response_tokens

    # Switch the agent's mode based on commands (MAGIC_WORD) in the query [magic words are migrating to tasks]
    def set_practice_by_command(self, query):
        habit = "DEFAULT"
        for k, v in self.habit.items():
            magic_words = v.get("MAGIC_WORDS", [])
            if any(word in query for word in magic_words if word):
                habit = k
        return habit
