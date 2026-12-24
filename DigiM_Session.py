import os
import json
import logging
import shutil
import threading
from datetime import datetime
from pathlib import Path

# Per-session-file write lock (prevents race conditions)
_session_file_locks: dict = {}
_session_file_locks_meta = threading.Lock()

def _get_file_lock(file_path: str) -> threading.Lock:
    with _session_file_locks_meta:
        if file_path not in _session_file_locks:
            _session_file_locks[file_path] = threading.Lock()
        return _session_file_locks[file_path]

from dotenv import load_dotenv
import DigiM_Util as dmu
import DigiM_SessionStore as _dmss

logger = logging.getLogger(__name__)

# Load folder paths and other settings from setting.yaml
system_setting_dict = dmu.read_yaml_file("setting.yaml")
user_folder_path = system_setting_dict["USER_FOLDER"]
session_folder_prefix = system_setting_dict["SESSION_FOLDER_PREFIX"]
session_file_name = system_setting_dict["SESSION_FILE_NAME"]
session_status_file_name = system_setting_dict["SESSION_STATUS_FILE_NAME"]
session_contents_folder = system_setting_dict["SESSION_CONTENTS_FOLDER"]
session_analytics_folder = system_setting_dict["SESSION_ANALYTICS_FOLDER"]
archive_folder = system_setting_dict["ARCHIVE_FOLDER"]
archive_days = int(system_setting_dict.get("ARCHIVE_DAYS", 30))

# Load system.env and set environment variables
if os.path.exists("system.env"):
    load_dotenv("system.env")
temp_move_flg = os.getenv("TEMP_MOVE_FLG")

DB_EXPORT_DONE = "DONE"
DB_EXPORT_UNDO = "UNDO"

# Get the list of sessions
# A status.yaml missing a field is filled in from the session itself, and
# get_last_update_date / get_agent_file / get_ids each load the whole history —
# seconds per listing, repeated every time the UI rebuilds the list. Keep the
# resolved status per folder, keyed on the file's mtime so edits still land.
_session_status_cache = {}


def get_session_list():
    sessions = []
    for session_folder_name in os.listdir(user_folder_path):
        try:
            if session_folder_name.startswith(session_folder_prefix):
                session_folder_path = os.path.join(user_folder_path, session_folder_name)
                session_status_path = str(Path(session_folder_path) / session_status_file_name)
                try:
                    _status_mtime = os.path.getmtime(session_status_path)
                except OSError:
                    _status_mtime = 0
                _cached = _session_status_cache.get(session_folder_name)
                if _cached and _cached[0] == _status_mtime:
                    sessions.append(dict(_cached[1]))
                    continue
                status_dict = {}
                status_dict = dmu.read_yaml_file(session_status_path)
                if "id" not in status_dict:
                    status_dict["id"] = session_folder_name[len(session_folder_prefix):]
                session_id = status_dict["id"]
                if "name" not in status_dict:
                    status_dict["name"] = get_session_name(session_id)
                if "active" not in status_dict:
                    status_dict["active"] = "Y"
                if "agent" not in status_dict:
                    status_dict["agent"] = get_agent_file(session_id)
                if "last_update_date" not in status_dict:
                    status_dict["last_update_date"] = get_last_update_date(session_id)
                if "service_id" not in status_dict or "user_id" not in status_dict:
                    service_id, user_id = get_ids(session_id)
                    if "service_id" not in status_dict:
                        status_dict["service_id"] = service_id
                    if "user_id" not in status_dict:
                        status_dict["user_id"] = user_id
                _session_status_cache[session_folder_name] = (_status_mtime, dict(status_dict))
                sessions.append(status_dict)
        except Exception as e:
            logger.warning(f"Skipped {session_folder_name} due to error: {e}")
            continue
    return sessions

# Get the list of inactive sessions
def get_session_list_inactive():
    sessions_list = []
    sessions = get_session_list()
    for session_status in sessions:
        if session_status["active"] == "N":
            sessions_list.append(session_status)
    return sessions_list

# Get the list of sessions (for the UI)
def get_session_list_visible(input_service_id, input_user_id, admin_flg="N"):
    sessions_list = []
    sessions = get_session_list()
    for session_status in sessions:
        if admin_flg=="Y" or (input_service_id == session_status["service_id"] and input_user_id == session_status["user_id"]):
            sessions_list.append(session_status)
    sessions_list_sorted = sorted(sessions_list, key=lambda x: x.get("last_update_date"), reverse=True)
    return sessions_list_sorted

# Get the list of inactive sessions (for the UI)
def get_session_list_inactive_visible(input_service_id, input_user_id, admin_flg="N"):
    sessions_list = []
    sessions = get_session_list_inactive()
    for session_status in sessions:
        if admin_flg=="Y" or (input_service_id == session_status["service_id"] and input_user_id == session_status["user_id"]):
            sessions_list.append(session_status)
    sessions_list_sorted = sorted(sessions_list, key=lambda x: x.get("last_update_date"), reverse=True)
    return sessions_list_sorted

# Get the session dictionary by session ID
def get_session_data(session_id):
    # `session_folder_prefix + session_id` names the on-disk folder, not the store
    # key — DigiMSession saves under the bare session_id. Pass both so the file
    # store still resolves legacy sessions by path.
    session_folder = str(Path(user_folder_path) / (session_folder_prefix + session_id)) + "/"
    return _dmss.load_history(session_id, session_folder)

# Get the session status data by session ID
def get_status_data(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = dmu.read_yaml_file(session_status_path)
    return status_dict

# Get the maximum sequence number from a dictionary
def max_seq_dict(session_dict):
    max_seq = 0
    seqs = [int(k) for k in session_dict.keys() if k.isdigit()]
    if seqs:
        max_seq = max(seqs, key=int)
    return str(max_seq)

# Get the session name
def get_session_name(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = {}
    status_dict = dmu.read_yaml_file(session_status_path)
    session_name = ""
    if "name" in status_dict:
        session_name = status_dict["name"]
    else:
        session_file_dict = get_session_data(session_id)
        session_file_active_dict = {k: v for k, v in session_file_dict.items() if v["SETTING"].get("FLG") == "Y"}
        if session_file_active_dict:
            max_seq = max_seq_dict(session_file_active_dict)
            max_sub_seq = max_seq_dict(session_file_active_dict[max_seq])
            session_name = session_file_active_dict[max_seq][max_sub_seq]["setting"]["session_name"]
    return session_name

# Get service name and user name from chat history
def get_ids(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = {}
    status_dict = dmu.read_yaml_file(session_status_path)
    service_id = ""
    if "service_id" in status_dict:
        service_id = status_dict["service_id"]
    else:
        session_file_dict = get_session_data(session_id)
        session_file_active_dict = {k: v for k, v in session_file_dict.items() if v["SETTING"].get("FLG") == "Y"}
        if session_file_active_dict:
            max_seq = max(session_file_active_dict.keys(), key=int)
            if "service_info" in session_file_active_dict[max_seq]["SETTING"]:
                service_id = session_file_active_dict[max_seq]["SETTING"]["service_info"]["SERVICE_ID"]
    user_id = ""
    if "user_id" in status_dict:
        user_id = status_dict["user_id"]
    else:
        session_file_dict = get_session_data(session_id)
        session_file_active_dict = {k: v for k, v in session_file_dict.items() if v["SETTING"].get("FLG") == "Y"}
        if session_file_active_dict:
            max_seq = max(session_file_active_dict.keys(), key=int)
            if "user_info" in session_file_active_dict[max_seq]["SETTING"]:
                user_id = session_file_active_dict[max_seq]["SETTING"]["user_info"]["USER_ID"]
    return service_id, user_id

# Get the chat history's last update date
def get_last_update_date(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = {}
    status_dict = dmu.read_yaml_file(session_status_path)
    current_date = datetime.now()
    last_update_date = current_date
    if "last_update_date" in status_dict:
        last_update_date = datetime.strptime(status_dict["last_update_date"], "%Y-%m-%d %H:%M:%S.%f")
    else:
        session_file_dict = get_session_data(session_id)
        session_file_active_dict = {k: v for k, v in session_file_dict.items() if v["SETTING"].get("FLG") == "Y"}
        if session_file_active_dict:
            max_seq = max(session_file_active_dict.keys(), key=int)
            max_sub_seq = 0
            sub_seq_candidates = [k for k, v in session_file_active_dict[max_seq].items() if isinstance(v, dict) and "response" in v]
            if sub_seq_candidates:
                max_sub_seq = max(sub_seq_candidates, key=int)
                last_update_date = datetime.strptime(session_file_active_dict[max_seq][max_sub_seq]["response"]["timestamp"], "%Y-%m-%d %H:%M:%S.%f")
    last_update_date_str = str(last_update_date)
    return last_update_date_str

# Get the agent file
def get_agent_file(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = {}
    status_dict = dmu.read_yaml_file(session_status_path)
    agent_file = ""
    if "agent" in status_dict:
        agent_file = status_dict["agent"]
    else:
        session_file_dict = get_session_data(session_id)
        session_file_active_dict = {k: v for k, v in session_file_dict.items() if v["SETTING"].get("FLG") == "Y"}
        if session_file_active_dict:
            max_seq = max_seq_dict(session_file_active_dict)
            max_sub_seq = max_seq_dict(session_file_active_dict[max_seq])
            agent_file = session_file_active_dict[max_seq]["1"]["setting"]["agent_file"]
    return agent_file

# Get the engine name last executed in the session
def get_last_engine_name(session_id):
    session_file_dict = get_session_data(session_id)
    if not session_file_dict:
        return ""
    session_file_active_dict = {k: v for k, v in session_file_dict.items() if isinstance(v, dict) and v.get("SETTING", {}).get("FLG") == "Y"}
    if not session_file_active_dict:
        return ""
    # The newest answer given with the run's pick: one given with a persona's
    # own engine (setting.persona_engine) says nothing about the pick.
    def _desc(keys):
        return sorted((k for k in keys if str(k).isdigit()), key=int, reverse=True)
    for _seq in _desc(session_file_active_dict):
        for _sub in _desc(session_file_active_dict[_seq]):
            setting = (session_file_active_dict[_seq][_sub] or {}).get("setting", {}) or {}
            if setting.get("persona_engine"):
                continue
            engine = setting.get("engine", {}) or {}
            return engine.get("NAME", engine.get("MODEL", ""))
    return ""

# Get the session active state
def get_active_session(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = {}
    status_dict = dmu.read_yaml_file(session_status_path)
    if "active" in status_dict:
        active_flg = status_dict["active"]
    else:
        active_flg = "Y"
    return active_flg

# Get the session user_dialog save state
def get_user_dialog_session(session_id):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    status_dict = {}
    status_dict = dmu.read_yaml_file(session_status_path)
    # user_dialog is one of SAVED / UNSAVED / DISCARD / NONE
    if "user_dialog" in status_dict:
        user_dialog_status = status_dict["user_dialog"]
    else:
        user_dialog_status = "UNSAVED"
    return user_dialog_status

# Get the situation
def get_situation(session_id):
    session_folder = str(Path(user_folder_path) / (session_folder_prefix + session_id)) + "/"
    session_file_dict = _dmss.load_history(session_id, session_folder)
    # Turns holding only a SETTING have no prompt to read the situation from.
    session_file_active_dict = {k: v for k, v in session_file_dict.items()
                                if v["SETTING"].get("FLG") == "Y" and any(sk != "SETTING" for sk in v)}
    situation = {}

    # Get the situation from the max seq / sub_seq
    if session_file_active_dict:
        max_seq = max_seq_dict(session_file_active_dict)
        max_sub_seq = max_seq_dict(session_file_active_dict[max_seq])
        _turn = session_file_active_dict[max_seq].get(max_sub_seq) or {}
        situation = ((_turn.get("prompt") or {}).get("query") or {}).get("situation") or {}

    return situation

# Get the DB Export status and lastSeq
def get_db_export_info(session_id):
    status_dict = get_status_data(session_id)
    info = status_dict.get("db_export")
    if not isinstance(info, dict):
        return "", 0
    return info.get("status", ""), int(info.get("last_seq", 0))

# Update the DB Export status to DONE
def save_db_export_done(session_id, last_seq: int):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    dmu.save_yaml_file({"db_export": {"status": DB_EXPORT_DONE, "last_seq": last_seq}}, session_status_path)

# Update the DB Export status to UNDO
def save_db_export_undo(session_id, last_seq: int):
    session_key = session_folder_prefix + session_id
    session_status_path = str(Path(user_folder_path) / session_key / session_status_file_name)
    dmu.save_yaml_file({"db_export": {"status": DB_EXPORT_UNDO, "last_seq": last_seq}}, session_status_path)

# ZIP-compress session folders that haven't been updated for 30+ days, then delete them
def archive_old_sessions(days: int = None) -> dict:
    """Kept for callers of the old API; the work is now
    DigiM_HistoryArchive.purge, which also handles sessions whose history is
    in PostgreSQL / Cosmos (this function used to delete their folders and
    leave the rows behind, un-backed-up)."""
    import DigiM_HistoryArchive as _ha
    rep = _ha.purge(days if days is not None else archive_days)
    return {"zip_path": os.path.join(_ha.cfg.archive_folder, rep["zip"]) if rep["zip"] else None,
            "archived": [f"{session_folder_prefix}{s}" for s in rep["purged"]],
            "skipped": [f"{session_folder_prefix}{s['id']}" for s in rep["skipped"]],
            "errors": rep["errors"]}


# ---- Taking a session for one turn --------------------------------------
# status.yaml's LOCKED is what the WebUI, the API and the history archive read,
# but checking it and then writing it are two steps: two requests for one
# session (two gunicorn workers, the API and the WebUI) could both see it free
# and run at once, the second save overwriting the first turn. The check and
# the write happen under an OS file lock, which also holds across processes on
# one host (several hosts need a database lock instead).
try:
    import fcntl as _fcntl
except ImportError:          # Windows: only threads of this process are kept apart
    _fcntl = None


def _lock_stale_sec() -> float:
    # A LOCKED left behind by a process that died would keep the session
    # unusable for good; one not updated for this long is taken over. Running
    # turns keep rewriting status.yaml (progress messages). 0 disables.
    try:
        return float(system_setting_dict.get("SESSION_LOCK_STALE_SEC", 3600) or 0)
    except (TypeError, ValueError):
        return 3600.0


def _session_lock_file(session_id: str) -> str:
    # Outside the session folder, so taking the lock never changes the folder
    # the history archive compares before and after zipping.
    folder = Path(user_folder_path) / ".session_locks"
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder / f"{session_folder_prefix}{session_id}.lock")


def acquire_session_lock(session_id: str, wait_sec: float = 0, status_path: str = "",
                         poll_sec: float = 1.0) -> bool:
    """Mark the session LOCKED for this caller, or return False when another
    turn holds it (after waiting up to `wait_sec`)."""
    import time as _t
    status_path = status_path or str(Path(user_folder_path) / (session_folder_prefix + session_id)
                                     / session_status_file_name)
    lock_path = _session_lock_file(session_id)
    deadline = _t.monotonic() + max(0.0, float(wait_sec or 0))
    while True:
        with _get_file_lock(lock_path):
            with open(lock_path, "a") as fh:
                if _fcntl is not None:
                    _fcntl.flock(fh.fileno(), _fcntl.LOCK_EX)
                try:
                    st = dmu.read_yaml_file(status_path) or {}
                    locked = st.get("status") == "LOCKED"
                    stale = _lock_stale_sec()
                    if locked and stale > 0:
                        try:
                            age = _t.time() - os.path.getmtime(status_path)
                        except OSError:
                            age = 0
                        if age > stale:
                            logger.warning("session %s: LOCKED unchanged for %.0f s; taking it over", session_id, age)
                            locked = False
                    if not locked:
                        os.makedirs(os.path.dirname(status_path), exist_ok=True)
                        dmu.save_yaml_file({"status": "LOCKED", "message": "", "response": "", "error": "",
                                            "message_code": "", "message_params": {}}, status_path)
                        return True
                finally:
                    if _fcntl is not None:
                        _fcntl.flock(fh.fileno(), _fcntl.LOCK_UN)
        if _t.monotonic() >= deadline:
            return False
        _t.sleep(poll_sec)


# Issue a new session ID: "<YYYYmmdd_HHMMSS>_<random>".
# The old numbered suffix never incremented (it always came out "_0"), so two
# sessions opened in the same second — two users pressing New Chat, overlapping
# API calls without a session_id — shared one ID and one history. A random
# suffix is unique across threads, processes and containers without scanning
# every session folder on each call. IDs already saved ("..._0") still load.
def set_new_session_id():
    import uuid
    return datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:12]


# Centralized error log for backend errors (background jobs, dispatchers, etc.)
# that are not necessarily tied to a single session. File: <USER_FOLDER>_bg_errors.log.
#
# Size-bounded rotation:
#   - When the active file exceeds BG_ERRORS_MAX_BYTES (default 2 MB), it is
#     rotated to _bg_errors.log.YYYYMMDDHHMMSS and a fresh file is started.
#   - At most BG_ERRORS_BACKUPS rotated files are kept (default 5).
#   - Both knobs are overridable via system.env:
#       BG_ERRORS_MAX_BYTES=<int bytes>
#       BG_ERRORS_BACKUPS=<int>
def _bg_errors_rotate_if_needed(log_path):
    try:
        max_bytes = int(os.getenv("BG_ERRORS_MAX_BYTES") or 2_000_000)
    except (TypeError, ValueError):
        max_bytes = 2_000_000
    try:
        backups = int(os.getenv("BG_ERRORS_BACKUPS") or 5)
    except (TypeError, ValueError):
        backups = 5
    try:
        if os.path.getsize(log_path) < max_bytes:
            return
    except OSError:
        return
    # Use microsecond precision so multiple rotations within the same second
    # do not overwrite each other.
    rotated = log_path + "." + datetime.now().strftime("%Y%m%d%H%M%S%f")
    try:
        os.replace(log_path, rotated)
    except OSError:
        return
    # Trim oldest rotated backups beyond the retention count.
    try:
        prefix = os.path.basename(log_path) + "."
        dir_ = os.path.dirname(log_path) or "."
        olds = sorted(
            [os.path.join(dir_, n) for n in os.listdir(dir_) if n.startswith(prefix)],
            key=lambda p: os.path.getmtime(p),
        )
        # Keep the newest `backups`; remove the rest.
        for p in olds[: max(0, len(olds) - backups)]:
            try:
                os.remove(p)
            except OSError:
                pass
    except OSError:
        pass


def save_global_error_log(exc, context=None):
    import traceback as _tb
    os.makedirs(user_folder_path, exist_ok=True)
    log_path = str(Path(user_folder_path) / "_bg_errors.log")
    # Rotate before append so a single large traceback can't push us far past the cap.
    _bg_errors_rotate_if_needed(log_path)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
    lines = ["=" * 72, f"[{ts}] (global)"]
    if isinstance(context, dict) and context:
        for k, v in context.items():
            lines.append(f"  {k}: {v}")
    if isinstance(exc, BaseException):
        lines.append(f"  exception: {type(exc).__name__}: {exc}")
        tb_text = "".join(_tb.format_exception(type(exc), exc, exc.__traceback__))
        lines.append(tb_text.rstrip())
    else:
        lines.append(f"  error: {exc}")
    body = "\n".join(lines) + "\n"
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(body)
    except Exception:
        pass
    return log_path


# Session class
class DigiMSession:
    def __init__(self, session_id="", session_name="", base_path=""):
        self.session_id = session_id if session_id else set_new_session_id()
        self.session_name = session_name if session_name else get_session_name(self.session_id)
        if base_path:
            _session_base = Path(base_path)
        else:
            _session_base = Path(user_folder_path) / (session_folder_prefix + self.session_id)
        self.session_folder_path = str(_session_base) + "/"
        self.session_vec_folder_path = str(_session_base / "vecs") + "/"
        self.session_file_path = str(_session_base / session_file_name)
        self.session_status_path = str(_session_base / session_status_file_name)
        self.session_contents_folder_path = str(_session_base / session_contents_folder) + "/"
        self.session_analytics_folder_path = str(_session_base / session_analytics_folder) + "/"
        self.set_history()

    # Keep the in-memory view in step with a write. Callers already hold the
    # freshly loaded dict, so this only rebuilds the derived views.
    def _refresh_history_cache(self, chat_history_dict):
        self.chat_history_dict = chat_history_dict
        self.chat_history_active_dict = self.get_history_active()
        self.chat_history_active_omit_dict = self.get_history_active_omit()

    # Reload chat history
    def set_history(self):
        self.chat_history_dict = self.get_history()
        self.chat_history_active_dict = self.get_history_active()
        self.chat_history_active_omit_dict = self.get_history_active_omit()

    # Truncate chat history up to the given seq / sub_seq
    def extract_history_by_keys(self, chat_history_dict, seq_str="", sub_seq_str=""):
        trimmed_dict = {}
        if seq_str:
            for key, sub_dict in chat_history_dict.items():
                if key < seq_str:
                    trimmed_dict[key] = sub_dict
                elif key == seq_str:
                    if sub_seq_str:
                        trimmed_dict[key] = {sub_key: sub_dict[sub_key] for sub_key in sub_dict if sub_key <= sub_seq_str}
                    else:
                        trimmed_dict[key] = sub_dict
            return trimmed_dict
        else:
            return chat_history_dict

    # Get the session status
    def get_status(self):
        status_dict = {}
        status_dict = dmu.read_yaml_file(self.session_status_path)
        if "status" in status_dict:
            status = status_dict["status"]
        else:
            status = "UNLOCKED"
        return status

    # Get the session active state
    def get_active_session(self):
        active_flg = get_active_session(self.session_id)
        return active_flg

    # Get the session user_dialog save state
    def get_user_dialog_session(self):
        user_dialog_status = get_user_dialog_session(self.session_id)
        return user_dialog_status

    # Get the entire chat history
    def get_history(self):
        chat_history_dict = {}
        chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
        return chat_history_dict

    # Get the active chat history
    def get_history_active(self):
        chat_history_active_dict = {}
        if self.chat_history_dict:
            chat_history_active_dict = {k: v for k, v in self.chat_history_dict.items() if "SETTING" in v and v["SETTING"].get("FLG") == "Y"}
        return chat_history_active_dict

    # Get the min/max sub_seq dict data
    def get_history_active_omit(self):
        chat_history_active_omit_dict = {}
        if self.chat_history_active_dict:
            for key, sub_dict in self.chat_history_active_dict.items():
                sub_seqs = sorted((int(k) for k in sub_dict if k != "SETTING"))
                # A turn can hold only its SETTING (a run that saved nothing);
                # there is no question or answer to collapse.
                if not sub_seqs:
                    continue
                # BEFORE/AFTER SKILLs occupy their own sub_seq around the
                # chain steps, so the lowest/highest entry of a turn can be a
                # SKILL rather than the conversation itself. The collapsed
                # view must still show the user's question and the agent's
                # answer, so pick min/max among the non-SKILL entries and only
                # fall back to the raw range if a turn has nothing else.
                _conv_seqs = [
                    n for n in sub_seqs
                    if ((sub_dict.get(str(n)) or {}).get("setting") or {}).get("type") != "SKILL"
                ] or sub_seqs
                # Get the min and max sub keys
                min_subseq = str(_conv_seqs[0])
                max_subseq = str(_conv_seqs[-1])
                chat_history_active_omit_dict[key] = {}
                chat_history_active_omit_dict[key]["1"] = {}
                chat_history_active_omit_dict[key]["1"]["setting"] = sub_dict[str(min_subseq)]["setting"]
                # The collapsed turn is always keyed "1", but the raw history can
                # hold a SKILL / PUSH / TOOL_PICK entry at that sub_seq, so anything
                # re-reading the raw turn (get_detail_info) needs the real coordinate:
                # the first entry that ran the chain, else the earliest one.
                _detail_subseq = next(
                    (str(n) for n in _conv_seqs
                     if "engine" in ((sub_dict.get(str(n)) or {}).get("setting") or {})),
                    str(min_subseq))
                chat_history_active_omit_dict[key]["1"]["_src_sub_seq"] = _detail_subseq
                # The answer, digest, log and feedback shown for a collapsed turn
                # all come from its last entry, so writes triggered from that view
                # (feedback) have to land there rather than on the collapsed key.
                chat_history_active_omit_dict[key]["1"]["_src_sub_seq_last"] = str(max_subseq)
                if "prompt" in sub_dict[str(max_subseq)]:
                    chat_history_active_omit_dict[key]["1"]["prompt"] = sub_dict[str(min_subseq)]["prompt"]
                # Collect images from both max_subseq and intermediate sub_seqs (when IMAGEGEN is mid-chain)
                _merged_images = {}
                for _ss in sub_seqs:
                    _ss_block = sub_dict.get(str(_ss), {})
                    if "image" in _ss_block and isinstance(_ss_block["image"], dict):
                        for _img_k, _img_v in _ss_block["image"].items():
                            _merged_images[f"{_ss}_{_img_k}"] = _img_v
                if _merged_images:
                    chat_history_active_omit_dict[key]["1"]["image"] = _merged_images
                if "response" in sub_dict[str(max_subseq)]:
                    chat_history_active_omit_dict[key]["1"]["response"] = sub_dict[str(max_subseq)]["response"]
                if "digest" in sub_dict[str(max_subseq)]:
                    chat_history_active_omit_dict[key]["1"]["digest"] = sub_dict[str(max_subseq)]["digest"]
                if "log" in sub_dict[str(max_subseq)]:
                    chat_history_active_omit_dict[key]["1"]["log"] = sub_dict[str(max_subseq)]["log"]
                if "feedback" in sub_dict[str(max_subseq)]:
                    chat_history_active_omit_dict[key]["1"]["feedback"] = sub_dict[str(max_subseq)]["feedback"]
                # Analytics is stamped onto the entry the run was started from,
                # which is normally the last one but not always, so the collapsed
                # turn surfaces the most recent entry that actually carries it.
                _analytics_sub = next((str(n) for n in reversed(sub_seqs)
                                       if "analytics" in (sub_dict.get(str(n)) or {})), "")
                if _analytics_sub:
                    chat_history_active_omit_dict[key]["1"]["analytics"] = sub_dict[_analytics_sub]["analytics"]
        return chat_history_active_omit_dict

    # Get the digest just before the given seq
    def get_history_digest(self, seq="", sub_seq=""):
        """Return the (seq, sub_seq, digest_dict) of the most recent
        non-logically-deleted turn that still carries a `digest` field,
        strictly BEFORE the (seq, sub_seq) coordinate the caller supplied.

        Two changes vs the older look-up:
          * `chat_history_active_dict` (returned by `get_history_active`)
            already excludes turns whose `active` flag is "N". We no longer
            KeyError when `seq-1` was deleted — we simply skip it and
            walk further back.
          * If no digest exists in `seq-1` (deleted or never generated),
            we keep walking back through seq-2, seq-3, ... until we hit
            an active turn with a digest or run out of history. This is
            what makes "logically-delete the bad turns → next turn picks
            up an older good digest" actually work end-to-end."""
        chat_history_active_dict = self.get_history_active()
        set_seq = ""
        set_sub_seq = ""
        chat_history_digest_dict = {}
        if not chat_history_active_dict:
            return set_seq, set_sub_seq, chat_history_digest_dict
        try:
            _seq_i = int(seq)
            _sub_i = int(sub_seq)
        except (TypeError, ValueError):
            return set_seq, set_sub_seq, chat_history_digest_dict

        # Same-seq lookback: prefer an earlier sub_seq of the same seq.
        if _sub_i > 1 and str(_seq_i) in chat_history_active_dict:
            _bucket = chat_history_active_dict[str(_seq_i)]
            sub_seq_candidates = [
                k for k, v in _bucket.items()
                if k < sub_seq and isinstance(v, dict) and "digest" in v
            ]
            if sub_seq_candidates:
                set_seq = str(_seq_i)
                set_sub_seq = max(sub_seq_candidates, key=int)
                chat_history_digest_dict = _bucket[set_sub_seq]["digest"]
                return set_seq, set_sub_seq, chat_history_digest_dict

        # Cross-seq walk-back: search seq-1, seq-2, ... down to 1, taking
        # the highest sub_seq that has a digest inside each candidate seq.
        for _cand in range(_seq_i - 1, 0, -1):
            _bucket = chat_history_active_dict.get(str(_cand))
            if not isinstance(_bucket, dict):
                continue  # deleted (active=N) or gap in numbering
            sub_seq_candidates = [
                k for k, v in _bucket.items()
                if isinstance(v, dict) and "digest" in v
            ]
            if sub_seq_candidates:
                set_seq = str(_cand)
                set_sub_seq = max(sub_seq_candidates, key=int)
                chat_history_digest_dict = _bucket[set_sub_seq]["digest"]
                return set_seq, set_sub_seq, chat_history_digest_dict
        return set_seq, set_sub_seq, chat_history_digest_dict

    # Get the latest agent
    def get_history_max_agent(self):
        chat_history_active_dict = self.get_history_active()
        max_seq = max(chat_history_active_dict.keys(), key=int)
        max_sub_seq = 0
        agent_file = ""
        agent_name = ""
        engine_name = ""
        sub_seq_candidates = [k for k, v in chat_history_active_dict[max_seq].items() if isinstance(v, dict) and "setting" in v]
        if sub_seq_candidates:
            max_sub_seq = max(sub_seq_candidates, key=int)
            agent_file = chat_history_active_dict[max_seq][max_sub_seq]["setting"]["agent_file"]
            agent_name = chat_history_active_dict[max_seq][max_sub_seq]["setting"]["name"]
            engine_name = chat_history_active_dict[max_seq][max_sub_seq]["setting"]["engine"]["NAME"]
        return agent_name+":"+engine_name

    # Get the latest digest
    def get_history_max_digest(self):
        chat_history_active_dict = self.get_history_active()
        max_seq = max(chat_history_active_dict.keys(), key=int)
        max_sub_seq = 0
        chat_history_max_digest_dict = {}
        sub_seq_candidates = [k for k, v in chat_history_active_dict[max_seq].items() if isinstance(v, dict) and "digest" in v]
        if sub_seq_candidates:
            max_sub_seq = max(sub_seq_candidates, key=int)
            chat_history_max_digest_dict = chat_history_active_dict[max_seq][max_sub_seq]["digest"]
        return max_seq, max_sub_seq, chat_history_max_digest_dict

    # Who produced a history row, as (agent_file, persona_id). persona_id is
    # None on rows written before personas existed.
    @staticmethod
    def _row_speaker(setting):
        import DigiM_Agent as _dma
        return (_dma.resolve_agent_file(setting.get("agent_file") or ""),
                setting.get("persona_id"))

    @classmethod
    def _is_own_row(cls, setting, speaker):
        agent_file, persona_id = cls._row_speaker(setting)
        me_file, me_persona = speaker["agent_file"], speaker.get("persona_id") or ""
        if agent_file != me_file:
            return False
        if persona_id is None and me_persona:
            return setting.get("name", "") == speaker.get("name", "")
        return (persona_id or "") == me_persona

    # Rows of one turn that take part in memory, in sub_seq order.
    # A chain's parallel personas are flagged memory_flg="N" automatically, not
    # by the user, so a caller that can attribute them gets them back.
    @staticmethod
    def _memory_rows(turn, with_personas):
        rows = []
        for k in sorted((k for k in turn if k != "SETTING"), key=int):
            v = turn[k]
            st = v.get("setting") or {}
            if st.get("memory_flg", "Y") == "N" and not (
                    with_personas and st.get("chain_role") == "persona"):
                continue
            rows.append((k, v))
        return rows

    def _memory_entry(self, seq, sub_seq, part, kind, role, text, query_vec, similarity, logic):
        vec_text, similarity_prompt = [], 0
        if similarity:
            vec_text = self.get_vec_file(seq, sub_seq, "query" if kind == "user" else
                                         ("response" if kind == "assistant" else kind))
            similarity_prompt = dmu.calculate_similarity_vec(query_vec, vec_text, logic)
        token = part["query"]["token"] if kind == "user" else part["token"]
        return {"seq": seq, "sub_seq": sub_seq, "type": kind, "role": role,
                "timestamp": part["timestamp"], "token": token,
                "similarity_prompt": similarity_prompt, "text": text, "vec_text": vec_text}

    # One turn as memory entries. With a speaker, only that speaker's own
    # answers keep role=assistant: an API feeds assistant messages back as the
    # model's OWN output, so another persona's answer sent that way is owned
    # and apologised for. Everyone else becomes a labelled user-role record.
    # Own answers carry no label — the model mimics one into its reply.
    def _memory_turn(self, seq, turn, speaker, memory_role, query_vec, similarity, logic):
        u_info = (turn.get("SETTING") or {}).get("user_info") or {}
        user_name = (u_info.get("NAME") or u_info.get("USER_ID") or "").strip() or "(unknown)"
        rows = self._memory_rows(turn, with_personas=speaker is not None)
        answers = [(k, v) for k, v in rows if v["response"]["role"] == "assistant"]
        has_persona = any((v.get("setting") or {}).get("chain_role") == "persona" for _, v in answers)
        multi = speaker is not None and (
            has_persona or len({self._row_speaker(v.get("setting") or {}) for _, v in answers}) > 1)

        def _user(k, v):
            text = v["prompt"]["query"]["text"] or ""
            if speaker is not None:
                quoted, question = dmu.split_prev_answers(text)
                if quoted:
                    text = f"[他の人の回答の引用 — ユーザー自身の発言ではない]\n{quoted}\n\n[User: {user_name}] {question}"
                    return self._memory_entry(seq, k, v["prompt"], "user", "user", text,
                                              query_vec, similarity, logic)
            return self._memory_entry(seq, k, v["prompt"], "user", "user",
                                      f"[User: {user_name}] {text}", query_vec, similarity, logic)

        def _answer(k, v):
            st = v.get("setting") or {}
            text = dmu.strip_display_only_sections(v["response"]["text"] or "")
            own = speaker is None or self._is_own_row(st, speaker)
            if not own:
                kind = "のまとめ" if has_persona and st.get("chain_role") != "persona" else "の発言"
                text = f"[{st.get('name') or 'AI'} {kind} — あなたの発言ではない]\n{text}"
            entry = self._memory_entry(seq, k, v["response"], "assistant",
                                       "assistant" if own else "user", text,
                                       query_vec, similarity, logic)
            # Dropped first when the turn does not fit: the summary covers it.
            entry["_droppable"] = not own and st.get("chain_role") == "persona"
            return entry

        want_user, want_answer = memory_role in ("both", "user"), memory_role in ("both", "assistant")
        entries = []
        if not multi:
            for k, v in rows:
                if want_user and v["prompt"]["role"] == "user":
                    entries.append(_user(k, v))
                if want_answer and v["response"]["role"] == "assistant":
                    entries.append(_answer(k, v))
            return entries

        # Later steps' prompts are assembled from the answers above them, so
        # only the first one is what the user actually said.
        first = next(((k, v) for k, v in rows if v["prompt"]["role"] == "user"), None)
        if want_user and first:
            entries.append(_user(*first))
        if want_answer:
            i = 0
            while i < len(answers):
                st = answers[i][1].get("setting") or {}
                block = [answers[i]]
                if st.get("chain_role") == "persona":
                    while i + len(block) < len(answers):
                        nx = answers[i + len(block)][1].get("setting") or {}
                        if nx.get("chain_role") != "persona" or nx.get("chain_index") != st.get("chain_index"):
                            break
                        block.append(answers[i + len(block)])
                i += len(block)
                # Parallel personas did not see each other, so own comes first.
                block.sort(key=lambda r: not self._is_own_row(r[1].get("setting") or {}, speaker))
                entries.extend(_answer(k, v) for k, v in block)
        return entries

    # System-prompt note naming whose words the history holds ("" when nobody
    # else has spoken in this session).
    def get_speaker_note(self, speaker, seq_limit="", sub_seq_limit=""):
        history = self.extract_history_by_keys(self.chat_history_active_dict, seq_limit, sub_seq_limit)
        own = others = False
        for turn in history.values():
            if (turn.get("SETTING") or {}).get("MEMORY_FLG", "Y") == "N":
                continue
            for _, v in self._memory_rows(turn, with_personas=True):
                if v["response"]["role"] != "assistant":
                    continue
                if self._is_own_row(v.get("setting") or {}, speaker):
                    own = True
                else:
                    others = True
        if not others:
            return ""
        me = speaker.get("name") or "AI"
        return (f"\n\n【この会話の参加者】\nあなたは「{me}」です。role=assistant の発言だけがあなた自身の過去の発言です。"
                + ("" if own else f"この会話で「{me}」が発言するのは今回が初めてです。"
                                  "自分の過去の発言があったかのように話さないでください。")
                + "他の人の発言に触れるときは、その人の名前を挙げてください。")

    # Neighbouring entries of one role go out as one message, so user and
    # assistant alternate for the engines that expect it.
    @staticmethod
    def merge_memory_messages(memories):
        merged = []
        for m in memories:
            if merged and merged[-1]["role"] == m["role"]:
                merged[-1]["text"] += "\n\n" + m["text"]
            else:
                merged.append({"role": m["role"], "text": m["text"]})
        return merged

    # Get conversation memory (truncated by token limit)
    # speaker: {"agent_file", "persona_id", "name"} of whoever is about to answer.
    # Without it every answer is taken as the caller's own.
    def get_memory(self, query_vec, model_name, tokenizer, memory_limit_tokens, memory_role="both", memory_priority="latest", memory_similarity=False, memory_similarity_logic="cosine", memory_digest="Y", seq_limit="", sub_seq_limit="", speaker=None):
        # Pick history items to inject into memory from the active chat history
        chat_history_active_dict = self.extract_history_by_keys(self.chat_history_active_dict, seq_limit, sub_seq_limit)
        if not chat_history_active_dict:
            return []

        def _ts(value):
            try:
                return datetime.strptime(value, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                return datetime.strptime(value[:19], "%Y-%m-%d %H:%M:%S")

        # The limit drops whole turns: dropping single messages could leave an
        # answer without its question.
        units = []

        # Get the latest digest
        if memory_digest == "Y":
            if seq_limit or sub_seq_limit:
                max_seq, max_sub_seq, digest = self.get_history_digest(seq_limit, sub_seq_limit)
            else:
                max_seq, max_sub_seq, digest = self.get_history_max_digest()
            if digest:
                role, text = digest["role"], digest["text"]
                if speaker is not None:
                    # Nobody's words: as an assistant message it read as the
                    # speaker's own conclusions.
                    role = "user"
                    text = "[ここまでの要約メモ — 誰の発言でもない]\n" + dmu.strip_digest_header(text)
                units.append([self._memory_entry(max_seq, max_sub_seq, digest, "digest", role, text,
                                                 query_vec, memory_similarity, memory_similarity_logic)])

        # Collect each turn (seq with MEMORY_FLG="N" or sub_seq with setting.memory_flg="N" is excluded from memory; display remains)
        for k, v in chat_history_active_dict.items():
            if (v.get("SETTING") or {}).get("MEMORY_FLG", "Y") == "N":
                continue
            entries = self._memory_turn(k, v, speaker, memory_role, query_vec,
                                        memory_similarity, memory_similarity_logic)
            if entries:
                units.append(entries)

        # Sort by priority
        if memory_priority == "latest":
            ordered = sorted(units, key=lambda u: _ts(u[-1]["timestamp"]), reverse=True)
        elif memory_priority == "oldest":
            ordered = sorted(units, key=lambda u: _ts(u[0]["timestamp"]))
        elif memory_similarity and memory_priority == "similar":
            ordered = sorted(units, key=lambda u: min(e["similarity_prompt"] for e in u))
        else:
            ordered = units

        # Build conversation memory while staying under the token limit
        total_tokens, selected = 0, []
        for unit in ordered:
            kept = unit
            tokens = sum(e["token"] for e in kept)
            if total_tokens + tokens > memory_limit_tokens:
                kept = [e for e in unit if not e.get("_droppable")]
                tokens = sum(e["token"] for e in kept)
                if len(kept) == len(unit) or total_tokens + tokens > memory_limit_tokens:
                    # A first turn too big for the limit would leave no
                    # conversation at all, so keep what fits, latest first.
                    if not any(e["type"] != "digest" for u in selected for e in u):
                        room, part = memory_limit_tokens - total_tokens, []
                        for e in reversed(unit):
                            if e["token"] <= room:
                                room -= e["token"]
                                part.insert(0, e)
                        if part:
                            selected.append(part)
                    break
            total_tokens += tokens
            selected.append(kept)

        # Finally, put the turns back in chronological order
        selected.sort(key=lambda u: _ts(u[0]["timestamp"]))
        return [{k: v for k, v in e.items() if k != "_droppable"} for u in selected for e in u]

    # Save vector data into the session folder
    # Query vectors exist only to place markers on the Analytics scatter, so
    # they are stored at half precision — the 2D projection is identical and
    # the files are half the size. Similarity-ranking vectors keep float32.
    VEC_DTYPE_BY_MODE = {"queries": "float16", "answer": "float16"}

    def save_vec_file(self, seq, sub_seq="1", mode="query", vec_text=[]):
        # Create the session folder if missing
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)

        # Create the vector-data folder if missing
        if not os.path.exists(self.session_vec_folder_path):
            os.makedirs(self.session_vec_folder_path, exist_ok=True)

        # Save vector data as .npy
        vec_file_name = seq+"-"+sub_seq+"_"+mode+".npy"
        dmu.save_vectext_to_npy(vec_text, str(Path(self.session_vec_folder_path) / vec_file_name),
                                dtype=self.VEC_DTYPE_BY_MODE.get(mode, "float32"))

        return vec_file_name

    # Load vector data from the session folder
    def get_vec_file(self, seq, sub_seq="1", mode="query"):
        vec_file_name = seq+"-"+sub_seq+"_"+mode+".npy"
        vec_text=[]
        vec_text = dmu.read_vectext_to_npy(str(Path(self.session_vec_folder_path) / vec_file_name))
        return vec_text

    # Save session metadata in one shot (a single YAML read/write)
    def save_session_metadata(self, **kwargs):
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)
        status_dict = dmu.read_yaml_file(self.session_status_path)
        if not status_dict:
            status_dict = {}
        status_dict.update(kwargs)
        # Clear error info when metadata is updated
        status_dict["error"] = ""
        dmu.save_yaml_file(status_dict, self.session_status_path)

    def _update_status_yaml(self, updates):
        """Update the specified keys while preserving existing data in status.yaml."""
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)
        status_dict = dmu.read_yaml_file(self.session_status_path)
        if not status_dict:
            status_dict = {}
        status_dict.update(updates)
        dmu.save_yaml_file(status_dict, self.session_status_path)

    # Set the session ID
    def save_session_id(self):
        self._update_status_yaml({"id": self.session_id})

    # Set the session name
    def save_session_name(self):
        self._update_status_yaml({"name": self.session_name})

    # Save the session service ID
    def save_service_id(self, service_id):
        self._update_status_yaml({"service_id": service_id})

    # Save the session user ID
    def save_user_id(self, user_id):
        self._update_status_yaml({"user_id": user_id})

    # ── Session Summary (user-defined session dossier, cf. sessionsummary) ──
    # Optional per-session structured document. Distinct from `memory_digest`
    # (which the LLM auto-generates for context compression) — the summary
    # follows a user-picked template and is updated deliberately after each
    # turn so the operator can watch key facts accumulate.
    #
    #   session_summary_enabled   : bool  — feature toggle for this session
    #   session_summary_template  : str   — Markdown skeleton (preset or edited)
    #   session_summary_content   : str   — current filled-in summary
    #   session_summary_updated_at: str   — ISO timestamp of last write
    def get_session_summary(self):
        """Return the tuple (enabled, template, content, updated_at). Any
        missing keys fall back to sensible defaults (False / '' / '' / '')."""
        status_dict = dmu.read_yaml_file(self.session_status_path) or {}
        return (
            bool(status_dict.get("session_summary_enabled", False)),
            str(status_dict.get("session_summary_template", "") or ""),
            str(status_dict.get("session_summary_content",  "") or ""),
            str(status_dict.get("session_summary_updated_at", "") or ""),
        )

    def save_session_summary_settings(self, enabled: bool, template: str):
        """Write the operator-controlled bits (feature toggle + template).
        Called from the WebUI's summary settings expander."""
        self._update_status_yaml({
            "session_summary_enabled":  bool(enabled),
            "session_summary_template": str(template or ""),
        })

    def save_session_summary_content(self, content: str):
        """Write the LLM-generated body + bump the updated_at timestamp.
        Called from the auto-update background task after each turn."""
        from datetime import datetime as _dt
        self._update_status_yaml({
            "session_summary_content":    str(content or ""),
            "session_summary_updated_at": _dt.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

    # Save the session service ID
    def save_agent_file(self, agent_file):
        self._update_status_yaml({"agent": agent_file})

    # Save the session last update date
    def save_last_update_date(self, last_update_date):
        self._update_status_yaml({"last_update_date": last_update_date})

    # Save the session status
    def save_status(self, status, error=""):
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)
        status_dict = {"status": status, "message": "", "response": "", "error": error,
                       "message_code": "", "message_params": {}}
        dmu.save_yaml_file(status_dict, self.session_status_path)
        # Mirror to errors.log under the session folder when an error is set,
        # so users can find the full context next to the session data.
        if error:
            try:
                self.save_error_log(error)
            except Exception:
                pass

    # Centralized error log for backend errors not tied to a specific session
    # (background tasks, job queue dispatch errors, etc.).
    # File: <USER_FOLDER>_bg_errors.log (append). Same row format as the per-session errors.log.

    # Append a backend error entry to <session>/errors.log with timestamp + context.
    # `exc` may be a string message or an exception object. When it's an exception,
    # the full traceback (when available) is captured.
    def save_error_log(self, exc, context=None):
        import traceback as _tb
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)
        log_path = str(Path(self.session_folder_path) / "errors.log")
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        lines = [
            "=" * 72,
            f"[{ts}] session_id={self.session_id} session_name={self.session_name}",
        ]
        if isinstance(context, dict) and context:
            for k, v in context.items():
                lines.append(f"  {k}: {v}")
        if isinstance(exc, BaseException):
            lines.append(f"  exception: {type(exc).__name__}: {exc}")
            tb_text = "".join(_tb.format_exception(type(exc), exc, exc.__traceback__))
            lines.append(tb_text.rstrip())
        else:
            lines.append(f"  error: {exc}")
        body = "\n".join(lines) + "\n"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(body)
        return log_path

    def get_status_error(self):
        status_dict = dmu.read_yaml_file(self.session_status_path)
        return status_dict.get("error", "")

    def save_status_message(self, message, response="", code="", params=None):
        # code / params (DigiM_Messages) let a front end word the step itself;
        # they are always written so a plain message clears the previous code.
        status_dict = {"status": "LOCKED", "message": message,
                       "message_code": code or "", "message_params": dict(params or {})}
        if response:
            status_dict["response"] = response
        dmu.save_yaml_file(status_dict, self.session_status_path)

    def get_status_message(self):
        status_dict = dmu.read_yaml_file(self.session_status_path)
        return status_dict.get("message", "")

    def get_status_response(self):
        status_dict = dmu.read_yaml_file(self.session_status_path)
        return status_dict.get("response", "")

    # Update the session active state
    def save_active_session(self, active_flg):
        self._update_status_yaml({"active": active_flg})

    # Update the session user_dialog save state
    def save_user_dialog_session(self, user_dialog_status):
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)
        status_dict = {"user_dialog": user_dialog_status}
        dmu.save_yaml_file(status_dict, self.session_status_path)

    # Get the DB Export status and lastSeq
    def get_db_export_info(self):
        status_dict = dmu.read_yaml_file(self.session_status_path)
        info = status_dict.get("db_export")
        if not isinstance(info, dict):
            return "", 0
        return info.get("status", ""), int(info.get("last_seq", 0))

    # Update the DB Export status to DONE
    def save_db_export_done(self, last_seq: int):
        dmu.save_yaml_file({"db_export": {"status": DB_EXPORT_DONE, "last_seq": last_seq}}, self.session_status_path)

    # Update the DB Export status to UNDO
    def save_db_export_undo(self, last_seq: int):
        dmu.save_yaml_file({"db_export": {"status": DB_EXPORT_UNDO, "last_seq": last_seq}}, self.session_status_path)

    # Save chat history in bulk (B-5)
    # sub_seq_data: {sub_seq_str: {key: dict, ...}, ...}
    # seq_setting_data: {key: dict, ...} -- saved at the SETTING level
    def save_history_batch(self, seq, sub_seq_data=None, seq_setting_data=None):
        with _get_file_lock(self.session_file_path):
            chat_history_dict = {}
            if not os.path.exists(self.session_folder_path):
                os.makedirs(self.session_folder_path, exist_ok=True)
            if _dmss.history_exists(self.session_id, self.session_folder_path):
                chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            if seq not in chat_history_dict:
                chat_history_dict[seq] = {}
                chat_history_dict[seq]["SETTING"] = {"FLG": "Y"}
            if seq_setting_data:
                for key, data in seq_setting_data.items():
                    chat_history_dict[seq]["SETTING"][key] = data
            if sub_seq_data:
                for sub_seq, entries in sub_seq_data.items():
                    if sub_seq not in chat_history_dict[seq]:
                        chat_history_dict[seq][sub_seq] = {}
                    for key, data in entries.items():
                        chat_history_dict[seq][sub_seq][key] = data
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            # Reset DB Export to UNDO when new conversation is saved
            export_status, last_exported_seq = self.get_db_export_info()
            if export_status == DB_EXPORT_DONE:
                self.save_db_export_undo(last_exported_seq)


    # Write a scheduler-pushed agent message into this session as its own turn.
    # `save_to_memory=False` uses the existing MEMORY_FLG="N" marker: the turn
    # still renders in the WebUI (otherwise the push would be invisible) but is
    # skipped when assembling conversation memory for later turns.
    def save_push_message(self, text, agent_file="", job_id="", job_name="",
                          owner_user_id="", save_to_memory=True, prompt_text=""):
        ts = str(datetime.now())
        seq = str(int(self.get_seq_history()) + 1)
        label = f"[Push] {job_name}" if job_name else "[Push]"
        # The WebUI shows prompt.query.input as the turn's input, so an
        # agent-composed message records the instruction the agent was given.
        # Only a fixed message, which had no agent input, falls back to the label.
        shown_prompt = prompt_text or label
        agent_name = ""
        try:
            import DigiM_Agent as _dma
            agent_name = _dma.get_agent_item(agent_file, "DISPLAY_NAME") or ""
        except Exception:
            pass

        sub_seq_data = {
            "1": {
                "setting": {
                    "response_service_info": {},
                    "response_user_info": {},
                    "session_name": self.session_name,
                    "situation": {},
                    "type": "PUSH",
                    "agent_file": agent_file,
                    "agent_name": agent_name or label,
                    "name": agent_name or label,
                    "job_id": job_id,
                    "job_name": job_name,
                    "memory_flg": "Y" if save_to_memory else "N",
                },
                "prompt": {
                    "role": "neither",
                    "timestamp": ts,
                    "text": shown_prompt,
                    "query": {"token": 0, "input": shown_prompt, "text": shown_prompt,
                              "contents": [], "situation": {}},
                },
                "response": {
                    "role": "assistant",
                    "timestamp": ts,
                    "token": 0,
                    "text": text,
                    "export_contents": [],
                },
            }
        }
        # `get_ids` falls back to the newest seq's SETTING when status.yaml has
        # no ids, and the WebUI session list filters on service_id + user_id.
        # Stamping the job owner here would therefore hide someone else's
        # session from them, so carry the session's own identity forward and
        # only fall back to the owner for a session that has none yet.
        _svc_id, _usr_id = get_ids(self.session_id)
        seq_setting_data = {
            "FLG": "Y",
            "MEMORY_FLG": "Y" if save_to_memory else "N",
            "PUSH": {"job_id": job_id, "job_name": job_name, "at": ts},
            "user_info": {"USER_ID": _usr_id or owner_user_id} if (_usr_id or owner_user_id) else {},
            "service_info": {"SERVICE_ID": _svc_id} if _svc_id else {},
        }
        self.save_history_batch(seq, sub_seq_data, seq_setting_data)
        return seq

    # Save chat history
    def save_history(self, seq, chat_dict_key, chat_dict, level="SEQ", sub_seq="1"):
        # Create the session folder if missing (mkdir is idempotent; OK outside the lock)
        if not os.path.exists(self.session_folder_path):
            os.makedirs(self.session_folder_path, exist_ok=True)

        with _get_file_lock(self.session_file_path):
            chat_history_dict = {}
            # Read the saved chat history
            if _dmss.history_exists(self.session_id, self.session_folder_path):
                chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)

            # If the seq is missing, set it together with FLG
            if seq not in chat_history_dict:
                chat_history_dict[seq] = {}
                chat_history_dict[seq]["SETTING"] = {}
                chat_history_dict[seq]["SETTING"]["FLG"] = "Y"

            # Append data to chat history
            if level == "SEQ":
                chat_history_dict[seq]["SETTING"][chat_dict_key] = chat_dict
            elif level == "SUB_SEQ":
                if sub_seq not in chat_history_dict[seq]:
                    chat_history_dict[seq][sub_seq] = {}
                chat_history_dict[seq][sub_seq][chat_dict_key] = chat_dict

            # Save chat history
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            # Reset DB Export to UNDO when new conversation is saved
            export_status, last_exported_seq = self.get_db_export_info()
            if export_status == DB_EXPORT_DONE:
                self.save_db_export_undo(last_exported_seq)

    # Change the session name
    def chg_session_name(self, new_session_name):
        self.session_name = new_session_name
        self.save_session_name()
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                return
            session_file_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            for seq_key, seq_val in session_file_dict.items():
                if not isinstance(seq_val, dict):
                    continue
                for sub_key, sub_val in seq_val.items():
                    if sub_key == "SETTING" or not isinstance(sub_val, dict):
                        continue
                    if "setting" in sub_val and isinstance(sub_val["setting"], dict):
                        sub_val["setting"]["session_name"] = new_session_name
            _dmss.save_history(self.session_id, session_file_dict, self.session_folder_path)

    # Get a sequence of chat history
    def get_seq_history(self):
        seq = 0
        if _dmss.history_exists(self.session_id, self.session_folder_path):
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            if chat_history_dict:
                seq = max(int(key) for key in chat_history_dict.keys())
        return seq

    # Change the status of a chat-history sequence
    def chg_seq_history(self, seq, value="N"):
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            chat_history_dict[seq]["SETTING"]["FLG"] = value
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            self._refresh_history_cache(chat_history_dict)

    # Change the memory-reference flag of a chat-history sequence
    # MEMORY_FLG="N": display remains but excluded from memory references (LLM context)
    def chg_seq_memory_flg(self, seq, value="Y"):
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            if seq in chat_history_dict and "SETTING" in chat_history_dict[seq]:
                chat_history_dict[seq]["SETTING"]["MEMORY_FLG"] = value
                _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
                self._refresh_history_cache(chat_history_dict)

    # Change the per-sub_seq memory-reference flag (Phase 6: for chain.PERSONAS)
    # sub_seq with setting.memory_flg = "N" still displays but is excluded from memory references
    def chg_subseq_memory_flg(self, seq, sub_seq, value="Y"):
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            if seq in chat_history_dict and sub_seq in chat_history_dict[seq]:
                if "setting" not in chat_history_dict[seq][sub_seq]:
                    chat_history_dict[seq][sub_seq]["setting"] = {}
                chat_history_dict[seq][sub_seq]["setting"]["memory_flg"] = value
                _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
                self._refresh_history_cache(chat_history_dict)

    # Add a key/value to the per-sub_seq setting (Phase 6: for assigning chain_index / chain_role etc.)
    def update_subseq_setting(self, seq, sub_seq, updates):
        if not isinstance(updates, dict) or not updates:
            return
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            if seq in chat_history_dict and sub_seq in chat_history_dict[seq]:
                if "setting" not in chat_history_dict[seq][sub_seq]:
                    chat_history_dict[seq][sub_seq]["setting"] = {}
                chat_history_dict[seq][sub_seq]["setting"].update(updates)
                _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
                self._refresh_history_cache(chat_history_dict)

    # Save feedback into chat history
    def set_feedback_history(self, seq, sub_seq, feedbacks={}):
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            chat_history_dict[seq][sub_seq]["feedback"] = feedbacks
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            self._refresh_history_cache(chat_history_dict)

    # Save analytics result into chat history
    def set_analytics_history(self, seq, sub_seq, analytics={}):
        import logging
        _logger = logging.getLogger(__name__)
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                _logger.warning(f"set_analytics_history: file not found {self.session_file_path}")
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            chat_history_dict[seq][sub_seq]["analytics"] = analytics
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            self._refresh_history_cache(chat_history_dict)
            _logger.info(f"set_analytics_history: seq={seq}, sub_seq={sub_seq} written to {self.session_file_path}")

    def set_response_text_history(self, seq, sub_seq, text, rewrite=None):
        """Replace a saved answer in place, for an AFTER SKILL that rewrites it.

        `rewrite` is appended to `response.rewrites` so the Detail tab can say
        which skill changed the text and show what it started from — without it
        a rewritten answer is indistinguishable from what the model produced.
        """
        import logging
        _logger = logging.getLogger(__name__)
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                _logger.warning(f"set_response_text_history: file not found {self.session_file_path}")
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            _entry = (chat_history_dict.get(str(seq)) or {}).get(str(sub_seq))
            if not isinstance(_entry, dict) or not isinstance(_entry.get("response"), dict):
                _logger.warning(f"set_response_text_history: no entry seq={seq}, sub_seq={sub_seq}")
                return
            _entry["response"]["text"] = text
            if rewrite:
                _entry["response"].setdefault("rewrites", []).append(rewrite)
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            self._refresh_history_cache(chat_history_dict)
            _logger.info(f"set_response_text_history: seq={seq}, sub_seq={sub_seq} "
                         f"len={len(text or '')}")

    def set_response_skills_history(self, seq, sub_seq, skills):
        """Record AFTER-SKILL results beside the answer, not inside it.

        APPEND results are displayed after the answer but kept out of
        `response.text` on purpose: that text is the answer of record, and it
        is what memory retrieval, the digest and the analytics read. A mood
        score or a translation appended into it would come back as the agent's
        own words on the next turn.
        """
        if not skills:
            return
        import logging
        _logger = logging.getLogger(__name__)
        with _get_file_lock(self.session_file_path):
            if not _dmss.history_exists(self.session_id, self.session_folder_path):
                _logger.warning(f"set_response_skills_history: file not found {self.session_file_path}")
                return
            chat_history_dict = _dmss.load_history(self.session_id, self.session_folder_path)
            _entry = (chat_history_dict.get(str(seq)) or {}).get(str(sub_seq))
            if not isinstance(_entry, dict) or not isinstance(_entry.get("response"), dict):
                _logger.warning(f"set_response_skills_history: no entry seq={seq}, sub_seq={sub_seq}")
                return
            _cur = _entry["response"].get("skills")
            _entry["response"]["skills"] = {**(_cur if isinstance(_cur, dict) else {}), **skills}
            _dmss.save_history(self.session_id, chat_history_dict, self.session_folder_path)
            self._refresh_history_cache(chat_history_dict)
            _logger.info(f"set_response_skills_history: seq={seq}, sub_seq={sub_seq} "
                         f"skills={sorted(skills)}")

    # Detail block for turns stored without an engine (SKILL / PUSH / TOOL):
    # they never ran the LLM chain, so the execution sections have nothing to
    # read and only the little the entry carries is shown.
    def _get_detail_info_no_engine(self, entry):
        _setting = entry.get("setting") or {}
        _prompt = entry.get("prompt") or {}
        _response = entry.get("response") or {}
        info = "\n[Execution info]\n"
        info += "Type: "+str(_setting.get("type", ""))+"\n"
        if _setting.get("name"):
            info += "Name: "+str(_setting["name"])+"\n"
        if _setting.get("skill_name"):
            info += "Skill: "+str(_setting["skill_name"])+"\n"
        if _setting.get("tool"):
            info += "Tool: "+str(_setting["tool"])+"\n"
        if _setting.get("job_name"):
            info += "Job: "+str(_setting["job_name"])+"\n"

        info += "\n[Execution result]\n"
        info += "Agent: "+str(_setting.get("agent_file", ""))+"\n"
        if _prompt.get("timestamp") and _response.get("timestamp"):
            info += "Response time: "+dmu.get_time_diff(_prompt["timestamp"], _response["timestamp"], format_str="%Y-%m-%d %H:%M:%S.%f")+"\n"
        if "token" in _prompt:
            info += "Prompt tokens: "+str(_prompt["token"])+"\n"
        if "token" in _response:
            info += "Response tokens: "+str(_response["token"])+"\n"
        return info

    # Get detailed info from chat history
    # Which SKILLs ran this turn. Three places hold part of the answer: the
    # per-phase selection recorded on the LLM entry (covers the flag skills,
    # which are never invoked and so log nothing), the CONTEXT logs on the same
    # entry, and the sibling sub_seq entries that BEFORE / AFTER skills write
    # for themselves. Turns saved before the selection was recorded still show
    @staticmethod
    def _skill_token_totals(entry):
        """(prompt, response) tokens the turn's SKILLs spent on their own LLM
        calls. Zero for a turn saved before skills reported them."""
        _p = _r = 0
        for _bucket in ((entry.get("prompt") or {}).get("skills"),
                        (entry.get("response") or {}).get("skills")):
            if not isinstance(_bucket, dict):
                continue
            for _cfg in _bucket.values():
                if isinstance(_cfg, dict):
                    _p += dmu.to_int(_cfg.get("prompt_token"))
                    _r += dmu.to_int(_cfg.get("response_token"))
        return _p, _r

    # whatever actually ran.
    def _get_detail_skills_section(self, turn_dict, entry):
        _prompt = entry.get("prompt") or {}
        _selected = _prompt.get("skills_selected") or {}
        _ctx_logs = _prompt.get("skills") or {}
        _ran = {}
        for _sub, _e in (turn_dict or {}).items():
            if _sub == "SETTING" or not isinstance(_e, dict):
                continue
            _st = _e.get("setting") or {}
            if _st.get("type") != "SKILL" or not _st.get("skill_name"):
                continue
            _ran[_st["skill_name"]] = {
                "phase": _st.get("phase") or "",
                "sub_seq": _sub,
                "chars": len(((_e.get("response") or {}).get("text")) or ""),
            }
        try:
            import DigiM_Agent as _dma_flags
            _flags = _dma_flags.FLAG_SKILLS
        except Exception:
            _flags = {}

        # AFTER skills leave no sub_seq, so their only trace is what they
        # recorded on the response: `skills` for every run, `rewrites` for the
        # REPLACE group that edited the answer.
        _resp = entry.get("response") or {}
        _resp_logs = _resp.get("skills") if isinstance(_resp.get("skills"), dict) else {}
        _rewritten = {}
        for _rw in (_resp.get("rewrites") or []):
            if not isinstance(_rw, dict):
                continue
            for _n in (_rw.get("skills") or ([_rw["skill"]] if _rw.get("skill") else [])):
                _rewritten[_n] = _rw

        def _tokens(cfg):
            _t = (cfg or {}).get("prompt_token", 0) + (cfg or {}).get("response_token", 0)
            return f" {_t} tok" if _t else ""

        def _line(name, phase):
            if name in _flags:
                # "FLAGS" is the selection bucket, not a phase — report the
                # phase the flag actually belongs to.
                _fp = _flags[name].get("PHASE") or phase
                return f"- {name} ({_fp}, flag) -> {_flags[name].get('EXEC_KEY', 'on')}"
            if name in _ctx_logs:
                _c = _ctx_logs[name]
                _ph = _c.get("phase") or phase
                _mg = _c.get("merge") or ("CONTEXT" if _ph == "CONTEXT" else "")
                return (f"- {name} ({'BEFORE' if _ph == 'CONTEXT' else _ph}"
                        f"{'/' + _mg if _mg else ''}, as_reference={_c.get('as_reference')})"
                        f" {len(_c.get('raw') or '')} chars{_tokens(_c)}")
            if name in _resp_logs:
                _c = _resp_logs[name]
                _mg = _c.get("merge") or "APPEND"
                if _mg == "REPLACE":
                    _rw = _rewritten.get(name) or {}
                    _was = _c.get("chars_in") or len(_rw.get("original") or "")
                    _now = _c.get("chars_out") or _rw.get("chars") or 0
                    _app = "" if _c.get("applied", True) else ", skipped"
                    return (f"- {name} (AFTER/REPLACE{_app}) {_was} -> {_now}"
                            f" chars{_tokens(_c)}")
                return (f"- {name} (AFTER/{_mg}) {len(_c.get('text') or '')}"
                        f" chars{_tokens(_c)}")
            if name in _rewritten:
                _rw = _rewritten[name]
                return (f"- {name} (AFTER/REPLACE) {len(_rw.get('original') or '')}"
                        f" -> {_rw.get('chars', 0)} chars")
            if name in _ran:
                # Turns saved while BEFORE / AFTER skills still wrote their own
                # sub_seq. Kept so old sessions still explain themselves.
                _r = _ran[name]
                return (f"- {name} ({_r['phase'] or phase}, sub_seq {_r['sub_seq']})"
                        f" {_r['chars']} chars")
            return f"- {name} ({phase}) selected, no output recorded"

        lines = []
        seen = set()
        for _phase in ("BEFORE", "CONTEXT", "AFTER", "FLAGS"):
            for _name in (_selected.get(_phase) or []):
                if _name in seen:
                    continue
                seen.add(_name)
                lines.append(_line(_name, "BEFORE" if _phase == "CONTEXT" else _phase))
        for _name in list(_ctx_logs) + list(_resp_logs) + list(_ran) + list(_rewritten):
            if _name not in seen:
                seen.add(_name)
                lines.append(_line(_name, (_ran.get(_name) or {}).get("phase") or "BEFORE"))
        if not lines:
            return ""
        return "\n[Skills]\n" + "\n".join(lines) + "\n"

    def get_detail_info(self, seq, sub_seq="1"):
        chat_detail_info = ""
        # The chat screen calls this for every visible turn on every rerun, so a
        # store round-trip per call dominates the page load. Serve the history
        # already in hand; writers refresh it via _refresh_history_cache.
        _cached = ((self.chat_history_dict or {}).get(seq) or {}).get(sub_seq)
        if _cached is not None or _dmss.history_exists(self.session_id, self.session_folder_path):
            chat_history_dict = (self.chat_history_dict if _cached is not None
                                 else _dmss.load_history(self.session_id, self.session_folder_path))
            chat_history_dict_seq = (chat_history_dict.get(seq) or {}).get(sub_seq)
            if not chat_history_dict_seq:
                return f"(no history entry for seq {seq} / sub_seq {sub_seq})\n"
            if "engine" not in (chat_history_dict_seq.get("setting") or {}):
                return self._get_detail_info_no_engine(chat_history_dict_seq)

            chat_detail_info += "\n[Execution info]\n"
            chat_detail_info += "Function: "+chat_history_dict_seq["setting"]["engine"]["FUNC_NAME"]+"\n"
            chat_detail_info += "Prompt template: "+chat_history_dict_seq["prompt"]["prompt_template"]["setting"]+"\n"
            chat_detail_info += "RAG data: "
            for rag_set_dict in chat_history_dict_seq["prompt"]["knowledge_rag"]["setting"]:
                chat_detail_info += str(rag_set_dict["DATA"])
            chat_detail_info += "\n"

            chat_detail_info += "\n[Execution result]\n"
            chat_detail_info += "Agent: "+chat_history_dict_seq["setting"]["agent_file"]+"\n"
            chat_detail_info += "Model: "+chat_history_dict_seq["setting"]["engine"]["MODEL"]+"("+str(chat_history_dict_seq["setting"]["engine"]["PARAMETER"])+")\n"
            chat_detail_info += "Response time: "+dmu.get_time_diff(chat_history_dict_seq["prompt"]["timestamp"], chat_history_dict_seq["response"]["timestamp"], format_str="%Y-%m-%d %H:%M:%S.%f")+"\n"
            chat_detail_info += "Prompt tokens: "+str(chat_history_dict_seq["prompt"]["token"])+"\n"
            chat_detail_info += "Response tokens: "+str(chat_history_dict_seq["response"]["token"])+"\n"
            # A SKILL calls its own support agent, so its tokens are spent on
            # this turn without appearing in either count above. Reported as a
            # separate line rather than folded in, because `response.token` is
            # the memory budget for this entry's text.
            _sk_p, _sk_r = self._skill_token_totals(chat_history_dict_seq)
            if _sk_p or _sk_r:
                chat_detail_info += (f"Skill tokens: {_sk_p} prompt / {_sk_r} response\n")
                chat_detail_info += (
                    "Turn total tokens: "
                    f"{dmu.to_int(chat_history_dict_seq['prompt']['token']) + _sk_p} prompt / "
                    f"{dmu.to_int(chat_history_dict_seq['response']['token']) + _sk_r} response\n")

            if "log" in chat_history_dict_seq:
                chat_detail_info += "\n[Execution history]\n"
                chat_detail_info += chat_history_dict_seq["log"]["timestamp_log"]

            if "digest" in chat_history_dict_seq:
                chat_detail_info += "\n[Conversation digest]\n"
                chat_detail_info += "Agent: "+chat_history_dict_seq["digest"]["agent_file"]+"\n"
                if "model" in chat_history_dict_seq["digest"]:
                    chat_detail_info += "Model: "+chat_history_dict_seq["digest"]["model"]+"\n"
                if "timestamp_start" in chat_history_dict_seq["digest"] and "timestamp" in chat_history_dict_seq["digest"]:
                    chat_detail_info += "Duration: "+dmu.get_time_diff(chat_history_dict_seq["digest"]["timestamp_start"], chat_history_dict_seq["digest"]["timestamp"], format_str="%Y-%m-%d %H:%M:%S.%f")+"\n"
                chat_detail_info += "Response tokens: "+str(chat_history_dict_seq["digest"]["token"])+"\n"
                chat_detail_info += chat_history_dict_seq["digest"]["text"]+"\n"

            chat_detail_info += "\n[Memory]\n"
            for memory_set_dict in chat_history_dict_seq["response"]["reference"]["memory"]:
                chat_detail_info += memory_set_dict["log"]

            if "thinking" in chat_history_dict_seq["prompt"] and chat_history_dict_seq["prompt"]["thinking"]:
                thinking = chat_history_dict_seq["prompt"]["thinking"]
                chat_detail_info += "\n【Thinking】\n"
                if "agent_file" in thinking:
                    chat_detail_info += "Agent: "+thinking["agent_file"]+"\n"
                if "model" in thinking:
                    chat_detail_info += "Model: "+thinking["model"]+"\n"
                if "duration_sec" in thinking:
                    chat_detail_info += "Duration: "+str(thinking["duration_sec"])+"s\n"
                if "prompt_token" in thinking:
                    chat_detail_info += "Prompt tokens: "+str(thinking["prompt_token"])+"\n"
                if "response_token" in thinking:
                    chat_detail_info += "Response tokens: "+str(thinking["response_token"])+"\n"
                if "reasoning" in thinking:
                    chat_detail_info += "Reasoning: "+thinking["reasoning"]+"\n"
                if "result" in thinking:
                    chat_detail_info += "Decision: "+str(thinking["result"])+"\n"

            _skills_block = self._get_detail_skills_section(
                chat_history_dict.get(seq) or {}, chat_history_dict_seq)
            if _skills_block:
                chat_detail_info += _skills_block

            chat_detail_info += "\n[RAG search query]\n"
            if chat_history_dict_seq["prompt"]["RAG_query_genetor"]:
                rag_qg = chat_history_dict_seq["prompt"]["RAG_query_genetor"]
                if rag_qg.get("rag_query_hint"):
                    chat_detail_info += "Thinking hint: "+rag_qg["rag_query_hint"]+"\n"
                if rag_qg.get("selection_mode"):
                    _n_fixed = len(rag_qg.get("fixed") or [])
                    chat_detail_info += ("Selection: "+str(rag_qg["selection_mode"])
                                         +" (max "+str(rag_qg.get("max_calls", "-"))
                                         +(" random + "+str(_n_fixed)+" fixed" if _n_fixed else "")+")\n")
                # Several generator agents can run per turn, each producing its
                # own query variation. `generators` holds them all; the flat
                # fields mirror only the first one, so iterate the list when
                # present and fall back for pre-multi-generator history.
                _gens = rag_qg.get("generators") or [rag_qg]
                chat_detail_info += "Generators: "+str(len(_gens))+"\n"
                for _i, _g in enumerate(_gens, 1):
                    chat_detail_info += "\n--- Query "+str(_i)+"/"+str(len(_gens))+" ---\n"
                    chat_detail_info += ("Agent: "+str(_g.get("agent_file", ""))
                                         +(" (fixed)" if _g.get("role") == "fixed" else "")+"\n")
                    if _g.get("context_rag_name"):
                        chat_detail_info += "Added to context as: "+str(_g["context_rag_name"])+"\n"
                    chat_detail_info += "Model: "+str(_g.get("model", ""))+"\n"
                    if "duration_sec" in _g:
                        chat_detail_info += "Duration: "+str(_g["duration_sec"])+"s\n"
                    chat_detail_info += "Prompt tokens: "+str(_g.get("prompt_token", 0))+"\n"
                    chat_detail_info += "Response tokens: "+str(_g.get("response_token", 0))+"\n"
                    if _g.get("error"):
                        chat_detail_info += "Error: "+str(_g["error"])+"\n"
                    chat_detail_info += str(_g.get("llm_response", ""))+"\n"

            chat_detail_info += "\n[Meta search]\n"
            if chat_history_dict_seq["prompt"]["meta_search"]:
                meta_date = chat_history_dict_seq["prompt"]["meta_search"]["date"]
                chat_detail_info += "[Date search]\n"
                chat_detail_info += "Agent: "+meta_date["agent_file"]+"\n"
                chat_detail_info += "Model: "+meta_date["model"]+"\n"
                if "duration_sec" in meta_date:
                    chat_detail_info += "Duration: "+str(meta_date["duration_sec"])+"s\n"
                chat_detail_info += "Prompt tokens: "+str(meta_date["prompt_token"])+"\n"
                chat_detail_info += "Response tokens: "+str(meta_date["response_token"])+"\n"
                chat_detail_info += "Conditions: "+str(meta_date["condition_list"])+"\n"
                chat_detail_info += meta_date["llm_response"]+"\n"

            # Display PageIndex selected pages
            page_index_refs = [r for r in chat_history_dict_seq["response"]["reference"]["knowledge_rag"] if "page_id" in r]
            if page_index_refs:
                chat_detail_info += "\n[PageIndex selected pages]\n"
                for ref in page_index_refs:
                    ref_dict = dmu.parse_log_template(ref)
                    page_id = ref_dict.get("page_id", "")
                    title = ref_dict.get("title", "")
                    category = ref_dict.get("category", "")
                    summary = ref_dict.get("summary", "")
                    chat_detail_info += f"[{page_id}] {title}（{category}）\n  {summary}\n"

            # [Seed for Graph] — per-RAG_NAME provenance of graph-search
            # seeds: the list of queries fed to entity linking, the raw
            # substring matches (mention → node name via aliases), and the
            # final unioned seed set. Only emitted when a Graph retriever
            # produced traces this turn.
            _gseed = ((chat_history_dict_seq["response"] or {}).get("reference") or {}).get("graph_seed_traces") or {}
            if _gseed:
                chat_detail_info += "\n[Seed for Graph]\n"
                for _rag_name, _info in _gseed.items():
                    chat_detail_info += f"■ {_rag_name}  (graph={_info.get('data_name','')})\n"
                    for _tr in (_info.get("seed_trace") or []):
                        _q = str(_tr.get("query", "")).replace("\n", " ")
                        _raw = _tr.get("matches_raw") or []
                        chat_detail_info += f"  Query: {_q}\n"
                        if _raw:
                            for _m in _raw:
                                _mention = _m.get("mention", "")
                                _mapped = _m.get("mapped_to_name", "")
                                if _mention == _mapped:
                                    chat_detail_info += f"    - {_mention}  (direct match)\n"
                                else:
                                    chat_detail_info += f"    - {_mention}  ->  {_mapped}  (dictionary mapping)\n"
                        else:
                            chat_detail_info += "    (none)\n"
                    _final = _info.get("final_seed_names") or []
                    chat_detail_info += (
                        f"  => Final seeds ({len(_final)}): "
                        + (", ".join(_final) if _final else "(none)") + "\n"
                    )

            # [Reference Knowledge Debug] — surfaces why the ##Reference
            # Knowledge section came out the way it did (or didn't). Reads
            # the diagnostic dict DigiM_Execute stamps into response.reference
            # when cite_knowledge is on.
            _ck_dbg = ((chat_history_dict_seq["response"] or {})
                       .get("reference") or {}).get("cite_knowledge_debug")
            if _ck_dbg:
                chat_detail_info += "\n[Reference Knowledge Debug]\n"
                chat_detail_info += (
                    f"cite_knowledge_on: {_ck_dbg.get('cite_knowledge_on')}\n"
                    f"manifest_size:     {_ck_dbg.get('manifest_size')}\n"
                    f"selector_agent:    {_ck_dbg.get('selector_agent', '')}\n"
                    f"selector_entries:  {_ck_dbg.get('selector_entries', 0)}\n"
                    f"fallback_used:     {_ck_dbg.get('fallback_used')}\n"
                    f"emitted_rows:      {_ck_dbg.get('emitted_rows')}\n"
                )
                if _ck_dbg.get("skip_reason"):
                    chat_detail_info += f"skip_reason:       {_ck_dbg['skip_reason']}\n"
                if _ck_dbg.get("response_tail_200"):
                    chat_detail_info += f"response_tail:     {_ck_dbg['response_tail_200']!r}\n"
                # Selector Picked lists only the entries that matched a manifest
                # row — unmatched entries (selector hallucinated an ID) are
                # dropped from the debug view AND from the visible
                # ## Reference Knowledge section by cite_knowledge.build_knowledge_section.
                _decl = [d for d in (_ck_dbg.get("llm_declared") or [])
                         if d.get("matched")]
                if _decl:
                    chat_detail_info += "Selector picked:\n"
                    for _d in _decl:
                        chat_detail_info += (
                            f"  - ({_d.get('rag','')}) {_d.get('title','') or _d.get('id','')} "
                            f"[id={_d.get('id','')}] — {_d.get('note','')}\n"
                        )
                _man = _ck_dbg.get("manifest") or []
                if _man:
                    chat_detail_info += f"Manifest ({len(_man)} chunks the selector could pick from):\n"
                    for _m in _man:
                        chat_detail_info += (
                            f"  - ({_m.get('rag','')}) {_m.get('title','')} "
                            f"[id={_m.get('id','')} "
                            f"sim_Q={_m.get('sim_q',0.0):.3f} "
                            f"sim_A={_m.get('sim_a',0.0):.3f} "
                            f"util={_m.get('util',0.0):.4f}]\n"
                        )

            chat_detail_info += "\n[RAG context]\n["
            for rag_set_dict in chat_history_dict_seq["response"]["reference"]["knowledge_rag"]:
                chat_detail_info += "{"+ rag_set_dict.replace("\n", "").replace("$", "＄") + "},\n"
            if chat_detail_info.endswith(",\n"):
                chat_detail_info = chat_detail_info[:-2] + "]"+"\n"

            chat_detail_info += "\n[Content context]\n"
            for content_dict in chat_history_dict_seq["prompt"]["query"]["contents"]:
                chat_detail_info += content_dict["context"]+"\n"

            chat_detail_info += "\n[Web search result]\n"
            if "web_search" in chat_history_dict_seq["prompt"]:
                web_dict = chat_history_dict_seq["prompt"]["web_search"]
                if web_dict:
                    if "engine" in web_dict:
                        chat_detail_info += "Search engine: "+web_dict["engine"]+"\n"
                    if "model" in web_dict:
                        chat_detail_info += "Model: "+web_dict["model"]+"\n"
                    if "duration_sec" in web_dict:
                        chat_detail_info += "Duration: "+str(web_dict["duration_sec"])+"s\n"
                    if "search_text" in web_dict:
                        chat_detail_info += "Search text: "+web_dict["search_text"]+"\n"
                    # A turn where the built-in search stood down for a
                    # WebSearch SKILL records only why, so neither the context
                    # nor the URL list is there to read.
                    if web_dict.get("skipped_reason"):
                        chat_detail_info += "Skipped: "+str(web_dict["skipped_reason"])+"\n"
                        _sk_by = web_dict.get("skipped_by") or []
                        if _sk_by:
                            chat_detail_info += "Skipped by: "+", ".join(
                                str(x) for x in _sk_by)+"\n"
                    if web_dict.get("web_context"):
                        chat_detail_info += str(web_dict["web_context"])+"\n"
                    _ws_urls = web_dict.get("urls") or []
                    if _ws_urls:
                        chat_detail_info += "Reference URLs:\n"
                        for url in _ws_urls:
                            url_title = url.get("title") or ""
                            url_date = url.get("date") or ""
                            url_link = url.get("url") or ""
                            chat_detail_info += f"{url_title}({url_date}){url_link}\n"

            # What AgentSearch brought back (KNOWLEDGE or a BOOK Thinking picked).
            # The [RAG context] line only names the call, so the text itself is
            # listed here, as the web search result is above.
            _ag_logs = chat_history_dict_seq.get("prompt", {}).get("agent_search") or []
            if _ag_logs:
                chat_detail_info += "\n[AgentSearch result]\n"
                for _ag in _ag_logs:
                    chat_detail_info += (f"RAG: {_ag.get('rag_name', '')} / Agent: {_ag.get('agent_name', '')}"
                                         f" ({_ag.get('agent_file', '')})\n")
                    if _ag.get("habit"):
                        chat_detail_info += "Habit: " + str(_ag["habit"]) + "\n"
                    if _ag.get("instruction"):
                        chat_detail_info += "Instruction: " + str(_ag["instruction"]) + "\n"
                    if _ag.get("timestamp"):
                        chat_detail_info += "Time: " + str(_ag["timestamp"]) + "\n"
                    chat_detail_info += "Query: " + str(_ag.get("query", "")).replace("$", "＄") + "\n"
                    _ag_p = _ag.get("personas") or []
                    if _ag_p:
                        chat_detail_info += (f"Personas: {len(_ag_p)} ("
                                             + ", ".join(str(x.get("persona_name", "?")) for x in _ag_p) + ")\n")
                    chat_detail_info += str(_ag.get("response", "")).replace("$", "＄").rstrip() + "\n\n"

            # Display user memory (injected context)
            _um_ctx = chat_history_dict_seq.get("prompt", {}).get("user_memory_context") or ""
            _um_used = chat_history_dict_seq.get("response", {}).get("reference", {}).get("user_memory") or []
            _um_meta = chat_history_dict_seq.get("prompt", {}).get("user_memory_meta") or {}
            _um_keywords = _um_meta.get("short_keywords") or []
            if _um_ctx or _um_used or _um_keywords:
                chat_detail_info += "\n[User memory]\n"
                if _um_used:
                    chat_detail_info += "Reference IDs: " + ", ".join(str(x) for x in _um_used) + "\n"
                if _um_keywords:
                    chat_detail_info += "Short search keywords: " + str(list(_um_keywords)) + "\n"
                if _um_ctx:
                    chat_detail_info += _um_ctx + "\n"

        return chat_detail_info

    # Save the content file
    def save_contents_file(self, from_file_path, content_file_name, keep_source=False):
        to_folder_path = self.session_contents_folder_path
        to_file_path = str(Path(to_folder_path) / content_file_name)
        # Create the content folder if missing
        if not os.path.exists(to_folder_path):
            os.makedirs(to_folder_path, exist_ok=True)
        if temp_move_flg == "Y":
            # keep_source: other answers of the same turn still read the upload
            # (multi-persona); the turn removes it once they are all done.
            if keep_source:
                shutil.copy2(from_file_path, to_file_path)
            else:
                dmu.copy_file(from_file_path, to_file_path)
