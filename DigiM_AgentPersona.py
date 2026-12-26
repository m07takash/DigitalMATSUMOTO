"""Storage abstraction for agent personas (Excel, RDB and Notion).

Switched by the agent's PERSONA_SOURCE, else AGENT_PERSONA_SOURCE (default: EXCEL):
  - "EXCEL":  use xlsx files under user/common/agent/persona_data/
  - "RDB":    use the PostgreSQL `digim_agent_personas` table
  - "NOTION": use the Notion databases named in the agent's PERSONA_NOTION_DBS
  - "BOTH":   merge Excel + RDB (the same persona_id prefers RDB)
  - a list such as ["NOTION", "EXCEL"]: merge in that order (earlier wins)

psycopg2 and the Notion client are lazy-imported, so neither is required for
the EXCEL mode.

Excel schema (sheet name: personas, one row per persona):
  persona_id / template_agent / org(JSON) /
  company / dept / name / act / purpose /
  personality(JSON) / habits(CSV or "ALL") /
  knowledge(CSV or "ALL") / define_code(JSON) /
  character_text / character_file / active(Y|N) /
  character_image / character_icon (path or URL; a files property in Notion)

ORG matching:
  Matches when the persona-side ORG (dict) contains every key of the agent-side
  ORG (dict) with equal values (the agent side is a subset of the persona side).
"""
import copy
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import pandas as pd

import DigiM_Util as dmu

logger = logging.getLogger(__name__)

system_setting_dict = dmu.read_yaml_file("setting.yaml")
agent_folder_path = system_setting_dict.get("AGENT_FOLDER", "user/common/agent/")
PERSONA_DATA_FOLDER = str(Path(agent_folder_path) / "persona_data") + "/"

_PERSONA_COLUMNS = [
    "persona_id", "template_agent", "org",
    "company", "dept", "name", "act", "purpose",
    "personality", "habits", "knowledge", "define_code",
    "character_text", "character_file", "active",
    "character_image", "character_icon", "engine", "skills",
]
_JSON_COLUMNS = {"org", "personality", "define_code"}
_LIST_COLUMNS = {"habits", "knowledge"}


def get_source():
    return (os.getenv("AGENT_PERSONA_SOURCE") or "EXCEL").upper()


def _parse_cell(col, value):
    """Normalize a cell value (None / empty / JSON / CSV)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        s = ""
    else:
        s = str(value).strip()
    if col == "skills":
        # SKILL names this persona adds (`-Name` takes one away); empty = the agent's own
        return [v.strip() for v in re.split(r"[,、\n]", s) if v.strip()]
    if not s:
        if col == "active":
            return "Y"
        if col in _JSON_COLUMNS:
            return {}
        if col in _LIST_COLUMNS:
            return ["ALL"]
        return ""
    if col in _JSON_COLUMNS:
        try:
            return json.loads(s)
        except Exception:
            logger.warning(f"failed to parse JSON for persona column {col}: {s!r}")
            return {}
    if col in _LIST_COLUMNS:
        if s.upper() == "ALL":
            return ["ALL"]
        return [v.strip() for v in s.split(",") if v.strip()]
    return s


def _row_to_persona(row):
    persona = {}
    for col in _PERSONA_COLUMNS:
        if col in row.index:
            persona[col] = _parse_cell(col, row[col])
        else:
            persona[col] = _parse_cell(col, None)
    return persona


# ---------- File backend (Excel + CSV) ----------
_FILE_EXTS = (".xlsx", ".csv")


def _read_persona_dataframe(path: Path):
    """Read one persona file (.xlsx or .csv) into a DataFrame of strings.
    Schema is the same as the Excel sheet `personas` (same column names).
    For CSV, the file itself is one persona table (no sheet concept).
    """
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return pd.read_excel(str(path), sheet_name="personas", dtype=str).fillna("")
    if suffix == ".csv":
        # utf-8-sig handles a UTF-8 BOM if present; falls back to CP932 for legacy Excel-exported CSVs.
        for enc in ("utf-8-sig", "cp932", "utf-8"):
            try:
                return pd.read_csv(str(path), dtype=str, encoding=enc).fillna("")
            except UnicodeDecodeError:
                continue
        raise UnicodeDecodeError("utf-8/cp932", b"", 0, 1, f"could not decode {path}")
    raise ValueError(f"unsupported persona file extension: {suffix}")


def _load_personas_excel(persona_files=None):
    """Load personas from xlsx and csv files under PERSONA_DATA_FOLDER.

    Function name is kept for backward compatibility; despite the name it now
    also handles CSV files with the same column schema.
    """
    folder = Path(PERSONA_DATA_FOLDER)
    if not folder.exists():
        return []
    if persona_files:
        targets = [folder / f for f in persona_files]
    else:
        targets = sorted(p for ext in _FILE_EXTS for p in folder.glob(f"*{ext}"))

    personas = []
    for path in targets:
        if not path.exists():
            logger.warning(f"persona file does not exist: {path}")
            continue
        if path.suffix.lower() not in _FILE_EXTS:
            logger.warning(f"unsupported persona file extension (skipping): {path}")
            continue
        try:
            df = _read_persona_dataframe(path)
        except Exception as e:
            logger.warning(f"failed to read persona file {path}: {e}")
            continue
        for _, row in df.iterrows():
            persona = _row_to_persona(row)
            if not persona.get("persona_id"):
                continue
            if persona.get("active", "Y") == "N":
                continue
            personas.append(persona)
    return personas


# ---------- RDB backend ----------
_RDB_DDL = """
CREATE TABLE IF NOT EXISTS digim_agent_personas (
    persona_id     TEXT PRIMARY KEY,
    template_agent TEXT,
    org            JSONB,
    company        TEXT,
    dept           TEXT,
    name           TEXT,
    act            TEXT,
    personality    JSONB,
    habits         JSONB,
    knowledge      JSONB,
    define_code    JSONB,
    character_text TEXT,
    character_file TEXT,
    active         CHAR(1) DEFAULT 'Y',
    purpose        TEXT
);
ALTER TABLE digim_agent_personas ADD COLUMN IF NOT EXISTS purpose TEXT;
"""


def _safe_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _rdb_config():
    # One definition of the connection, so POSTGRES_SSLMODE reaches every
    # store: a local container without SSL could not be used otherwise.
    import DigiM_SessionStore as _dmss
    return _dmss.pg_connect_kwargs()


def _rdb_connect():
    import psycopg2
    return psycopg2.connect(**_rdb_config())


def _ensure_table(conn):
    with conn.cursor() as cur:
        cur.execute(_RDB_DDL)
    conn.commit()


def _load_personas_rdb():
    conn = _rdb_connect()
    try:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT persona_id, template_agent, org, company, dept, name, act,
                       personality, habits, knowledge, define_code,
                       character_text, character_file, active, purpose
                FROM digim_agent_personas
                WHERE active='Y' OR active IS NULL
            """)
            rows = cur.fetchall()
        personas = []
        for row in rows:
            personas.append({
                "persona_id":     row[0] or "",
                "template_agent": row[1] or "",
                "org":            row[2] or {},
                "company":        row[3] or "",
                "dept":           row[4] or "",
                "name":           row[5] or "",
                "act":            row[6] or "",
                "personality":    row[7] or {},
                "habits":         row[8] or ["ALL"],
                "knowledge":      row[9] or ["ALL"],
                "define_code":    row[10] or {},
                "character_text": row[11] or "",
                "character_file": row[12] or "",
                "active":         row[13] or "Y",
                "purpose":        row[14] or "",
            })
        return personas
    finally:
        conn.close()


def _upsert_persona_rdb(persona):
    conn = _rdb_connect()
    try:
        _ensure_table(conn)
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO digim_agent_personas
                (persona_id, template_agent, org, company, dept, name, act,
                 personality, habits, knowledge, define_code,
                 character_text, character_file, active, purpose)
                VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s,
                        %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb,
                        %s, %s, %s, %s)
                ON CONFLICT (persona_id) DO UPDATE SET
                    template_agent = EXCLUDED.template_agent,
                    org            = EXCLUDED.org,
                    company        = EXCLUDED.company,
                    dept           = EXCLUDED.dept,
                    name           = EXCLUDED.name,
                    act            = EXCLUDED.act,
                    personality    = EXCLUDED.personality,
                    habits         = EXCLUDED.habits,
                    knowledge      = EXCLUDED.knowledge,
                    define_code    = EXCLUDED.define_code,
                    character_text = EXCLUDED.character_text,
                    character_file = EXCLUDED.character_file,
                    active         = EXCLUDED.active,
                    purpose        = EXCLUDED.purpose
            """, (
                persona.get("persona_id", ""),
                persona.get("template_agent", ""),
                json.dumps(persona.get("org", {}), ensure_ascii=False),
                persona.get("company", ""),
                persona.get("dept", ""),
                persona.get("name", ""),
                persona.get("act", ""),
                json.dumps(persona.get("personality", {}), ensure_ascii=False),
                json.dumps(persona.get("habits", ["ALL"]), ensure_ascii=False),
                json.dumps(persona.get("knowledge", ["ALL"]), ensure_ascii=False),
                json.dumps(persona.get("define_code", {}), ensure_ascii=False),
                persona.get("character_text", ""),
                persona.get("character_file", ""),
                persona.get("active", "Y"),
                persona.get("purpose", ""),
            ))
        conn.commit()
    finally:
        conn.close()


# ---------- Notion backend ----------
# One page per persona. Property names are the column names above (matched
# case-insensitively); the title property stands in for `name` when there is
# no `name` property, and the page body for `character_text`.
# Personas are read on every WebUI rerun (the sidebar lists them), so a
# database is queried at most once per PERSONA_NOTION_CACHE_SEC and a page
# body is fetched again only when the page was edited.
_notion_lock = threading.Lock()
_notion_db_cache = {}    # db_id -> (fetched_at, personas)
_notion_body_cache = {}  # page_id -> (last_edited_time, text)


def clear_notion_cache():
    """Forget the persona lists read from Notion, so the next read queries the
    database again (an icon or a column was just changed there)."""
    with _notion_lock:
        _notion_db_cache.clear()


def _notion_cache_sec():
    return _safe_int(system_setting_dict.get("PERSONA_NOTION_CACHE_SEC"), 60)


def _notion_db_id(name):
    try:
        import DigiM_MstStore as _dmms
        mst = _dmms.load("notion_db") or {}
    except Exception:
        mst = {}
    return mst.get(name) or name


def _notion_prop_text(prop):
    ptype = (prop or {}).get("type")
    val = (prop or {}).get(ptype)
    if ptype in ("title", "rich_text"):
        # Notion splits long text into several segments; reading only the
        # first would cut a JSON cell such as personality in half.
        return "".join(seg.get("plain_text", "") for seg in (val or []))
    if ptype in ("select", "status"):
        return (val or {}).get("name", "") if val else ""
    if ptype == "multi_select":
        return ",".join(o.get("name", "") for o in (val or []) if o.get("name"))
    if ptype == "checkbox":
        return "Y" if val else "N"
    if ptype == "number":
        if val is None:
            return ""
        return str(int(val)) if float(val).is_integer() else str(val)
    if ptype == "date":
        return (val or {}).get("start", "") if val else ""
    if ptype in ("url", "email", "phone_number"):
        return val or ""
    if ptype == "files":
        # The first file only. Uploaded files come back as signed URLs that
        # expire in about an hour, so whoever uses one downloads it right away.
        for f in (val or []):
            url = ((f or {}).get(f.get("type")) or {}).get("url")
            if url:
                return url
        return ""
    if ptype == "unique_id":
        if not val:
            return ""
        num = val.get("number")
        return f"{val['prefix']}-{num}" if val.get("prefix") else str(num if num is not None else "")
    if ptype == "formula":
        ftype = (val or {}).get("type")
        fval = (val or {}).get(ftype)
        if ftype == "boolean":
            return "Y" if fval else "N"
        if ftype == "date":
            return (fval or {}).get("start", "") if fval else ""
        return "" if fval is None else str(fval)
    return ""


def _notion_query_all(db_id):
    import requests
    import DigiM_Notion as _dmn
    results, cursor = [], None
    while True:
        payload = {"page_size": 100}
        if cursor:
            payload["start_cursor"] = cursor
        resp = requests.post(f"https://api.notion.com/v1/databases/{db_id}/query",
                             headers=_dmn.notion_headers, json=payload, timeout=30)
        if resp.status_code != 200:
            raise RuntimeError(f"Notion query failed ({resp.status_code}): {resp.text[:200]}")
        body = resp.json()
        results.extend(body.get("results", []))
        if not body.get("has_more"):
            return results
        cursor = body.get("next_cursor")


def _notion_page_body(page):
    page_id = page.get("id", "")
    edited = page.get("last_edited_time", "")
    with _notion_lock:
        hit = _notion_body_cache.get(page_id)
    if hit and hit[0] == edited:
        return hit[1]
    import DigiM_Notion as _dmn
    text = (_dmn.get_page_body_text(page_id) or "").strip()
    with _notion_lock:
        _notion_body_cache[page_id] = (edited, text)
    return text


def _notion_page_to_persona(page):
    props = page.get("properties") or {}
    by_name = {str(k).strip().lower(): v for k, v in props.items()}
    raw = {col: _notion_prop_text(by_name[col]) for col in _PERSONA_COLUMNS if col in by_name}
    if not raw.get("name"):
        title = next((v for v in props.values() if (v or {}).get("type") == "title"), None)
        if title:
            raw["name"] = _notion_prop_text(title)
    persona = {col: _parse_cell(col, raw.get(col)) for col in _PERSONA_COLUMNS}
    # Typing JSON into a Notion cell is error-prone, so company / dept stand in
    # for an empty org; without an org the persona would match no ORG at all.
    if not persona["org"] and persona.get("company"):
        persona["org"] = {"company": persona["company"]}
        if persona.get("dept"):
            persona["org"]["dept"] = persona["dept"]
    # character_file still wins in _apply_persona, so the body is only read
    # when it would actually be used.
    if not persona["character_text"] and not persona["character_file"]:
        persona["character_text"] = _notion_page_body(page)
    return persona


def _load_notion_db(name):
    db_id = _notion_db_id(name)
    with _notion_lock:
        hit = _notion_db_cache.get(db_id)
    if hit and time.time() - hit[0] < _notion_cache_sec():
        return copy.deepcopy(hit[1])
    try:
        personas = []
        for page in _notion_query_all(db_id):
            persona = _notion_page_to_persona(page)
            if not persona.get("persona_id") or persona.get("active", "Y") == "N":
                continue
            personas.append(persona)
        # Notion returns pages newest first; Excel keeps row order. Sorting by id
        # keeps the sidebar and the selector's candidate order stable.
        personas.sort(key=lambda p: str(p["persona_id"]))
    except Exception as e:
        # A Notion outage should not empty the persona list mid-session; serve
        # the last good read when there is one.
        logger.warning(f"failed to read personas from Notion DB {name}: {e}")
        return copy.deepcopy(hit[1]) if hit else []
    with _notion_lock:
        _notion_db_cache[db_id] = (time.time(), personas)
    return copy.deepcopy(personas)


def _load_personas_notion(notion_dbs):
    if not notion_dbs:
        logger.warning("persona source NOTION has no PERSONA_NOTION_DBS to read")
        return []
    if isinstance(notion_dbs, str):
        notion_dbs = [notion_dbs]
    personas = []
    for name in notion_dbs:
        personas.extend(_load_notion_db(name))
    return personas


# ---------- public API ----------
_SOURCE_ALIASES = {"BOTH": ["RDB", "EXCEL"]}


def _source_list(src):
    items = src if isinstance(src, (list, tuple)) else str(src or "").split(",")
    out = []
    for s in items:
        for name in _SOURCE_ALIASES.get(str(s).strip().upper(), [str(s).strip().upper()]):
            if name and name not in out:
                out.append(name)
    return out or ["EXCEL"]


def _agent_persona_settings(template_agent):
    try:
        data = dmu.read_json_file(template_agent, agent_folder_path) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def initial_persona_ids(agent_data, personas):
    """persona_ids an agent starts with, from EXECUTION_DEFAULTS.PERSONAS_SELECTED:
    "ALL", or a list of persona_ids / names. Nothing is selected without it."""
    want = ((agent_data or {}).get("EXECUTION_DEFAULTS") or {}).get("PERSONAS_SELECTED")
    if isinstance(want, str):
        want = [want]
    if not isinstance(want, list):
        return []
    want = {str(w).strip() for w in want}
    everyone = any(w.upper() == "ALL" for w in want)
    return [p["persona_id"] for p in personas
            if everyone or p["persona_id"] in want or p.get("name") in want]


def load_personas(template_agent=None, persona_files=None, source=None, notion_dbs=None):
    """Return all personas. When template_agent is specified, return only those
    targeting that template (or those unspecified, i.e. shared across all templates).
    Specifying source lets you switch the reference source per agent ("EXCEL"/"RDB"/
    "NOTION"/"BOTH" or a list of them). Settings left unspecified are read from the
    template agent's JSON (PERSONA_SOURCE / PERSONA_FILES / PERSONA_NOTION_DBS),
    then fall back to the AGENT_PERSONA_SOURCE environment variable."""
    if template_agent and (source is None or persona_files is None or notion_dbs is None):
        agent_data = _agent_persona_settings(template_agent)
        if source is None:
            source = agent_data.get("PERSONA_SOURCE")
        if persona_files is None:
            persona_files = agent_data.get("PERSONA_FILES") or None
        if notion_dbs is None:
            notion_dbs = agent_data.get("PERSONA_NOTION_DBS") or None

    personas, seen = [], set()
    for src in _source_list(source or get_source()):
        if src == "EXCEL":
            loaded = _load_personas_excel(persona_files)
        elif src == "RDB":
            loaded = _load_personas_rdb()
        elif src == "NOTION":
            loaded = _load_personas_notion(notion_dbs)
        else:
            logger.warning(f"unknown persona source (skipping): {src}")
            continue
        for p in loaded:
            if p["persona_id"] not in seen:
                seen.add(p["persona_id"])
                personas.append(p)

    if template_agent:
        personas = [p for p in personas
                    if not p.get("template_agent") or p["template_agent"] == template_agent]
    return personas


def find_personas_by_org(agent_org, template_agent=None, persona_files=None, source=None,
                         notion_dbs=None):
    """Return personas whose ORG (dict) contains every key of the agent-side ORG with equal
    values (subset match). If agent_org is an empty dict, return all personas.
    `source` lets you switch the reference source per agent."""
    personas = load_personas(template_agent, persona_files, source=source, notion_dbs=notion_dbs)
    if not isinstance(agent_org, dict) or not agent_org:
        return personas
    matched = []
    for p in personas:
        org = p.get("org") or {}
        if not isinstance(org, dict):
            continue
        if all(org.get(k) == v for k, v in agent_org.items()):
            matched.append(p)
    return matched


def upsert_personas_from_file(file_path):
    """UPSERT every persona from a file (.xlsx or .csv) into the RDB. Rows with active='N'
    are also recorded as logical deletes (kept as-is).
    Returns: counts (upsert, skip)."""
    df = _read_persona_dataframe(Path(file_path))
    cnt_upsert, cnt_skip = 0, 0
    for _, row in df.iterrows():
        persona = _row_to_persona(row)
        if not persona.get("persona_id"):
            cnt_skip += 1
            continue
        _upsert_persona_rdb(persona)
        cnt_upsert += 1
    return cnt_upsert, cnt_skip


# Legacy alias (kept so existing callers using the Excel-only name keep working)
upsert_personas_from_excel = upsert_personas_from_file
