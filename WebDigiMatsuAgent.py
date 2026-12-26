import os
import re
import ast
import html
import json
import hmac
import hashlib
import datetime
import faulthandler
import signal
import time as _time
import logging as _logging

_perf_logger = _logging.getLogger("digim.perf")
# Temporary instrumentation. The app is usually launched with stdout and stderr
# to /dev/null, so a perf line on the root handler reaches nobody — own the
# file instead of relying on how the process was started.
if not _perf_logger.handlers:
    import os as _perf_os
    _perf_os.makedirs("logs", exist_ok=True)
    _perf_h = _logging.FileHandler("logs/perf.log")
    _perf_h.setFormatter(_logging.Formatter("%(asctime)s %(message)s"))
    _perf_logger.addHandler(_perf_h)
    _perf_logger.setLevel(_logging.INFO)
    _perf_logger.propagate = False

_perf_marks = []

def _perf_mark(label):
    """Record a checkpoint for the rerun currently being rendered."""
    _perf_marks.append((label, _time.perf_counter()))

_perf_acc = {}

def _perf_add(label, t0):
    _perf_acc[label] = _perf_acc.get(label, 0.0) + (_time.perf_counter() - t0)

def _perf_flush(note=""):
    if len(_perf_marks) < 2:
        _perf_marks.clear()
        return
    _t0 = _perf_marks[0][1]
    _segs = " ".join(
        f"{_perf_marks[_i][0]}=%.2fs" % (_perf_marks[_i][1] - _perf_marks[_i - 1][1])
        for _i in range(1, len(_perf_marks)))
    _acc = " ".join("%s=%.2fs" % (_k, _v) for _k, _v in sorted(_perf_acc.items()))
    _perf_logger.info("[perf] rerun total=%.2fs %s | %s | %s",
                       _perf_marks[-1][1] - _t0, _segs, _acc, note)
    _perf_marks.clear()
    _perf_acc.clear()

# A hung app has no stacks to show otherwise (a deadlock leaves every thread
# idle and the port unanswered), so allow `kill -USR1 <pid>` to dump every
# thread's Python stack to the log without killing the process.
faulthandler.enable()
try:
    faulthandler.register(signal.SIGUSR1)
except (AttributeError, ValueError, RuntimeError):
    pass
from datetime import datetime, timedelta, time as dt_time
from pathlib import Path
import pytz
from dotenv import load_dotenv

# Generate config.toml before importing Streamlit (configures upload size limit)
if os.path.exists("system.env"):
    load_dotenv("system.env", override=False)
_max_upload = os.getenv("WEB_MAX_UPLOAD_SIZE", "500")
os.makedirs(".streamlit", exist_ok=True)
# This runs on every rerun. Write only when the content changes: a rewritten
# config.toml makes a file-watching Streamlit reload its config, which can
# deadlock the server (the site stops answering).
_cfg_text = f"[server]\nmaxUploadSize = {_max_upload}\nmaxMessageSize = {_max_upload}\n"
try:
    with open(".streamlit/config.toml") as _cf:
        _cfg_same = _cf.read() == _cfg_text
except OSError:
    _cfg_same = False
if not _cfg_same:
    with open(".streamlit/config.toml", "w") as _cf:
        _cf.write(_cfg_text)

import streamlit as st
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Any, Dict
import extra_streamlit_components as stx

import DigiM_Execute as dme
import DigiM_Session as dms
import DigiM_Agent as dma
import DigiM_Context as dmc
import DigiM_Util as dmu
import DigiM_MstStore as dmms
import DigiM_Tool as dmt
import DigiM_Speech as dmsp
import DigiM_ToolRegistry as dmtr
import DigiM_GeneFeedback as dmgf
import DigiM_GeneUserDialog as dmgu
import DigiM_VAnalytics as dmva
import DigiM_DB_Export as dmdbe
import DigiM_HistoryArchive as dmha
import DigiM_PEReport as dmper
import DigiM_AgentPersona as dap
import DigiM_Scheduler as dmsch
import DigiM_Messages as dmmsg

# Start the background scheduler (follows SCHEDULES in setting.yaml; skips when only "off")
try:
    dmsch.start_all()
except Exception:
    pass
import DigiM_SupportEval as dmse
import DigiM_UrlFetch as dmuf

@dataclass(frozen=True)
class AppConfig:
    # setting.yaml
    session_folder_prefix: str
    agent_folder_path: str
    temp_folder_path: str
    mst_folder_path: str

    # system.env
    web_title: str
    timezone: str
    login_enable_flg: str | None
    user_mst_file: str | None
    user_dialog_auto_save_flg: str | None
    web_default_service: Dict[str, Any]
    web_default_user: Dict[str, Any]
    web_default_agent_file: str | None

@st.cache_resource(show_spinner=False)
def load_config() -> AppConfig:
    # system.env is essentially fixed; read it just once here
    if os.path.exists("system.env"):
        load_dotenv("system.env")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")

    return AppConfig(
        session_folder_prefix=system_setting_dict["SESSION_FOLDER_PREFIX"],
        agent_folder_path=system_setting_dict["AGENT_FOLDER"],
        temp_folder_path=system_setting_dict["TEMP_FOLDER"],
        mst_folder_path=system_setting_dict["MST_FOLDER"],

        web_title=os.getenv("WEB_TITLE") or "Digital Twin",
        timezone=os.getenv("TIMEZONE") or "Asia/Tokyo",
        login_enable_flg=os.getenv("LOGIN_ENABLE_FLG"),
        user_mst_file=os.getenv("USER_MST_FILE"),
        user_dialog_auto_save_flg=os.getenv("USER_DIALOG_AUTO_SAVE_FLG"),
        web_default_service=json.loads(os.getenv("WEB_DEFAULT_SERVICE") or "{}"),
        web_default_user=json.loads(os.getenv("WEB_DEFAULT_USER") or "{}"),
        web_default_agent_file=os.getenv("WEB_DEFAULT_AGENT_FILE"),
    )

# Cached settings
cfg = load_config()

# Load folder paths and other settings from setting.yaml
session_folder_prefix = cfg.session_folder_prefix
agent_folder_path = cfg.agent_folder_path
temp_folder_path = cfg.temp_folder_path
mst_folder_path = cfg.mst_folder_path

# Load system.env and set environment variables
if os.path.exists("system.env"):
    load_dotenv("system.env")
web_title = cfg.web_title
login_enable_flg = cfg.login_enable_flg
user_mst_file = cfg.user_mst_file
web_default_service = cfg.web_default_service
web_default_service_id = web_default_service["SERVICE_ID"]
web_default_user = cfg.web_default_user
web_default_user_id = web_default_user["USER_ID"]

if 'default_agent' not in st.session_state:
    default_agent_data = dmu.read_json_file(cfg.web_default_agent_file, agent_folder_path)
    st.session_state.default_agent = default_agent_data["DISPLAY_NAME"]
if 'service_id' not in st.session_state:
    st.session_state.service_id = web_default_service_id
if 'user_id' not in st.session_state:
    st.session_state.user_id = web_default_user_id
if 'user_admin_flg' not in st.session_state:
    # Default to NON-admin so the pre-login session_list can't accidentally
    # leak sessions across users. `set_login_user_to_session` promotes this
    # to "Y" only when the logged-in user's group actually includes Admin.
    st.session_state.user_admin_flg = "N"
if 'group_cd' not in st.session_state:
    st.session_state.group_cd = "All"
if 'allowed_rag_management' not in st.session_state:
    st.session_state.allowed_rag_management = True
if 'allowed_knowledge_explorer' not in st.session_state:
    st.session_state.allowed_knowledge_explorer = True
if 'allowed_user_memory_explorer' not in st.session_state:
    st.session_state.allowed_user_memory_explorer = False
if 'allowed_agent_performance_explorer' not in st.session_state:
    st.session_state.allowed_agent_performance_explorer = False
if 'allowed_evaluation' not in st.session_state:
    st.session_state.allowed_evaluation = False
if 'allowed_exec_setting' not in st.session_state:
    st.session_state.allowed_exec_setting = True   # legacy — no longer read
if 'allowed_rag_setting' not in st.session_state:
    st.session_state.allowed_rag_setting = True    # legacy — no longer read
if 'allowed_conversation_settings' not in st.session_state:
    st.session_state.allowed_conversation_settings = True
if 'allowed_feedback' not in st.session_state:
    st.session_state.allowed_feedback = True
if 'allowed_details' not in st.session_state:
    st.session_state.allowed_details = True
if 'allowed_analytics_knowledge' not in st.session_state:
    st.session_state.allowed_analytics_knowledge = True
if 'allowed_analytics_compare' not in st.session_state:
    st.session_state.allowed_analytics_compare = True
if 'allowed_web_search' not in st.session_state:
    st.session_state.allowed_web_search = True
if 'allowed_book' not in st.session_state:
    st.session_state.allowed_book = True
if 'allowed_download_md' not in st.session_state:
    st.session_state.allowed_download_md = True
if 'allowed_session_archive' not in st.session_state:
    st.session_state.allowed_session_archive = True
if 'allowed_web_api' not in st.session_state:
    st.session_state.allowed_web_api = True
if 'allowed_user_memory' not in st.session_state:
    st.session_state.allowed_user_memory = True
if 'allowed_support_eval' not in st.session_state:
    st.session_state.allowed_support_eval = True
if 'allowed_scheduler' not in st.session_state:
    st.session_state.allowed_scheduler = False
if 'allowed_master_maintenance' not in st.session_state:
    st.session_state.allowed_master_maintenance = False
if 'allowed_agent_maintenance' not in st.session_state:
    st.session_state.allowed_agent_maintenance = False
if 'eval_results_excel' not in st.session_state:
    st.session_state.eval_results_excel = None
if 'eval_summary' not in st.session_state:
    st.session_state.eval_summary = None
if 'last_archive_zip' not in st.session_state:
    st.session_state.last_archive_zip = None
if '_bg_task' not in st.session_state:
    st.session_state._bg_task = None  # {"type": "rag"|"knowledge"|"compare", "message": "..."}

# Check whether DB connection info is configured
_db_configured = all([
    os.getenv("POSTGRES_HOST"),
    os.getenv("POSTGRES_DB"),
    os.getenv("POSTGRES_USER"),
    os.getenv("POSTGRES_PASSWORD"),
])

# Time setup
tz = pytz.timezone(cfg.timezone)
now_time = datetime.now(tz)

# Streamlit settings
st.set_page_config(page_title=web_title, layout="wide")

# --- Cookie authentication ---
_COOKIE_NAME = "digim_auth"
_COOKIE_SECRET = os.getenv("COOKIE_SECRET", "digim_default_secret_key_2026")
_COOKIE_EXPIRY_DAYS = 7

def _get_cookie_manager():
    if "_cookie_manager" not in st.session_state:
        st.session_state._cookie_manager = stx.CookieManager()
    return st.session_state._cookie_manager

# Generate an HMAC token from user_id
def _make_auth_token(user_id: str) -> str:
    sig = hmac.new(_COOKIE_SECRET.encode(), user_id.encode(), hashlib.sha256).hexdigest()
    return f"{user_id}:{sig}"

# Verify the token and return user_id; None when invalid
def _verify_auth_token(token: str):
    if not token or ":" not in token:
        return None
    user_id, sig = token.rsplit(":", 1)
    expected = hmac.new(_COOKIE_SECRET.encode(), user_id.encode(), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected):
        return user_id
    return None

# Set the cookie on successful login
def _set_auth_cookie(cookie_manager, user_id: str):
    token = _make_auth_token(user_id)
    expires = datetime.now() + timedelta(days=_COOKIE_EXPIRY_DAYS)
    cookie_manager.set(_COOKIE_NAME, token, expires_at=expires)

# Delete the cookie on logout (overwrite with an expired value to avoid KeyError)
def _clear_auth_cookie(cookie_manager):
    try:
        expires = datetime.now() - timedelta(days=1)
        cookie_manager.set(_COOKIE_NAME, "", expires_at=expires)
    except Exception:
        # Safety fallback (KeyError etc. when not in the internal cache)
        try:
            cookie_manager.delete(_COOKIE_NAME)
        except Exception:
            pass

# User login (JSON / RDB switched by LOGIN_AUTH_METHOD; see DigiM_Auth.py for details)
import DigiM_Auth as dma_auth
import DigiM_Roles as dmroles


def load_user_master():
    return dma_auth.load_user_master()


# Hold logged-in user info
def save_user_master(users: dict):
    """Save the user master (PW accepts both plaintext and hash)."""
    dma_auth.save_user_master(users)

# Change password
def change_password(user_id: str, current_pw: str, new_pw: str) -> tuple[bool, str]:
    """Change the logged-in user's password. On success, save as a hash."""
    users = load_user_master()
    user_info = users.get(user_id)
    if not user_info:
        return False, "User not found."
    stored_pw = user_info.get("PW", "")
    if not dmu.verify_password(current_pw, stored_pw):
        return False, "Current password is incorrect."

    # Hash and save the new password (always store as a hash from the UI)
    users[user_id]["PW"] = dmu.hash_password(new_pw)
    save_user_master(users)
    return True, "Password changed."

# Set logged-in user info into the session state
def set_login_user_to_session(user_id: str, user_info: dict):
    # The user's roles (roles master) under their own Allowed / Defaults / Agent
    user_info = dmroles.apply(user_info)
    # Group accepts both string and list; normalized to a list internally
    raw_group = user_info.get("Group", "")
    if isinstance(raw_group, list):
        groups = [g for g in raw_group if g]
    elif raw_group:
        groups = [raw_group]
    else:
        groups = []

    st.session_state.login_user = {
        "USER_ID": user_id,
        "Name": user_info.get("Name", ""),
        "Group": groups,
        "Agent": user_info.get("Agent", ""),
        "Allowed": dma_auth.effective_allowed(user_info),
        "Defaults": user_info.get("Defaults", {})
    }
    st.session_state.user_id = user_id
    st.session_state.session_user_id = st.session_state.user_id
    st.session_state.user_admin_flg = "Y" if "Admin" in groups else "N"
    if groups:
        st.session_state.group_cd = groups
    if st.session_state.login_user["Agent"] == "DEFAULT":
        default_agent_data = dmu.read_json_file(cfg.web_default_agent_file, agent_folder_path)
        st.session_state.default_agent = default_agent_data["DISPLAY_NAME"]
    else:
        default_agent_data = dmu.read_json_file(st.session_state.login_user["Agent"], agent_folder_path)
        st.session_state.default_agent = default_agent_data["DISPLAY_NAME"]
    # Always applied: it holds every menu, so an Admin with no Allowed in the
    # master still gets them all.
    user_allowed_parameter(st.session_state.login_user["Allowed"])
    # Per-user session defaults (users.json → Defaults). Applied *after* the
    # general session_state init so a logged-in user's preferred toggles
    # override the app-wide defaults (which run on first render before login).
    user_default_parameter(st.session_state.login_user.get("Defaults", {}))
    # Agent-level defaults (agent.EXECUTION_DEFAULTS / agent.THINKING) take
    # precedence over the user's Defaults just applied. Execution defaults
    # run first so Thinking-related fields aren't silently overwritten by
    # a stale execution key.
    _reset_personality_override()
    _apply_agent_execution_defaults(default_agent_data)
    _apply_agent_thinking_defaults(default_agent_data)

# Login flow
def ensure_login():
    # If already logged in, do nothing
    if "login_user" in st.session_state and st.session_state.login_user:
        return

    # Cookie auth: restore from cookie even if session_state is lost
    cookie_manager = _get_cookie_manager()
    # If we just logged out, skip the cookie restore once so the rerender that fires
    # before the browser-side cookie deletion takes effect does not auto re-login
    if st.session_state.pop("_just_logged_out", False):
        auth_token = None
    else:
        auth_token = cookie_manager.get(_COOKIE_NAME)
    if auth_token:
        cookie_user_id = _verify_auth_token(auth_token)
        if cookie_user_id:
            try:
                users = load_user_master()
            except Exception:
                # Load failures during cookie restore are re-handled in the login form
                users = {}
            user_info = users.get(cookie_user_id)
            if user_info:
                set_login_user_to_session(cookie_user_id, user_info)
                refresh_session_states()
                # Force a fresh render pass so every widget (session list
                # buttons, agent picker, sidebar filters) sees a fully
                # populated session_state. Without this rerun the FIRST
                # render after cookie restore proceeds on the same pass
                # that just seeded session_state, and some downstream
                # widgets (notably the Chat sidebar's session name buttons)
                # read stale/empty values. Manual login already does this
                # explicitly further down; parity here.
                st.rerun()

    st.title(web_title)
    st.subheader("Login:")

    # Load the user master (LOGIN_AUTH_METHOD: JSON / RDB)
    try:
        users = load_user_master()
    except Exception as e:
        st.error(f"Failed to load the user master (LOGIN_AUTH_METHOD={dma_auth.get_method()}): {e}")
        st.stop()
    if not users:
        st.error(f"User master is empty (LOGIN_AUTH_METHOD={dma_auth.get_method()}). Please configure the master.")
        st.stop()

    tab_login, tab_change = st.tabs(["Login", "Change Password"])

    # Login form
    with tab_login:
        with st.form("login_form"):
            input_user_id = st.text_input("User ID")
            input_pw = st.text_input("Password", type="password")
            remember_me = st.checkbox("Keep me logged in", value=True)
            submitted = st.form_submit_button("Login")

        if submitted:
            user_info = users.get(input_user_id)
            stored_pw = (user_info or {}).get("PW", "")

            # PW accepts both plaintext and hash (DigiM_Util.verify_password decides)
            if user_info and dmu.verify_password(input_pw, stored_pw):
                # If login succeeded with the legacy plaintext PW, auto-migrate to a hash for next time
                if stored_pw and not (isinstance(stored_pw, str) and stored_pw.startswith(("$2a$", "$2b$", "$2y$"))):
                    try:
                        users[input_user_id]["PW"] = dmu.hash_password(input_pw)
                        save_user_master(users)
                    except Exception:
                        # Even if the migration fails, allow login to proceed
                        pass

                set_login_user_to_session(input_user_id, user_info)
                if remember_me:
                    _set_auth_cookie(cookie_manager, input_user_id)
                st.success("Logged in")
                refresh_session_states()
                st.rerun()
            else:
                st.error("User ID or password is incorrect")

    # --- Change Password (executable before login: identify by User ID + current PW) ---
    with tab_change:
        st.caption("Enter your User ID and current password to change it.")
        with st.form("change_password_form"):
            cp_user_id = st.text_input("User ID", key="cp_user_id")
            cp_current_pw = st.text_input("Current Password", type="password", key="cp_current_pw")
            cp_new_pw = st.text_input("New Password", type="password", key="cp_new_pw")
            cp_new_pw2 = st.text_input("New Password (confirm)", type="password", key="cp_new_pw2")
            cp_submit = st.form_submit_button("Change Password")

        if cp_submit:
            user_info = users.get(cp_user_id)
            stored_pw = (user_info or {}).get("PW", "")

            if not user_info:
                st.error("User ID not found")
            elif not dmu.verify_password(cp_current_pw, stored_pw):
                st.error("Current password is incorrect")
            elif not cp_new_pw:
                st.error("Please enter the new password")
            elif cp_new_pw != cp_new_pw2:
                st.error("The new password confirmation does not match")
            else:
                try:
                    users[cp_user_id]["PW"] = dmu.hash_password(cp_new_pw)
                    save_user_master(users)
                    st.success("Password changed. Please log in from the Login tab.")
                except Exception as e:
                    st.error(f"Save failed: {e}")

    # Stop here so nothing after the login screen is rendered
    st.stop()

# Configure which UI features are available to the user
def _reset_personality_override():
    """Drop every Personality Override widget value.

    The expander's widgets use fixed keys (`po_*`), and Streamlit ignores a
    widget's `value=` once its key exists in session_state. Without clearing
    them, switching agent or session keeps the previous agent's PERSONALITY in
    the boxes — and because the override is computed as "differs from the
    agent JSON default", those stale values then get applied to the new agent.
    """
    for _k in [k for k in list(st.session_state.keys())
               if str(k).startswith("po_") or k == "personality_override_on"]:
        # Popped rather than assigned: these are widget keys, and clearing them
        # lets the widget re-seed from its `value=` (the new agent's JSON).
        st.session_state.pop(_k, None)


_TIME_MODES = ("Real Date", "Custom Date", "No Date")


def _agent_default_time_mode(agent_data, fallback=None):
    """Time Mode the agent prefers, else whatever is already selected.

    Sessions saved before TIME_MODE was persisted carry no mode, and defaulting
    those to "No Date" silently stripped the clock from every reloaded session.
    """
    e = (agent_data or {}).get("EXECUTION_DEFAULTS") if isinstance(agent_data, dict) else None
    v = e.get("TIME_MODE") if isinstance(e, dict) else None
    if v in _TIME_MODES:
        return v
    return fallback if fallback in _TIME_MODES else "Real Date"


def _ws_max_queries(value=None):
    """Searches a broad question may fan out to, from the web_search plugin;
    one search if the plugin did not load this run."""
    try:
        return dmt.web_search_max_queries(value)
    except AttributeError:
        return 1


def _ws_max_queries_limit():
    try:
        return int(dmt.WEB_SEARCH_MAX_QUERIES_LIMIT)
    except (AttributeError, TypeError, ValueError):
        return 1


def _apply_agent_execution_defaults(agent_data):
    """Resolve Conversation Settings execution toggles from the agent JSON's
    optional top-level `EXECUTION_DEFAULTS` block. Applied on top of the
    user's `Defaults` (already loaded), so precedence becomes:

        agent.EXECUTION_DEFAULTS.<field>  >  users.json Defaults.<field>  >  hardcoded

    Fields (all optional):
      Booleans — STREAM_MODE, MEMORY_USE, MEMORY_SAVE, SAVE_DIGEST,
                 PRIVATE_MODE, MAGIC_WORD_USE, RAG_QUERY_GENE, META_SEARCH,
                 WEB_SEARCH_GUARDRAIL
      Int      — MAX_PERSONAS (clamped 1..20), WEB_SEARCH_MAX_QUERIES (1..6)
      String   — WEB_SEARCH_ENGINE, TIME_MODE ("Real Date"/"Custom Date"/"No Date")

    Called on login, on every agent switch, and on session load.
    Missing fields are left untouched (user Defaults stand)."""
    e = (agent_data or {}).get("EXECUTION_DEFAULTS") if isinstance(agent_data, dict) else None
    if not isinstance(e, dict):
        return
    # WEB_SEARCH / CITE_KNOWLEDGE / DIAGRAM_MODE / EMPHASIS_MODE are not read
    # here any more: they became SKILLs, so their per-agent default belongs to
    # SKILL.TOOLS.<name>.DEFAULT. Honouring both would make one setting
    # readable from two places, with the SKILL side silently winning.
    _bool_map = {
        "STREAM_MODE": "stream_mode",
        "MEMORY_USE": "memory_use",
        "MEMORY_SAVE": "memory_save",
        "SAVE_DIGEST": "save_digest",
        "PRIVATE_MODE": "private_mode",
        "MAGIC_WORD_USE": "magic_word_use",
        "RAG_QUERY_GENE": "RAG_query_gene",
        "META_SEARCH": "meta_search",
        "WEB_SEARCH_GUARDRAIL": "web_search_guardrail",
        "PERSONAS_ALL": "personas_all",
    }
    for _k, _attr in _bool_map.items():
        if _k in e:
            setattr(st.session_state, _attr, bool(e[_k]))
    if str(e.get("PERSONAS_MODE") or "").upper() in dme.PERSONAS_MODES:
        st.session_state.personas_mode = str(e["PERSONAS_MODE"]).upper()
    for _k, _attr, _cast in (("DISCUSSION_MAX_ROUNDS", "discussion_max_rounds", int),
                             ("DISCUSSION_MAX_TOKENS", "discussion_max_tokens", int),
                             ("DISCUSSION_MAX_REMARKS", "discussion_max_remarks", int),
                             ("DISCUSSION_SPEAKER_BIAS", "discussion_speaker_bias", float)):
        if _k in e:
            try:
                setattr(st.session_state, _attr, _cast(e[_k]))
            except (TypeError, ValueError):
                pass
    if isinstance(e.get("DISCUSSION_RULES"), str):
        st.session_state.discussion_rules = e["DISCUSSION_RULES"]
    if "MAX_PERSONAS" in e:
        try:
            _mp = int(e["MAX_PERSONAS"])
        except (TypeError, ValueError):
            _mp = 3
        st.session_state.max_personas = max(1, min(_mp, 20))
    if "WEB_SEARCH_MAX_QUERIES" in e:
        st.session_state.web_search_max_queries = _ws_max_queries(e["WEB_SEARCH_MAX_QUERIES"])
    if "WEB_SEARCH_ENGINE" in e and e["WEB_SEARCH_ENGINE"] is not None:
        st.session_state.web_search_engine = str(e["WEB_SEARCH_ENGINE"])
    # The radio recomputes the shown value every render, so seeding
    # time_setting here only matters until the widget is drawn.
    if e.get("TIME_MODE") in _TIME_MODES:
        st.session_state.time_mode = e["TIME_MODE"]
        if e["TIME_MODE"] == "Real Date":
            st.session_state.time_setting = datetime.now().strftime("%Y/%m/%d %H:%M:%S")
        elif e["TIME_MODE"] == "No Date":
            st.session_state.time_setting = ""


def _apply_agent_thinking_defaults(agent_data):
    """Resolve Thinking Mode / Thinking Targets / Max Thinking Turns from
    the agent JSON's optional top-level `THINKING` block. Applied on top of
    whatever user Defaults left in place, so precedence becomes:

        agent.THINKING.<field>  >  users.json Defaults.<field>  >  hardcoded

    Called on login, on every agent switch, and on session load — anywhere
    st.session_state.agent_data is (re)assigned. Missing fields are left
    untouched (user Defaults stand)."""
    t = (agent_data or {}).get("THINKING") if isinstance(agent_data, dict) else None
    if not isinstance(t, dict):
        return
    if "MODE" in t:
        st.session_state.thinking_mode = bool(t["MODE"])
    if "TARGETS" in t and isinstance(t["TARGETS"], list):
        # "Tools" was renamed to "Skills" in the UI; normalize so agent JSONs
        # written before the rename still match the multiselect options.
        st.session_state.thinking_targets = [
            ("Skills" if _t == "Tools" else _t) for _t in t["TARGETS"]
        ]
    if "MAX_TURNS" in t:
        try:
            _mt = int(t["MAX_TURNS"])
        except (TypeError, ValueError):
            _mt = 1
        st.session_state.max_thinking_turns = max(1, min(_mt, 5))


def user_default_parameter(defaults_dict):
    # Per-user initial toggles from users.json → Defaults.
    # Only override when the key is present, so partial dicts don't reset
    # unrelated toggles to their factory defaults. The label on the LEFT is
    # the users.json key (title case, matches what the UI shows); on the
    # RIGHT is the underlying st.session_state attribute name.
    _BOOL_MAP = {
        "Streaming Mode":         "stream_mode",
        "Memory Use":             "memory_use",
        "Save Digest":            "save_digest",
        "Private Mode":           "private_mode",
        "RAG Query Gen":          "RAG_query_gene",
        "Meta Search":            "meta_search",
        "Magic Word":             "magic_word_use",
        "WEB Search":             "web_search",
        "Web Search Guardrail":   "web_search_guardrail",
        "Include URL Subpages":   "url_fetch_subpages",
        "Reference Knowledge":    "cite_knowledge",
        "Diagrams":               "diagram_mode",
        "Emphasis":               "emphasis_mode",
        "Match Input Language":   "po_LANG_AUTO",
    }
    for _key, _attr in _BOOL_MAP.items():
        if _key in defaults_dict:
            setattr(st.session_state, _attr, bool(defaults_dict[_key]))

    _STR_MAP = {
        "Web Search Engine":      "web_search_engine",
        "Language":               "po_LANGUAGE",
        "Speaking Style":         "po_SPEAKING_STYLE",
    }
    for _key, _attr in _STR_MAP.items():
        if _key in defaults_dict and defaults_dict[_key] is not None:
            setattr(st.session_state, _attr, str(defaults_dict[_key]))

    # Thinking Mode / Thinking Targets / Max Thinking Turns are now
    # exclusively agent-driven — see `_apply_agent_thinking_defaults` for
    # the resolver. users.json Defaults no longer feeds these.
    if "Max Personas" in defaults_dict:
        try:
            _mp = int(defaults_dict["Max Personas"])
        except (TypeError, ValueError):
            _mp = 3
        st.session_state.max_personas = max(1, min(_mp, 20))
    if "Books" in defaults_dict:
        # BOOK preselection — filtered at render time against the current
        # agent's BOOK list, so a stale name silently drops instead of erroring.
        _b = defaults_dict["Books"]
        if isinstance(_b, list):
            st.session_state.book_selected = [str(x) for x in _b if x]


def user_allowed_parameter(allowded_dict):
    st.session_state.allowed_rag_management = allowded_dict.get("RAG Management", True)
    st.session_state.allowed_knowledge_explorer = allowded_dict.get("Knowledge Explorer", True)
    st.session_state.allowed_user_memory_explorer = allowded_dict.get("User Memory Explorer", False)
    # User masters written before the screen was renamed still carry the old key.
    st.session_state.allowed_agent_performance_explorer = allowded_dict.get(
        "Performance Explorer", allowded_dict.get("Agent Performance Explorer", False))
    st.session_state.allowed_evaluation = allowded_dict.get("Evaluation", False)
    # Exec Setting / RAG Setting are legacy — they used to gate the top-of-page
    # per-toggle blocks that no longer exist. Everything now lives under the
    # single `Conversation Settings` expander (below), which honors this key:
    st.session_state.allowed_conversation_settings = allowded_dict.get(
        "Conversation Settings", True)
    st.session_state.allowed_feedback = allowded_dict.get("Feedback", True)
    st.session_state.allowed_details = allowded_dict.get("Details", True)
    st.session_state.allowed_analytics_knowledge = allowded_dict.get("Analytics Knowledge", True)
    st.session_state.allowed_analytics_compare = allowded_dict.get("Analytics Compare", True)
    st.session_state.allowed_web_search = allowded_dict.get("WEB Search", True)
    st.session_state.allowed_book = allowded_dict.get("Book", True)
    st.session_state.allowed_download_md = allowded_dict.get("Download Md", True)
    st.session_state.allowed_session_archive = allowded_dict.get("Session Archive", True)
    st.session_state.allowed_web_api = allowded_dict.get("Web API", True)
    st.session_state.allowed_support_eval = allowded_dict.get("Support Eval", True)
    st.session_state.allowed_user_memory = allowded_dict.get("User Memory", True)
    st.session_state.allowed_scheduler = allowded_dict.get("Scheduler", False)
    st.session_state.allowed_master_maintenance = allowded_dict.get("Master Maintenance", False)
    st.session_state.allowed_agent_maintenance = allowded_dict.get("Agent Maintenance", False)

# Background task execution helper
import threading as _threading

import json as _json
import DigiM_JobRegistry as djr
_BG_TASK_FILE = "/tmp/digim_bg_task_{}.json"

def _bg_task_path():
    sid = st.session_state.get("user_id", "default")
    return _BG_TASK_FILE.format(sid)


def _render_llm_input_tab(v2: dict):
    """Detail Information → LLM Input tab. Shows everything the LLM actually
    received this turn, in the order it appears in the final prompt:

      1. System Prompt
      2. Conversation Memories Loaded
      3. Knowledge (header + chunk templates applied, one block per RAG)
      4. Prompt Template
      5. User Query (raw input + attachments + web search context)
      6. Situation
      7. Final Assembled Prompt (collapsed in an expander)
    """
    _agent_file = (v2.get("setting") or {}).get("agent_file", "")
    _persona = _resolve_persona_for_analytics(_agent_file, v2.get("setting") or {})

    # Rebuild the system prompt with the persona override at chat time.
    _system_prompt = ""
    try:
        _agent_obj = dma.DigiM_Agent(_agent_file, persona=_persona)
        _system_prompt = _agent_obj.system_prompt or ""
    except Exception as _e:
        _system_prompt = f"(failed to reconstruct: {_e})"

    st.markdown("**System Prompt**")
    st.code(_system_prompt or "(none)", language=None)

    _mem_refs = ((v2.get("response") or {}).get("reference", {}) or {}).get("memory") or []
    if _mem_refs:
        st.markdown("**Conversation Memories Loaded**")
        for _m in _mem_refs:
            if isinstance(_m, dict):
                st.markdown(f"- {_m.get('log') or str(_m)}", unsafe_allow_html=True)
            else:
                st.markdown(f"- {_m}", unsafe_allow_html=True)

    _prompt_dict = v2.get("prompt") or {}
    _q = _prompt_dict.get("query") or {}

    # Session Summary block (opt-in). When the operator has enabled the
    # session summary feature, the content is prepended to the prompt above
    # the memory / knowledge blocks — expose it here so the LLM Input tab
    # actually reflects what the LLM saw.
    _ss_ctx = _prompt_dict.get("session_summary_context") or ""
    if _ss_ctx.strip():
        st.markdown("**Session Summary (context block)**")
        st.code(_ss_ctx, language="markdown")

    # ---- 1. Retrieved Knowledge — HEADER + per-chunk CHUNK template ----
    # Reference list (each is already CHUNK_TEMPLATE-formatted with a
    # `chunk_context` field for ChromaDB chunks; PageIndex entries arrive as
    # strings or dicts with `page_id`).
    _km_refs = ((v2.get("response") or {}).get("reference", {}) or {}).get("knowledge_rag") or []
    # The agent's KNOWLEDGE setting (per-RAG configs containing HEADER_TEMPLATE
    # / CHUNK_TEMPLATE) is snapshotted on the prompt side.
    _km_settings = (_prompt_dict.get("knowledge_rag") or {}).get("setting") or []
    _header_by_rag = {k.get("RAG_NAME", ""): k.get("HEADER_TEMPLATE", "")
                       for k in _km_settings}
    if _km_refs:
        st.markdown("**Retrieved Knowledge (RAG)**")
        # Group references by rag_name.
        #   - dict entries: read .rag_name (or .bucket / .DB as fallback hints)
        #   - string entries (legacy log fallback for AgentSearch /
        #     FunctionSearch / PageIndex embed failures): extract `rag_name`
        #     from the LOG_TEMPLATE string itself before bucketing.
        _grouped: dict[str, list] = {}
        for _r in _km_refs:
            if isinstance(_r, dict):
                _rn = (_r.get("rag_name")
                        or _r.get("bucket")
                        or _r.get("DB")
                        or "(unknown)")
            else:
                _s = str(_r)
                _rn = "(log)"
                # Common LOG_TEMPLATE shapes:
                #   "'rag':'<name>', 'agent':'<name>', ..."
                #   "rag=<name>, agent=<name>"
                import re as _re
                _m = _re.search(r"['\"]?rag['\"]?\s*[:=]\s*['\"]?([^,'\"]+)", _s)
                if _m:
                    _rn = _m.group(1).strip()
            _grouped.setdefault(_rn, []).append(_r)
        for _rn, _items in _grouped.items():
            _hdr = _header_by_rag.get(_rn, "")
            with st.container():
                st.markdown(f"📚 **{_rn}** &nbsp;·&nbsp; {len(_items)} chunks")
                _block = ""
                if _hdr:
                    _block += _hdr.rstrip() + "\n\n"
                for _it in _items:
                    if isinstance(_it, dict):
                        # `chunk_context` is the CHUNK_TEMPLATE already
                        # formatted with this chunk's fields (added by
                        # `create_rag_context`); fall back to log_format
                        # rendering if absent.
                        _ck = _it.get("chunk_context") or _it.get("log") or str(_it)
                    else:
                        _ck = str(_it)
                    _block += _ck.rstrip() + "\n\n"
                st.code(_block.rstrip() or "(empty)", language=None)

    # ---- 2. Prompt Template ----
    _tpl_code = (_prompt_dict.get("prompt_template") or {}).get("setting", "")
    if _tpl_code:
        st.markdown("**Prompt template**")
        # Resolve the template text via the agent so users see the actual
        # phrasing applied this turn (not just the code name).
        _tpl_text = ""
        try:
            _tpl_text = _agent_obj.set_prompt_template(_tpl_code) or ""
        except Exception:
            _tpl_text = ""
        if _tpl_text and _tpl_text.strip() and _tpl_text.strip() != _tpl_code:
            st.code(f"[{_tpl_code}]\n\n{_tpl_text}", language=None)
        else:
            st.code(_tpl_code, language=None)

    # ---- 3. User Query (+ attachments + web search context) ----
    _user_raw = _q.get("input", "") or ""
    _user_after = _q.get("text", "") or ""
    _attachments = _q.get("contents") or []
    _web = _prompt_dict.get("web_search") or {}
    _skills_ctx = _prompt_dict.get("skills") or {}
    if _user_raw or _user_after or _attachments or _web.get("web_context") or _skills_ctx:
        st.markdown("**User query**")
        _parts = []
        if _user_raw:
            _parts.append(_user_raw)
        if _user_after and _user_after != _user_raw:
            _parts.append(f"--- After preprocessing ---\n{_user_after}")
        if _attachments:
            _names = []
            for _a in _attachments:
                if isinstance(_a, dict):
                    _names.append(str(_a.get("file_name") or _a.get("name") or _a))
                else:
                    _names.append(str(_a))
            _parts.append("--- Attachments ---\n" + "\n".join(f"📎 {n}" for n in _names))
        if _web.get("web_context"):
            _engine = _web.get("engine", "?")
            _urls   = _web.get("urls") or []
            _ws = f"--- Web Search ({_engine}) ---\n" + str(_web["web_context"]).strip()
            if _urls:
                _ws += "\n\n[Source URLs]"
                for _u in _urls:
                    if isinstance(_u, dict):
                        _ws += f"\n - {_u.get('title', '')}: {_u.get('url', '')}"
                    else:
                        _ws += f"\n - {_u}"
            _parts.append(_ws)
        # BEFORE-phase SKILL outputs (each keyed by skill name; contains raw
        # tool text, the block that got appended to user_query, and
        # export_contents). This pane is where the injected block is visible
        # at all, since it is deliberately stripped from the stored query.
        if isinstance(_skills_ctx, dict):
            for _skill_name, _skill_log in sorted(
                    _skills_ctx.items(),
                    key=lambda kv: (dmu.to_int((kv[1] or {}).get("order"), 100), kv[0])
                    if isinstance(kv[1], dict) else (100, kv[0])):
                if not isinstance(_skill_log, dict) or not _skill_log.get("as_reference", True):
                    continue
                _sk_text = (_skill_log.get("wrapped") or _skill_log.get("raw") or "").strip()
                if not _sk_text:
                    continue
                _sk_phase = _skill_log.get("phase") or "BEFORE"
                _sk_merge = _skill_log.get("merge") or ""
                _sk_label = f"{_sk_phase}/{_sk_merge}" if _sk_merge else _sk_phase
                _parts.append(f"--- SKILL:{_skill_name} ({_sk_label}) ---\n{_sk_text}")
        st.code("\n\n".join(_parts) or "(empty)", language=None)
        _render_web_search_plans(_web, _skills_ctx)

    # ---- 4. Situation ----
    _sit = _q.get("situation") or {}
    if _sit:
        st.markdown("**Situation**")
        if isinstance(_sit, dict):
            _lines = []
            for _k, _v in _sit.items():
                _lines.append(f"{_k}: {_v}")
            st.code("\n".join(_lines), language=None)
        else:
            st.code(str(_sit), language=None)

    # ---- 5. Final Assembled Prompt (collapsed) ----
    _final_prompt = _prompt_dict.get("text", "")
    with st.expander("Final Assembled Prompt (sent as user message)", expanded=False):
        # Render as a wrapped <pre> block so the whole prompt is visible
        # top-to-bottom — newlines preserved, word-wrap on, no inner scroll.
        import html as _html_lim
        _esc = _html_lim.escape(_final_prompt or "(empty)")
        st.markdown(
            f'<pre style="white-space: pre-wrap; word-wrap: break-word; '
            f'background-color: #f6f8fa; padding: 12px; border-radius: 6px; '
            f'font-family: monospace; font-size: 0.9em; margin: 0;">{_esc}</pre>',
            unsafe_allow_html=True,
        )


def _render_web_search_plans(web_log, skills_ctx):
    """How a broad question's web search was split: the overview and theme
    searches Thinking planned, with what each one returned."""
    plans = []
    if isinstance(web_log, dict) and isinstance(web_log.get("plan"), dict) and web_log["plan"]:
        plans.append(("Web Search", web_log["plan"]))
    for _name, _log in (skills_ctx.items() if isinstance(skills_ctx, dict) else []):
        if isinstance(_log, dict) and isinstance(_log.get("plan"), dict) and _log["plan"]:
            plans.append((f"SKILL:{_name}", _log["plan"]))
    for _label, _plan in plans:
        _searches = [s for s in (_plan.get("searches") or []) if isinstance(s, dict)]
        _lines = []
        if _plan.get("axis"):
            _lines.append(f"Axis: {_plan['axis']}")
        if _plan.get("candidates"):
            _lines.append("Candidates: " + " / ".join(map(str, _plan["candidates"])))
        _lines.append(f"Searches ({len(_searches)}, in parallel):")
        for _i, _s in enumerate(_searches, 1):
            _covers = f" [{' / '.join(map(str, _s.get('covers') or []))}]" if _s.get("covers") else ""
            _stats = []
            if _s.get("chars") is not None:
                _stats.append(f"{_s['chars']:,} chars")
            if _s.get("urls") is not None:
                _stats.append(f"{_s['urls']} URLs")
            if _s.get("duration_sec") is not None:
                _stats.append(f"{_s['duration_sec']}s")
            _err = f"  ERROR: {_s['error']}" if _s.get("error") else ""
            _lines.append(f"  {_i}. {_s.get('aspect', '')}{_covers}"
                          + (f" — {', '.join(_stats)}" if _stats else "") + _err)
            if _s.get("query"):
                _lines.append(f"     query: {_s['query']}")
        if _plan.get("uncovered"):
            _lines.append("Not searched: " + " / ".join(map(str, _plan["uncovered"])))
        st.markdown(f"**Web search plan ({_label})**")
        st.code("\n".join(_lines), language=None)


def _render_token_usage_tab(v2: dict):
    """Detail Information → Token Usage tab. A per-role table aggregating the
    main LLM, all support agents (Thinking / RAG Query Gen / Meta Search /
    Digest), Web Search, the embedding pipeline, and the AgentSearch/
    FunctionSearch chunks for this turn, plus a total row and a per-model
    rollup when more than one model was used. Web Search and Embedding
    numbers are estimated from the captured input/output text (the
    underlying APIs don't always return usage to the caller)."""
    rows = []

    def _add(role, agent_file, model, inp, out, note=""):
        rows.append({
            "Role":   role,
            "Agent":  agent_file or "—",
            "Model":  model or "—",
            "Input":  int(inp) if isinstance(inp, (int, float)) else 0,
            "Output": int(out) if isinstance(out, (int, float)) else 0,
            "Note":   note,
        })

    def _add_skill_rows(bucket, phase):
        """One row per SKILL that called an LLM of its own. Without these the
        TOTAL under-reports the turn: a proofreading or translating SKILL runs
        a support agent whose cost appears nowhere else."""
        if not isinstance(bucket, dict):
            return
        for _n, _c in sorted(
                bucket.items(),
                key=lambda kv: (dmu.to_int((kv[1] or {}).get("order"), 100), kv[0])
                if isinstance(kv[1], dict) else (100, kv[0])):
            if not isinstance(_c, dict):
                continue
            _pt = dmu.to_int(_c.get("prompt_token"))
            _rt = dmu.to_int(_c.get("response_token"))
            if not (_pt or _rt):
                continue
            _mg = _c.get("merge") or ""
            _add(f"SKILL[{phase}]:{_n}", "", _c.get("model", ""), _pt, _rt,
                 note=_mg.lower() if _mg else "")

    _add_skill_rows((v2.get("prompt") or {}).get("skills"), "BEFORE")

    _eng = (v2.get("setting") or {}).get("engine") or {}
    _add("Main LLM",
         (v2.get("setting") or {}).get("agent_file", ""),
         _eng.get("MODEL", ""),
         (v2.get("prompt") or {}).get("token", 0),
         (v2.get("response") or {}).get("token", 0))

    _th = (v2.get("prompt") or {}).get("thinking") or {}
    if _th:
        _add("Thinking", _th.get("agent_file", ""), _th.get("model", ""),
             _th.get("prompt_token", 0), _th.get("response_token", 0))

    _rqg = (v2.get("prompt") or {}).get("RAG_query_genetor") or {}
    if _rqg:
        # Multiple generator agents each produce one query variation; list
        # them individually so per-agent cost stays visible. Falls back to
        # the flat single-generator shape for pre-multi-generator history.
        _gens = _rqg.get("generators") or []
        if _gens:
            for _i, _g in enumerate(_gens, 1):
                _add(f"RAG Query Gen #{_i}", _g.get("agent_file", ""), _g.get("model", ""),
                     _g.get("prompt_token", 0), _g.get("response_token", 0))
        else:
            _add("RAG Query Gen", _rqg.get("agent_file", ""), _rqg.get("model", ""),
                 _rqg.get("prompt_token", 0), _rqg.get("response_token", 0))

    _ms = (v2.get("prompt") or {}).get("meta_search") or {}
    if _ms.get("date"):
        _d = _ms["date"]
        _add("Meta Search (Date)", _d.get("agent_file", ""), _d.get("model", ""),
             _d.get("prompt_token", 0), _d.get("response_token", 0))

    _dg = v2.get("digest") or {}
    if _dg:
        _add("Dialog Digest", _dg.get("agent_file", ""), _dg.get("model", ""),
             0, _dg.get("token", 0))

    # Web Search — usage is not reported back by the search engines, so we
    # estimate by counting tokens on the captured search_text (input) and
    # web_context (output) with the same tiktoken encoding the main LLM uses.
    _ws = (v2.get("prompt") or {}).get("web_search") or {}
    if _ws:
        try:
            _ws_in = dmu.count_token("tiktoken", _ws.get("model", "") or "",
                                       _ws.get("search_text", "") or "")
            _ws_out = dmu.count_token("tiktoken", _ws.get("model", "") or "",
                                        _ws.get("web_context", "") or "")
        except Exception:
            _ws_in = _ws_out = 0
        _add(f"Web Search ({_ws.get('engine', '') or '?'})",
             "", _ws.get("model", ""),
             _ws_in, _ws_out, note="estimated")

    # Embedding — every turn embeds the query + the response (memory
    # similarity), and additionally the RAG_query_genetor output when used.
    # The OpenAI embeddings API doesn't surface usage in our wrapper, so
    # the numbers are estimated from the input lengths.
    try:
        _embed_model = dmu._embed_model_name()
    except Exception:
        _embed_model = "embedding"
    try:
        _q = ((v2.get("prompt") or {}).get("query") or {})
        _q_text = (_q.get("text") or _q.get("input") or "")[:8000]
        _r_text = dmu.answer_body((v2.get("response") or {}).get("text") or "")[:8000]
        _emb_total = (
            dmu.count_token("tiktoken", _embed_model, _q_text)
            + dmu.count_token("tiktoken", _embed_model, _r_text)
        )
        if _rqg.get("llm_response"):
            _emb_total += dmu.count_token(
                "tiktoken", _embed_model, _rqg.get("llm_response", "") or "")
        if _dg.get("text"):
            _emb_total += dmu.count_token(
                "tiktoken", _embed_model, _dg.get("text", "") or "")
    except Exception:
        _emb_total = 0
    if _emb_total > 0:
        _add("Embedding", "", _embed_model, _emb_total, 0, note="estimated")

    for _ag in ((v2.get("prompt") or {}).get("agent_search") or []):
        _ag_p = _ag.get("personas") or []
        _add(f"AgentSearch ({_ag.get('rag_name', '')})",
             _ag.get("agent_file", ""),
             "(see child turn)",
             0, _ag.get("response_tokens", 0),
             note=(f"{len(_ag_p)} personas: " + ", ".join(x.get("persona_name", "?") for x in _ag_p)) if _ag_p else "")

    for _fn in ((v2.get("prompt") or {}).get("function_search") or []):
        _add(f"FunctionSearch ({_fn.get('rag_name', '')})",
             "",
             _fn.get("function_name", ""),
             0, 0)

    _add_skill_rows((v2.get("response") or {}).get("skills"), "AFTER")

    _df = pd.DataFrame(rows)
    _df["Total"] = _df["Input"] + _df["Output"]
    _total_row = pd.DataFrame([{
        "Role": "TOTAL", "Agent": "", "Model": "",
        "Input": int(_df["Input"].sum()),
        "Output": int(_df["Output"].sum()),
        "Total": int(_df["Input"].sum() + _df["Output"].sum()),
        "Note":  "",
    }])
    _df_out = pd.concat([_df, _total_row], ignore_index=True)
    st.dataframe(_df_out, hide_index=True, use_container_width=True)

    _grp = (_df.groupby("Model", as_index=False)[["Input", "Output"]].sum())
    _grp["Total"] = _grp["Input"] + _grp["Output"]
    if len(_grp) > 1:
        st.markdown("**Per-Model Summary**")
        st.dataframe(
            _grp.sort_values("Total", ascending=False),
            hide_index=True, use_container_width=True,
        )


def _ku_context_md(text):
    return str(text or "").replace("$", "\\$").replace("\n", "  \n")


def _render_query_generator_context(v2: dict, rag_name: str, raw_turn=None):
    """Knowledge Utility: a RAG query generator's output that ADD_TO_CONTEXT
    put into the answer's context as `rag_name`, in full."""
    def _gens(entry):
        qg = (((entry or {}).get("prompt") or {}).get("RAG_query_genetor") or {})
        return [g for g in (qg.get("generators") or [])
                if isinstance(g, dict) and g.get("context_rag_name") == rag_name]
    gens = _gens(v2)
    if not gens and raw_turn:
        gens = _gens(raw_turn.get(str(v2.get("_src_sub_seq", ""))))
    if not gens:
        return
    try:
        _agent = dmu.read_json_file((v2.get("setting") or {}).get("agent_file", ""), agent_folder_path) or {}
        _fixed, _random = dme._rag_query_generator_pools(_agent.get("SUPPORT_AGENT") or {})
        _cfg = {str(r): c for r, c in _fixed + _random}
    except Exception:
        _cfg = {}
    with st.expander(f"Context - {rag_name}"):
        for i, g in enumerate(gens):
            if i:
                st.divider()
            st.caption(" / ".join(x for x in (
                f"Generator: {g.get('agent_file', '')}" + (" (fixed)" if g.get("role") == "fixed" else ""),
                f"Model: {g['model']}" if g.get("model") else "") if x))
            st.markdown(_ku_context_md(g.get("llm_response", "")))
            c = _cfg.get(str(g.get("agent_file", ""))) or {}
            limit = c.get("TEXT_LIMITS", 2000)
            if isinstance(limit, int) and len(c.get("HEADER_TEMPLATE", "")) + len(str(g.get("llm_response", ""))) > limit:
                st.caption(f"The answer's context held only the first {limit} characters of this (TEXT_LIMITS).")


def _render_agent_search_context(v2: dict, rag_name: str, rag_def, raw_turn=None):
    """Knowledge Utility: what an AgentSearch RAG brought back this turn, in
    full. The answer's context held only TEXT_LIMITS characters of it."""
    def _logs(entry):
        return [g for g in (((entry or {}).get("prompt") or {}).get("agent_search") or [])
                if isinstance(g, dict) and g.get("rag_name") == rag_name]
    logs = _logs(v2)
    if not logs and raw_turn:
        # A folded (SUMMARY) entry points at the entry that ran the chain.
        logs = _logs(raw_turn.get(str(v2.get("_src_sub_seq", ""))))
    if not logs:
        return
    _md = _ku_context_md
    with st.expander(f"Context - {rag_name}"):
        for i, g in enumerate(logs):
            if i:
                st.divider()
            st.caption(" / ".join(x for x in (
                f"Agent: {g.get('agent_name', '')} ({g.get('agent_file', '')})",
                f"Habit: {g['habit']}" if g.get("habit") else "",
                f"Time: {g['timestamp']}" if g.get("timestamp") else "") if x))
            # The query can carry a BEFORE SKILL's block (web search); that is
            # shown in Detail Information, not here.
            st.markdown("**Query:** " + _md(dmt.strip_skill_wraps(g.get("query", "")).strip()))
            if g.get("instruction"):
                st.markdown("**Instruction:** " + _md(g["instruction"]))
            st.markdown(_md(g.get("response", "")))
        limit = (rag_def or {}).get("TEXT_LIMITS", 6000)
        total = len((rag_def or {}).get("HEADER_TEMPLATE", "")) + sum(len(str(g.get("response", ""))) for g in logs)
        if isinstance(limit, int) and total > limit:
            st.caption(f"The answer's context held only the first {limit} characters of this (TEXT_LIMITS).")


def _build_query_points(v2: dict, session, seq_key, sub_seq_key) -> list:
    """Query vectors + short labels for the Analytics scatter's query markers.

    Pairs `prompt.query.query_labels` (seq / kind / 20-char preview) with the
    per-turn `<seq>-<sub_seq>_queries.npy` vector file so each query variation
    (raw input / +history / one per RAG-Query-Gen generator) can be projected
    onto the same 2D space as the chunks. Returns [] for turns recorded before
    this was persisted."""
    try:
        _q = ((v2.get("prompt") or {}).get("query") or {})
        _labels = _q.get("query_labels") or []
        if not _labels:
            return []
        _vecs = session.get_vec_file(str(seq_key), str(sub_seq_key), "queries")
        if _vecs is None or len(_vecs) == 0:
            return []
        _out = []
        for _i, _lb in enumerate(_labels):
            if _i >= len(_vecs):
                break
            _out.append({
                "seq": _lb.get("seq", _i),
                "kind": _lb.get("kind", ""),
                "preview": _lb.get("preview", ""),
                # Stored at half precision to keep the per-turn files small;
                # widen here because the PCA/t-SNE path expects float32.
                "vec": np.asarray(_vecs[_i], dtype=np.float32),
            })
        return _out
    except Exception:
        return []


def _resolve_persona_for_analytics(agent_file: str, setting_dict: dict):
    """Look up the persona dict matching `setting['persona_id']` for an
    analyzed turn. Returns None when the turn was not a persona run, the
    persona_id is missing, or the lookup fails (in which case Analytics
    falls back to the agent's default define_code = full collection)."""
    pid = (setting_dict or {}).get("persona_id") or ""
    if not pid:
        return None
    try:
        _agent_data = dmu.read_json_file(agent_file, agent_folder_path) or {}
        _pfiles = _agent_data.get("PERSONA_FILES") or None
        _psource = _agent_data.get("PERSONA_SOURCE")
        _all = dap.load_personas(
            template_agent=agent_file,
            persona_files=_pfiles,
            source=_psource,
        )
        return next((p for p in _all if p.get("persona_id") == pid), None)
    except Exception:
        return None

# Knowledge Utility is produced one turn at a time, so a long session needs the
# per-turn button clicked over and over. These two helpers back the bulk button
# above the chat history: the first lists the displayed turns that retrieved
# knowledge but carry no analysis yet, the second performs one turn's run with
# the same dispatch (Vector scatter / Graph replay) as the per-turn button.
def _knowledge_utility_targets(visible_dict, seq_from):
    targets = []
    for _k, _v in (visible_dict or {}).items():
        if not str(_k).isdigit() or int(_k) < seq_from:
            continue
        for _k2, _v2 in (_v or {}).items():
            if _k2 == "SETTING" or not isinstance(_v2, dict):
                continue
            if (_v2.get("setting") or {}).get("type") != "LLM":
                continue
            _refs = ((_v2.get("response") or {}).get("reference") or {}).get("knowledge_rag") or []
            if not _refs:
                continue
            _an = _v2.get("analytics") or {}
            # Parsing every ref of every visible turn on each rerun is wasted
            # work for turns that are already analyzed, so get the settled ones
            # out of the way on a substring test first (a false hit only costs
            # the parse this check was meant to skip).
            if "knowledge_utility" in _an and (
                    "graph_utility" in _an
                    or not any("graph" in str(_rd).lower() for _rd in _refs)):
                continue
            _parsed = [_p for _p in (dmu.parse_log_template(_rd) for _rd in _refs) if "similarity_Q" in _p]
            _vec = [_p for _p in _parsed if str(_p.get("DB", "")).lower() != "graph"]
            _graph = [_p for _p in _parsed if str(_p.get("DB", "")).lower() == "graph"]
            _todo_vec = _vec if "knowledge_utility" not in _an else []
            _todo_graph = _graph if "graph_utility" not in _an else []
            if not (_todo_vec or _todo_graph):
                continue
            targets.append({
                # The collapsed (SUMMARY) view is keyed "1" while analytics
                # belongs to the entry that ran the chain, so follow the same
                # coordinate the per-turn button writes to.
                "seq": str(_k),
                "sub_seq": str(_v2.get("_src_sub_seq_last", _k2)),
                "entry": _v2,
                "vec_refs": _todo_vec,
                "graph_refs": _todo_graph,
            })
    targets.sort(key=lambda _t: (int(_t["seq"]), int(_t["sub_seq"])))
    return targets


def _session_answer_texts(session):
    out = []
    for _subs in (getattr(session, "chat_history_dict", None) or {}).values():
        for _k2, _e in (_subs or {}).items():
            if _k2 == "SETTING" or not isinstance(_e, dict):
                continue
            if (_e.get("setting") or {}).get("type") == "LLM":
                out.append(dmu.answer_body((_e.get("response") or {}).get("text", "") or ""))
    return out


def _edge_utility_or_error(query, answer, rag_cfg, refs, agent_data, graph, session):
    # The session's own answers stand in for the analytics mirror when there
    # is none, to tell common words from specific ones.
    import DigiM_Graph as _dmg_eu
    try:
        return _dmg_eu.analyze_edge_utility(
            dmt.strip_skill_wraps(query or ""), answer, rag_cfg, refs, agent_data=agent_data,
            corpus=_dmg_eu.answer_corpus(_session_answer_texts(session)), graph=graph)
    except Exception as _e:
        return {"error": str(_e)}


def _run_knowledge_utility_turn(session, target, ak_mode, dim_mode, exec_info):
    _v2 = target["entry"]
    _seq, _sub = target["seq"], target["sub_seq"]
    _agent_file = (_v2.get("setting") or {}).get("agent_file")
    # Shallow copy: the source dict is the one on screen, and a failed run
    # should leave it as it was.
    _analytics = dict(_v2.get("analytics") or {})
    if target["graph_refs"]:
        import DigiM_Graph as _dmg_gu
        _agent_data_gu = dmu.read_json_file(_agent_file, agent_folder_path) or {}
        _gu_agent_rags = [
            _kk for _kk in (_agent_data_gu.get("KNOWLEDGE") or []) + (_agent_data_gu.get("BOOK") or [])
            if _kk.get("RETRIEVER") == "Graph"
        ]
        _gu_by_name = {}
        for _gp in target["graph_refs"]:
            _gu_by_name.setdefault(_gp.get("rag", ""), []).append(_gp)
        _q_text_gu = ((_v2.get("prompt") or {}).get("query") or {}).get("input", "") or ""
        _resp_text_gu = dmu.answer_body((_v2.get("response") or {}).get("text", "") or "")
        _saved_traces = ((_v2.get("response") or {}).get("reference") or {}).get("graph_seed_traces") or {}
        _gu_out = {}
        for _gu_rag_name in _gu_by_name.keys():
            _gu_rag_cfg = next(
                (_rr for _rr in _gu_agent_rags if _rr.get("RAG_NAME") == _gu_rag_name),
                None,
            )
            if _gu_rag_cfg is None:
                _gu_out[_gu_rag_name] = {"error": f"KNOWLEDGE/BOOK config not found for RAG_NAME '{_gu_rag_name}'"}
                continue
            try:
                _usage = _dmg_gu.analyze_graph_usage(
                    _q_text_gu, _resp_text_gu, _gu_rag_cfg,
                    queries=(_saved_traces.get(_gu_rag_name) or {}).get("queries") or None,
                )
                if _usage:
                    _usage["edge_utility"] = _edge_utility_or_error(
                        _q_text_gu, _resp_text_gu, _gu_rag_cfg, _gu_by_name[_gu_rag_name],
                        _agent_data_gu, _usage.get("graph"), session)
                _gu_out[_gu_rag_name] = _usage or {"error": "analyze_graph_usage returned None"}
            except Exception as _gu_e:
                _gu_out[_gu_rag_name] = {"error": str(_gu_e)}
        _analytics["graph_utility"] = _gu_out
    if target["vec_refs"]:
        _analytics["knowledge_utility"] = dmva.analytics_knowledge(
            _agent_file,
            (_v2.get("prompt") or {}).get("timestamp"),
            f"{_seq}-{_sub}-{session.session_id}",
            list(target["vec_refs"]),
            session.session_analytics_folder_path,
            ak_mode, dim_mode,
            persona=_resolve_persona_for_analytics(_agent_file, _v2.get("setting") or {}),
            exec_info=exec_info,
            query_points=_build_query_points(_v2, session, _seq, _sub),
        )
    session.set_analytics_history(_seq, _sub, _analytics)


def _chat_avatar(setting):
    """Avatar for an answer bubble from the answering agent's / persona's
    PERSONALITY.ICON, or None for Streamlit's default. Resolved once per
    (agent, persona) per browser session: the history loop runs every rerun."""
    key = (setting.get("agent_file") or "", setting.get("persona_id") or "")
    cache = st.session_state.setdefault("_chat_avatar_cache", {})
    # Keyed on the agent JSON's mtime as well, so an ICON added to the agent
    # shows on the next rerun instead of after a browser reload, and on the
    # Update icons stamp, which covers icons kept in Notion. Two stats are
    # cheap enough for the history loop.
    try:
        stamp = (os.path.getmtime(os.path.join(dma.agent_folder_path, dma.resolve_agent_file(key[0]))),
                 dma.icon_stamp())
    except (OSError, TypeError):
        stamp = None
    hit = cache.get(key)
    if hit is None or hit[0] != stamp:
        try:
            icon = dma.agent_icon(*key) or None
        except Exception as e:
            _logging.getLogger(__name__).warning(f"chat avatar lookup failed for {key}: {e}")
            icon = None
        cache[key] = hit = (stamp, icon)
    return hit[1]


def _append_skill_text(entry):
    """Text shown below the answer: its reference sections, then MERGE=APPEND
    skills. The rule itself lives in DigiM_Tool so the API renders it identically."""
    return dmt.render_response_tail(entry)


def _read_bg_task_status():
    try:
        with open(_bg_task_path(), "r") as f:
            return _json.load(f)
    except (FileNotFoundError, _json.JSONDecodeError):
        return {}

def _write_bg_task_status_to(path, data):
    with open(path, "w") as f:
        _json.dump(data, f)

def _clear_bg_task_status():
    import os as _os
    try:
        _os.remove(_bg_task_path())
    except FileNotFoundError:
        pass

# Execute the task in the background and set a file-flag on completion
def _run_bg_task(task_type, message, func, *args, **kwargs):
    _user_id = st.session_state.get("user_id")
    _job_id = djr.new_job_id()
    # Stash the job_id so the sidebar indicator can render a Cancel button.
    st.session_state._bg_task = {"type": task_type, "message": message, "job_id": _job_id}
    _task_file = _bg_task_path()
    _write_bg_task_status_to(_task_file, {"status": "running", "message": message, "error": "", "job_id": _job_id})
    # Capture the current session_id (if any) from the Streamlit thread BEFORE spawning the worker,
    # because session_state is not safe to read from a background thread. This lets us mirror
    # errors that originate from job-queue dispatch into the active session's errors.log.
    _curr_session_id = ""
    try:
        _curr_session = st.session_state.get("session")
        if _curr_session is not None and hasattr(_curr_session, "session_id"):
            _curr_session_id = _curr_session.session_id or ""
    except Exception:
        _curr_session_id = ""

    def _worker():
        import logging as _logging
        _log = _logging.getLogger("bg_task")
        try:
            _log.info(f"[BG_TASK] start: {task_type} - {message}")
            func(*args, **kwargs)
            _log.info(f"[BG_TASK] done: {task_type}")
            _write_bg_task_status_to(_task_file, {"status": "done", "message": message, "error": ""})
        except (SystemExit, KeyboardInterrupt):
            _log.warning(f"[BG_TASK] cancelled: {task_type}")
            _write_bg_task_status_to(_task_file, {"status": "done", "message": message, "error": "cancelled"})
        except Exception as e:
            _log.error(f"[BG_TASK] error: {task_type} - {e}", exc_info=True)
            _write_bg_task_status_to(_task_file, {"status": "done", "message": message, "error": str(e)})
            # Always persist a full traceback to the global backend error log.
            try:
                _ctx = {
                    "where": "WebDigiMatsuAgent._run_bg_task",
                    "task_type": task_type,
                    "message": message,
                    "user_id": _user_id,
                    "job_id": _job_id,
                    "session_id": _curr_session_id,
                }
                dms.save_global_error_log(e, context=_ctx)
                # If a session was active at dispatch time, also mirror into its errors.log
                if _curr_session_id:
                    try:
                        dms.DigiMSession(_curr_session_id).save_error_log(e, context=_ctx)
                    except Exception:
                        pass
            except Exception:
                pass
        finally:
            djr.unregister_job(_job_id)

    _thread = _threading.Thread(target=_worker, daemon=True)
    djr.register_job(_job_id, _thread, task_type, message, user_id=_user_id)
    _thread.start()

# Initial declarations of the session state
def initialize_session_states():
    if 'web_service' not in st.session_state:
        st.session_state.web_service = dict(web_default_service)
        st.session_state.web_service["SERVICE_ID"] = st.session_state.service_id
    if 'web_user' not in st.session_state:
        st.session_state.web_user = dict(web_default_user)
        st.session_state.web_user["USER_ID"] = st.session_state.user_id
    if 'sidebar_message' not in st.session_state:
        st.session_state.sidebar_message = ""
    if 'is_processing' not in st.session_state:
        st.session_state.is_processing = False
    if 'pending_input' not in st.session_state:
        st.session_state.pending_input = ""
    if 'draft_input' not in st.session_state:
        st.session_state.draft_input = ""
    if '_fragment_was_locked' not in st.session_state:
        st.session_state._fragment_was_locked = False
    if '_bg_user_input' not in st.session_state:
        st.session_state._bg_user_input = ""
    if 'display_name' not in st.session_state:
        st.session_state.display_name = st.session_state.default_agent
    if 'agents' not in st.session_state:
        st.session_state.agents = dma.get_display_agents(st.session_state.group_cd)
    if 'agent_list' not in st.session_state:
        st.session_state.agent_list = [a1["AGENT"] for a1 in st.session_state.agents]
    if 'agent_list_index' not in st.session_state:
        # If default_agent is hidden for the user's Group, fall back to the first agent
        if st.session_state.display_name in st.session_state.agent_list:
            st.session_state.agent_list_index = st.session_state.agent_list.index(st.session_state.display_name)
        else:
            st.session_state.agent_list_index = 0
            if st.session_state.agent_list:
                st.session_state.display_name = st.session_state.agent_list[0]
    if 'agent_id' not in st.session_state:
        st.session_state.agent_id = st.session_state.agents[st.session_state.agent_list_index]["AGENT"]
    if 'compare_agent_id' not in st.session_state:
        st.session_state.compare_agent_id = st.session_state.agents[st.session_state.agent_list_index]["AGENT"]
    if 'compare_engine_name' not in st.session_state:
        st.session_state.compare_engine_name = ""
    if 'compare_imagegen_engine_name' not in st.session_state:
        st.session_state.compare_imagegen_engine_name = ""
    if 'agent_file' not in st.session_state:
        st.session_state.agent_file = st.session_state.agents[st.session_state.agent_list_index]["FILE"]
    if 'agent_data' not in st.session_state:
        st.session_state.agent_data = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
    if 'selected_org' not in st.session_state:
        st.session_state.selected_org = None     # dict or None
    if 'selected_persona_ids' not in st.session_state:
        st.session_state.selected_persona_ids = []
    if 'include_query' not in st.session_state:
        st.session_state.include_query = False
    if 'personas_mode' not in st.session_state:
        st.session_state.personas_mode = "INDEPENDENT"
    if 'discussion_max_rounds' not in st.session_state:
        st.session_state.discussion_max_rounds = 2
    if 'discussion_max_tokens' not in st.session_state:
        st.session_state.discussion_max_tokens = 0
    if 'discussion_max_remarks' not in st.session_state:
        st.session_state.discussion_max_remarks = 6
    if 'discussion_speaker_bias' not in st.session_state:
        st.session_state.discussion_speaker_bias = 1.0
    if 'discussion_rules' not in st.session_state:
        st.session_state.discussion_rules = None
    if 'personas_all' not in st.session_state:
        st.session_state.personas_all = False
    if 'max_personas' not in st.session_state:
        try:
            _yaml = dmu.read_yaml_file("setting.yaml")
            st.session_state.max_personas = int(_yaml.get("MAX_PERSONAS", 3))
        except Exception:
            st.session_state.max_personas = 3
    if 'engine_name' not in st.session_state:
        st.session_state.engine_name = st.session_state.agent_data.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", "")
    if 'imagegen_engine_name' not in st.session_state:
        st.session_state.imagegen_engine_name = st.session_state.agent_data.get("ENGINE", {}).get("IMAGEGEN", {}).get("DEFAULT", "")
    if 'rag_data_list' not in st.session_state:
        st.session_state.rag_data_list = dmc.get_rag_list()
    if 'rag_data_list_selected' not in st.session_state:
        st.session_state.rag_data_list_selected = []
    if 'session_list' not in st.session_state:
        # Use the actual user_admin_flg (defaults to "N" pre-login) so we
        # don't briefly render an admin-view session list to a non-admin
        # user during the fraction-of-a-second before cookie auto-login
        # promotes them.
        st.session_state.session_list = dms.get_session_list_visible(
            st.session_state.service_id, st.session_state.user_id,
            st.session_state.user_admin_flg)
    if 'session_inactive_list' not in st.session_state:
        st.session_state.session_inactive_list = dms.get_session_list_inactive_visible(
            st.session_state.service_id, st.session_state.user_id,
            st.session_state.user_admin_flg)
    if 'session_inactive_list_selected' not in st.session_state:
        st.session_state.session_inactive_list_selected = []
    if 'session' not in st.session_state:
        st.session_state.session = dms.DigiMSession(dms.set_new_session_id(), "New Chat")
    if 'session_service_id' not in st.session_state:
        st.session_state.session_service_id = st.session_state.service_id
    if 'session_user_id' not in st.session_state:
        st.session_state.session_user_id = st.session_state.user_id
    if 'time_setting' not in st.session_state:
        st.session_state.time_setting = now_time.strftime("%Y/%m/%d %H:%M:%S")
    if 'time_mode' not in st.session_state:
        st.session_state.time_mode = "Real Date"
    if 'situation_setting' not in st.session_state:
        st.session_state.situation_setting = ""
    if 'seq_memory' not in st.session_state:
        st.session_state.seq_memory = []
    if 'stream_mode' not in st.session_state:
        st.session_state.stream_mode = True
    if 'magic_word_use' not in st.session_state:
        st.session_state.magic_word_use = True
    if 'save_digest' not in st.session_state:
        st.session_state.save_digest = True
    if 'memory_use' not in st.session_state:
        st.session_state.memory_use = True
    if 'memory_save' not in st.session_state:
        st.session_state.memory_save = True
    if 'memory_similarity' not in st.session_state:
        st.session_state.memory_similarity = False
    if 'private_mode' not in st.session_state:
        st.session_state.private_mode = True
    if 'thinking_mode' not in st.session_state:
        st.session_state.thinking_mode = False
    if 'thinking_targets' not in st.session_state:
        st.session_state.thinking_targets = ["Habit", "RAG Query", "Books"]
    if 'meta_search' not in st.session_state:
        st.session_state.meta_search = True
    if 'RAG_query_gene' not in st.session_state:
        st.session_state.RAG_query_gene = True
    if 'uploaded_files' not in st.session_state:
        st.session_state.uploaded_files = []
    if 'file_uploader' not in st.session_state:
        st.session_state.file_uploader = st.file_uploader
    if 'file_uploader_key' not in st.session_state:
        # Counter used as the file uploader key. Incrementing on completion makes Streamlit
        # treat the widget as a fresh instance, which clears the attachment.
        st.session_state.file_uploader_key = 0
    if 'url_fetch_subpages' not in st.session_state:
        st.session_state.url_fetch_subpages = False
    if 'chat_history_visible_dict' not in st.session_state:
        st.session_state.chat_history_visible_dict = {}
    if 'seq_visible_set' not in st.session_state:
        st.session_state.seq_visible_set = True
    if 'overwrite_flg_persona' not in st.session_state:
        st.session_state.overwrite_flg_persona = False
    if 'overwrite_flg_prompt_temp' not in st.session_state:
        st.session_state.overwrite_flg_prompt_temp = False
    if 'overwrite_flg_rag' not in st.session_state:
        st.session_state.overwrite_flg_rag = False
    if 'web_search' not in st.session_state:
        st.session_state.web_search = False
    if 'web_search_max_queries' not in st.session_state:
        st.session_state.web_search_max_queries = _ws_max_queries()
    if 'web_search_guardrail' not in st.session_state:
        st.session_state.web_search_guardrail = True
    if 'cite_knowledge' not in st.session_state:
        st.session_state.cite_knowledge = False
    if 'diagram_mode' not in st.session_state:
        st.session_state.diagram_mode = False
    if 'emphasis_mode' not in st.session_state:
        st.session_state.emphasis_mode = False
    if 'book_selected' in st.session_state:
        st.session_state.book_selected = []
    if 'skill_selected' not in st.session_state:
        st.session_state.skill_selected = []
    if 'skill_candidates' not in st.session_state:
        st.session_state.skill_candidates = []
    if 'dl_type' not in st.session_state:
        st.session_state.dl_type = "Chats Only"
    if 'analytics_knowledge_mode' not in st.session_state:
        st.session_state.analytics_knowledge_mode = ""
    if 'analytics_dimension_mode' not in st.session_state:
        st.session_state.analytics_dimension_mode = {}
    if 'analytics_knowledge_mode_compare' not in st.session_state:
        st.session_state.analytics_knowledge_mode_compare = ""
    if 'analytics_dimension_mode_compare' not in st.session_state:
        st.session_state.analytics_dimension_mode_compare = {}

# Refresh session variables
def refresh_session_states():
    st.session_state.web_service = dict(web_default_service)
    st.session_state.web_service["SERVICE_ID"] = st.session_state.service_id
    st.session_state.web_user = dict(web_default_user)
    st.session_state.web_user["USER_ID"] = st.session_state.user_id
    st.session_state.sidebar_message = ""
    # Reset transient session state for User Memory
    # - Layer checkboxes are force-reset to the persisted master value (a plain del does not work because Streamlit remembers the widget state)
    try:
        import DigiM_UserMemorySetting as _dmus_reset
        _master_layers = _dmus_reset.load_user_setting(st.session_state.user_id).get("layers", [])
    except Exception:
        _master_layers = []
    for _l in ("persona", "nowaday", "history"):
        st.session_state[f"um_layer_{_l}"] = (_l in _master_layers)
    st.session_state.user_memory_layers_now = list(_master_layers)
    st.session_state.display_name = st.session_state.default_agent
    st.session_state.agents = dma.get_display_agents(st.session_state.group_cd)
    st.session_state.agent_list = [a1["AGENT"] for a1 in st.session_state.agents]
    # If default_agent is hidden for the user's Group, fall back to the first agent
    if st.session_state.display_name in st.session_state.agent_list:
        st.session_state.agent_list_index = st.session_state.agent_list.index(st.session_state.display_name)
    else:
        st.session_state.agent_list_index = 0
        if st.session_state.agent_list:
            st.session_state.display_name = st.session_state.agent_list[0]
    st.session_state.agent_id = st.session_state.agents[st.session_state.agent_list_index]["AGENT"]
    st.session_state.compare_agent_id = st.session_state.agents[st.session_state.agent_list_index]["AGENT"]
    st.session_state.agent_file = st.session_state.agents[st.session_state.agent_list_index]["FILE"]
    st.session_state.agent_data = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
    st.session_state.selected_org = None
    st.session_state.selected_persona_ids = []
    st.session_state.rag_data_list = dmc.get_rag_list()
    st.session_state.rag_data_list_selected = []
    st.session_state.session_list = dms.get_session_list_visible(st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)
    st.session_state.session_inactive_list = dms.get_session_list_inactive_visible(st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)
    st.session_state.session_inactive_list_selected = []
    st.session_state.session = dms.DigiMSession(dms.set_new_session_id(), "New Chat")
#    st.session_state.session_service_id, st.session_state.session_user_id = dms.get_history_ids(dms.get_session_data(st.session_state.session.session_id))
    st.session_state.session_service_id, st.session_state.session_user_id = dms.get_ids(st.session_state.session.session_id)
    if st.session_state.session_service_id == "":
        st.session_state.session_service_id = st.session_state.service_id
    if st.session_state.session_user_id == "":
        st.session_state.session_user_id = st.session_state.user_id
    if st.session_state.time_mode == "Real Date":
        st.session_state.time_setting = now_time.strftime("%Y/%m/%d %H:%M:%S")
    st.session_state.situation_setting = ""
    st.session_state.seq_memory = []
    st.session_state.stream_mode = True
    st.session_state.magic_word_use = True
    st.session_state.save_digest = True
    st.session_state.memory_use = True
    st.session_state.memory_save = True
    st.session_state.memory_similarity = False
    st.session_state.meta_search = True
    st.session_state.RAG_query_gene = True
    st.session_state.uploaded_files = []
    st.session_state.file_uploader = st.file_uploader
    st.session_state.url_fetch_subpages = False
    st.session_state.chat_history_visible_dict = {}
    st.session_state.seq_visible_set = True
    st.session_state.overwrite_flg_persona = False
    st.session_state.overwrite_flg_prompt_temp = False
    st.session_state.overwrite_flg_rag = False
    st.session_state.web_search = False
    st.session_state.book_selected = []
    st.session_state.skill_selected = []
    st.session_state.skill_candidates = []
    # The DEFAULT seeding runs once per agent, so clearing the selection
    # without clearing its marker left the Skills picker empty for the rest of
    # the login — every session you opened lost the agent's default skills.
    for _sk_seed in [_k for _k in st.session_state
                      if str(_k).startswith("_skills_seeded")]:
        del st.session_state[_sk_seed]
    st.session_state.dl_type = "Chats Only"
    st.session_state.analytics_knowledge_mode = ""
    st.session_state.analytics_dimension_mode = {}
    st.session_state.analytics_knowledge_mode_compare = ""
    st.session_state.analytics_dimension_mode_compare = {}

# Refresh the session (sometimes the Session class is re-instantiated with the same session ID to refresh history)
def refresh_session(session_id, session_name, situation, new_session_flg=False):
    st.session_state._bg_user_input = ""
    st.session_state.is_processing = False
    st.session_state.session = dms.DigiMSession(session_id, session_name)
#    st.session_state.session_service_id, st.session_state.session_user_id = dms.get_history_ids(dms.get_session_data(session_id))
    st.session_state.session_service_id, st.session_state.session_user_id = dms.get_ids(session_id)
    if st.session_state.session_service_id == "":
        st.session_state.session_service_id = st.session_state.service_id
    if st.session_state.session_user_id == "":
        st.session_state.session_user_id = st.session_state.user_id
    if new_session_flg:
        st.session_state.display_name = st.session_state.default_agent
        _idx = st.session_state.agent_list.index(st.session_state.default_agent) if st.session_state.default_agent in st.session_state.agent_list else 0
        st.session_state.agent_list_index = _idx
        st.session_state.agent_file = st.session_state.agents[_idx]["FILE"]
        st.session_state.agent_data = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
        st.session_state.engine_name = st.session_state.agent_data.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", "")
        st.session_state.imagegen_engine_name = st.session_state.agent_data.get("ENGINE", {}).get("IMAGEGEN", {}).get("DEFAULT", "")
        _reset_personality_override()
        _apply_agent_execution_defaults(st.session_state.agent_data)
        _apply_agent_thinking_defaults(st.session_state.agent_data)
    else:
        session_agent_file = dms.get_agent_file(st.session_state.session.session_id)
        # Saved sessions can name an agent by its pre-renumbering filename, so
        # resolve the alias before the existence check (and keep using the
        # resolved name downstream so the selectbox lands on the right entry).
        session_agent_file = dma.resolve_agent_file(session_agent_file)
        # `os.path.exists` reports True for the folder path when
        # `session_agent_file` is empty. Guard on truthiness AND require the
        # target to be a regular file so we don't try to open a directory.
        _agent_display = (
            dma.get_agent_item(session_agent_file, "DISPLAY_NAME")
            if session_agent_file and os.path.isfile(agent_folder_path + session_agent_file)
            else ""
        )
        if _agent_display and _agent_display in st.session_state.agent_list:
            st.session_state.display_name = _agent_display
            _idx = st.session_state.agent_list.index(_agent_display)
            st.session_state.agent_list_index = _idx
            st.session_state.agent_file = session_agent_file
            st.session_state.agent_data = dmu.read_json_file(session_agent_file, agent_folder_path)
            last_engine = dms.get_last_engine_name(st.session_state.session.session_id)
            engine_list = dma.get_engine_list(st.session_state.agent_data, "LLM")
            if last_engine and last_engine in engine_list:
                st.session_state.engine_name = last_engine
            else:
                st.session_state.engine_name = st.session_state.agent_data.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", "")
            st.session_state.imagegen_engine_name = st.session_state.agent_data.get("ENGINE", {}).get("IMAGEGEN", {}).get("DEFAULT", "")
            _reset_personality_override()
            _apply_agent_execution_defaults(st.session_state.agent_data)
            _apply_agent_thinking_defaults(st.session_state.agent_data)
        else:
            st.session_state.display_name = st.session_state.default_agent
            _idx = st.session_state.agent_list.index(st.session_state.default_agent) if st.session_state.default_agent in st.session_state.agent_list else 0
            st.session_state.agent_list_index = _idx
            st.session_state.agent_file = st.session_state.agents[_idx]["FILE"]
            st.session_state.agent_data = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
            st.session_state.engine_name = st.session_state.agent_data.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", "")
            st.session_state.imagegen_engine_name = st.session_state.agent_data.get("ENGINE", {}).get("IMAGEGEN", {}).get("DEFAULT", "")
            _reset_personality_override()
            _apply_agent_execution_defaults(st.session_state.agent_data)
            _apply_agent_thinking_defaults(st.session_state.agent_data)
    st.session_state.time_setting = situation.get("TIME", "")
    # Precedence: what the session was actually run with > the agent's
    # EXECUTION_DEFAULTS > whatever is already selected. Forcing "No Date"
    # whenever TIME was empty meant a session load silently dropped the clock
    # and never restored it.
    _saved_mode = situation.get("TIME_MODE")
    if _saved_mode in _TIME_MODES:
        st.session_state.time_mode = _saved_mode
    elif situation.get("TIME"):
        st.session_state.time_mode = "Custom Date"
    else:
        st.session_state.time_mode = _agent_default_time_mode(
            st.session_state.get("agent_data"), st.session_state.get("time_mode"))
    if st.session_state.time_mode == "Real Date":
        st.session_state.time_setting = datetime.now().strftime("%Y/%m/%d %H:%M:%S")
    st.session_state.situation_setting = situation["SITUATION"]
    st.session_state.seq_memory = []
    st.session_state.sidebar_message = ""
    st.session_state.overwrite_flg_persona = False
    st.session_state.overwrite_flg_prompt_temp = False
    st.session_state.overwrite_flg_rag = False
    #st.rerun()

# Refresh the session list
def refresh_session_list(service_id, user_id, user_admin_flg):
    st.session_state.session_list = dms.get_session_list_visible(service_id, user_id, user_admin_flg)
    st.session_state.session_inactive_list = dms.get_session_list_inactive_visible(service_id, user_id, user_admin_flg)
    st.session_state.session_inactive_list_selected = []

# Copy-to-clipboard button for the AI response
def render_copy_button(text, key):
    import html as _html
    escaped = _html.escape(text).replace("`", "\\`").replace("$", "\\$")
    st.components.v1.html(f"""
    <button onclick="navigator.clipboard.writeText(`{escaped}`).then(()=>{{this.textContent='Copied!';setTimeout(()=>this.textContent='Copy',1500)}})"
    style="background:transparent;border:1px solid #888;border-radius:4px;padding:2px 10px;cursor:pointer;font-size:12px;color:#888;">Copy</button>
    """, height=32)

# Read-aloud of one answer, offered only when its agent or persona has a voice
# set. The audio costs an engine call, so it is made only when asked;
# DigiM_Speech keeps the file in the session folder and the player stays for
# this browser session (speech_audio).
def _render_speech(seq, sub_seq, setting):
    agent_file = (setting or {}).get("agent_file") or ""
    if (setting or {}).get("type") != "LLM" or not agent_file \
            or not dmsp.voice_configured(agent_file, (setting or {}).get("persona_id") or ""):
        return
    session = st.session_state.session
    key = f"{session.session_id}_{seq}_{sub_seq}"
    made = st.session_state.setdefault("speech_audio", {})
    if key not in made or not os.path.isfile(made[key]["path"]):
        if not st.button("Speak", key=f"speak_{key}", help="Read this answer aloud in the agent's voice"):
            return
        with st.spinner("Generating speech..."):
            try:
                made[key] = dmsp.speak_turn(session.session_id, seq, sub_seq, session=session)
            except Exception as e:
                st.error(f"Speech failed: {e}")
                return
    r = made[key]
    st.audio(r["path"], format="audio/wav")
    st.caption(f"{r['engine']} / {r['voice'] or 'default voice'} / {r['seconds']}s")

# Display the uploaded file
def _load_session_summary_presets():
    """Read the shipped preset templates from
    `user/common/mst/session_summary_presets.json`. Returns a dict
    {name: {description, template}}. Missing file → empty dict (UI still
    renders with a `Custom` fallback so the operator can hand-write one)."""
    try:
        return dmms.load("session_summary_presets") or {}
    except Exception:
        return {}


def _render_temporary_override():
    """Chat-screen expander that lets the user flip HABIT / KNOWLEDGE /
    BOOK / SKILL entries active/inactive for this session only. The agent
    JSON is not modified; overrides are packed into `overwrite_items` at
    chat-send time and applied via `dmu.update_dict` before `set_property`.

    Baseline is the JSON's own `ACTIVE` flag (default true when absent).
    Toggling either direction is supported — a JSON-inactive entry can be
    re-enabled here, and a JSON-active entry can be silenced.
    """
    _agent_data = st.session_state.get("agent_data") or {}
    _sid = getattr(st.session_state.get("session", None), "session_id", "")

    def _jactive(entry, default=True):
        if not isinstance(entry, dict):
            return default
        v = entry.get("ACTIVE", default)
        if isinstance(v, str):
            return v.strip().lower() not in ("false", "no", "n", "0", "")
        return bool(v)

    with st.expander("Temporary Override", expanded=False):
        st.caption(
            "Flip HABIT / KNOWLEDGE / BOOK / SKILL entries active/inactive "
            "for this session only. Agent JSON stays unchanged."
        )

        # HABIT (skip DEFAULT — always active)
        _habits = _agent_data.get("HABIT") or {}
        _habit_names = [k for k in _habits.keys() if k != "DEFAULT"]
        if _habit_names:
            st.markdown("**HABIT**")
            _cols = st.columns(min(3, max(1, len(_habit_names))))
            for _i, _hn in enumerate(_habit_names):
                _default = _jactive(_habits.get(_hn), True)
                _cols[_i % len(_cols)].checkbox(
                    _hn, value=_default,
                    key=f"to_HABIT_{_sid}_{_hn}",
                )

        # KNOWLEDGE
        _kn_list = _agent_data.get("KNOWLEDGE") or []
        if _kn_list:
            st.markdown("**KNOWLEDGE**")
            _cols = st.columns(min(3, max(1, len(_kn_list))))
            for _i, _kn in enumerate(_kn_list):
                _rag = _kn.get("RAG_NAME") or f"#{_i}"
                _default = _jactive(_kn, True)
                _cols[_i % len(_cols)].checkbox(
                    _rag, value=_default,
                    key=f"to_KNOWLEDGE_{_sid}_{_rag}",
                )

        # BOOK
        _bk_list = _agent_data.get("BOOK") or []
        if _bk_list:
            st.markdown("**BOOK**")
            _cols = st.columns(min(3, max(1, len(_bk_list))))
            for _i, _bk in enumerate(_bk_list):
                _rag = _bk.get("RAG_NAME") or f"#{_i}"
                _default = _jactive(_bk, True)
                _cols[_i % len(_cols)].checkbox(
                    _rag, value=_default,
                    key=f"to_BOOK_{_sid}_{_rag}",
                )

        # SKILL — supports new SKILL.TOOLS shape (with PHASE tag) and
        # legacy SKILL.TOOL_LIST + INACTIVE_TOOLS via the normalizer.
        import DigiM_Agent as _dma_local
        _skill = _agent_data.get("SKILL") or {}
        _skill_tools_norm = _dma_local.normalize_skill_tools(_skill)
        # Merge in also the JSON-inactive names so the user can re-enable
        # them for this session (the normalizer already dropped inactive).
        _all_tool_names = list(_skill_tools_norm.keys())
        if isinstance(_skill.get("TOOLS"), dict):
            for _n in _skill["TOOLS"].keys():
                if _n not in _all_tool_names:
                    _all_tool_names.append(_n)
        else:
            for _n in (_skill.get("TOOL_LIST") or []):
                if _n not in _all_tool_names:
                    _all_tool_names.append(_n)
        if _all_tool_names:
            st.markdown("**SKILL (tools)** — PHASE shown in parens; toggle to enable/disable per session")
            _cols = st.columns(min(3, max(1, len(_all_tool_names))))
            for _i, _t in enumerate(_all_tool_names):
                _cfg = _skill_tools_norm.get(_t) or {}
                _default = bool(_cfg.get("ACTIVE", False)) or (_t in _skill_tools_norm)
                _phase = dma.normalize_skill_phase(_cfg.get("PHASE"))
                _merge = _cfg.get("MERGE") or ""
                _cols[_i % len(_cols)].checkbox(
                    f"{_t} ({_phase}/{_merge})" if _merge else f"{_t} ({_phase})",
                    value=_default,
                    key=f"to_SKILL_{_sid}_{_t}",
                )


def _collect_temporary_override(agent_data):
    """Read the Temporary Override widgets from session_state and produce
    an overwrite_items fragment to deep-merge onto the agent JSON.

      HABIT      → per-name {"ACTIVE": bool}
      KNOWLEDGE  → full replacement list with per-item ACTIVE
      BOOK       → full replacement list with per-item ACTIVE
      SKILL      → INACTIVE_TOOLS list

    Returns {} when there is nothing to override.
    """
    _sid = getattr(st.session_state.get("session", None), "session_id", "")

    def _jactive(entry, default=True):
        if not isinstance(entry, dict):
            return default
        v = entry.get("ACTIVE", default)
        if isinstance(v, str):
            return v.strip().lower() not in ("false", "no", "n", "0", "")
        return bool(v)

    out = {}

    _habits = agent_data.get("HABIT") or {}
    _habit_delta = {}
    for _hn, _hv in _habits.items():
        if _hn == "DEFAULT":
            continue
        _key = f"to_HABIT_{_sid}_{_hn}"
        if _key not in st.session_state:
            continue
        _new = bool(st.session_state[_key])
        if _new != _jactive(_hv, True):
            _habit_delta[_hn] = {"ACTIVE": _new}
    if _habit_delta:
        out["HABIT"] = _habit_delta

    _kn_list = agent_data.get("KNOWLEDGE") or []
    _kn_touched = False
    _kn_new = []
    for _i, _kn in enumerate(_kn_list):
        _rag = _kn.get("RAG_NAME") or f"#{_i}"
        _key = f"to_KNOWLEDGE_{_sid}_{_rag}"
        _entry = dict(_kn)
        if _key in st.session_state:
            _new = bool(st.session_state[_key])
            if _new != _jactive(_kn, True):
                _entry["ACTIVE"] = _new
                _kn_touched = True
        _kn_new.append(_entry)
    if _kn_touched:
        out["KNOWLEDGE"] = _kn_new

    _bk_list = agent_data.get("BOOK") or []
    _bk_touched = False
    _bk_new = []
    for _i, _bk in enumerate(_bk_list):
        _rag = _bk.get("RAG_NAME") or f"#{_i}"
        _key = f"to_BOOK_{_sid}_{_rag}"
        _entry = dict(_bk)
        if _key in st.session_state:
            _new = bool(st.session_state[_key])
            if _new != _jactive(_bk, True):
                _entry["ACTIVE"] = _new
                _bk_touched = True
        _bk_new.append(_entry)
    if _bk_touched:
        out["BOOK"] = _bk_new

    _skill = agent_data.get("SKILL") or {}
    _tool_list = list(_skill.get("TOOL_LIST") or [])
    _jinactive = set(_skill.get("INACTIVE_TOOLS") or [])
    _new_inactive = set()
    _skill_touched = False
    for _t in _tool_list:
        _key = f"to_SKILL_{_sid}_{_t}"
        if _key not in st.session_state:
            if _t in _jinactive:
                _new_inactive.add(_t)
            continue
        _new = bool(st.session_state[_key])
        if _new:
            if _t in _jinactive:
                _skill_touched = True
        else:
            _new_inactive.add(_t)
            if _t not in _jinactive:
                _skill_touched = True
    if _skill_touched:
        out["SKILL"] = {"INACTIVE_TOOLS": sorted(_new_inactive)}

    return out


def _session_active_book_names(agent_data):
    """RAG_NAMEs whose BOOK entry is effectively active given the current
    Temporary Override widgets. Used to filter the BOOK multiselect so the
    user does not accidentally add a disabled book to the turn."""
    _sid = getattr(st.session_state.get("session", None), "session_id", "")

    def _jactive(entry, default=True):
        if not isinstance(entry, dict):
            return default
        v = entry.get("ACTIVE", default)
        if isinstance(v, str):
            return v.strip().lower() not in ("false", "no", "n", "0", "")
        return bool(v)

    out = []
    for _i, _bk in enumerate(agent_data.get("BOOK") or []):
        _rag = _bk.get("RAG_NAME") or f"#{_i}"
        _key = f"to_BOOK_{_sid}_{_rag}"
        if _key in st.session_state:
            if bool(st.session_state[_key]):
                out.append(_rag)
        elif _jactive(_bk, True):
            out.append(_rag)
    return out


# Skills that replaced a Conversation Setting, mapped to the session attribute
# that setting still lives on. Lets an agent JSON with no DEFAULT keep honouring
# the user's own Defaults instead of silently ignoring them.
_SKILL_LEGACY_DEFAULT_KEY = {
    "diagram_mode": "diagram_mode",
    "emphasis_mode": "emphasis_mode",
    "cite_knowledge": "cite_knowledge",
    "match_input_language": "po_LANG_AUTO",
    "WebSearch": "web_search",
}


def _flag_skill_session_value(name):
    """What the user's existing default said about this skill."""
    _key = _SKILL_LEGACY_DEFAULT_KEY.get(name)
    return bool(st.session_state.get(_key, False)) if _key else False


def _skill_option_label(name):
    """Flag skills read better under the Conversation-Setting name they
    replaced; real tools are shown by the name used to call them."""
    _lbl = (dma.FLAG_SKILLS.get(name) or {}).get("LABEL")
    return f"{_lbl} ({name})" if _lbl else name


def _skill_description(name):
    _flag = dma.FLAG_SKILLS.get(name)
    if _flag:
        return _flag.get("DESCRIPTION", "")
    _entry = dmtr.get_tool(name) or {}
    return (_entry.get("description") or "").strip()


def _session_active_skills(agent_data):
    """{name: cfg} for SKILLs effectively active given the Temporary Override
    widgets — the SKILL counterpart of `_session_active_book_names`. Falls
    back to the JSON-level ACTIVE flag when no widget exists yet."""
    import DigiM_Agent as _dma_local
    _sid = getattr(st.session_state.get("session", None), "session_id", "")
    _skill = (agent_data or {}).get("SKILL") or {}
    _norm = _dma_local.normalize_skill_tools(_skill)
    # Names the normalizer dropped for ACTIVE=false can still be re-enabled
    # for this session via Temporary Override, so consider them too.
    _all = dict(_norm)
    _raw_tools = _skill.get("TOOLS")
    if isinstance(_raw_tools, dict):
        for _n, _cfg in _raw_tools.items():
            if _n not in _all:
                _c = _cfg if isinstance(_cfg, dict) else {}
                _phase = _dma_local.normalize_skill_phase(_c.get("PHASE"))
                if _n in _dma_local.FLAG_SKILLS:
                    _phase = _dma_local.FLAG_SKILLS[_n]["PHASE"]
                _all[_n] = {"PHASE": _phase,
                            "DEFAULT": (bool(_c["DEFAULT"]) if "DEFAULT" in _c else None),
                            "FLAG": _n in _dma_local.FLAG_SKILLS,
                            "MERGE": _dma_local._normalize_skill_merge(
                                {**_c, "_FLAG": _n in _dma_local.FLAG_SKILLS}, _phase,
                                str(_c.get("PHASE") or "").strip().upper()),
                            "HEADER": str(_c.get("HEADER") or ""),
                            "ORDER": _dma_local._normalize_skill_order(_c.get("ORDER")),
                            "AS_REFERENCE": bool(_c.get("AS_REFERENCE", True)),
                            "ARGS_HINT": _c.get("ARGS_HINT") or {},
                            "MAGIC_WORDS": list(_c.get("MAGIC_WORDS") or [])}
    out = {}
    for _n, _cfg in _all.items():
        _key = f"to_SKILL_{_sid}_{_n}"
        if _key in st.session_state:
            if bool(st.session_state[_key]):
                out[_n] = _cfg
        elif _n in _norm:
            out[_n] = _cfg
    return out


def _render_session_summary_settings():
    """Chat-screen expander with the 3-line configuration:

      ☐ Enable session summary   (default OFF per spec)
      Preset [ ... ▼ ]           (populates the template textarea)
      Template  (Markdown textarea, freely editable)

    Values are persisted to `status.yaml` via
    `DigiMSession.save_session_summary_settings` so they survive reloads
    and are visible to `DigiMatsuExecute_Practice` for injection.
    """
    if "session" not in st.session_state:
        return
    _sess = st.session_state.session
    try:
        _enabled, _template, _content, _updated_at = _sess.get_session_summary()
    except Exception:
        _enabled, _template, _content, _updated_at = False, "", "", ""

    _sid = _sess.session_id
    _presets = _load_session_summary_presets()
    _preset_names = ["Custom (free edit)"] + list(_presets.keys())

    with st.expander("Session Summary Setting", expanded=False):
        # Enable toggle
        _new_enabled = st.checkbox(
            "Enable session summary",
            value=bool(_enabled),
            key=f"session_summary_enable_{_sid}",
            help=("When ON, an LLM updates the session summary against your "
                  "template after each turn, and injects the current summary "
                  "into subsequent prompts."),
        )

        # Preset selector — writes into the template textarea when picked.
        # We use a separate 'stage' session_state key so picking the same
        # preset again re-loads the template (useful if the user edited it
        # and wants to reset).
        _preset_key = f"session_summary_preset_{_sid}"
        _template_key = f"session_summary_tpl_{_sid}"
        if _template_key not in st.session_state:
            st.session_state[_template_key] = _template

        _preset_choice = st.selectbox(
            "Preset:", _preset_names, index=0,
            key=_preset_key,
            help="Pick a preset to expand it into the template textarea below (freely editable).",
        )
        _c_apply, _c_desc = st.columns([1, 4])
        if _c_apply.button("Apply preset", key=f"session_summary_apply_{_sid}"):
            if _preset_choice != "Custom (free edit)" and _preset_choice in _presets:
                st.session_state[_template_key] = _presets[_preset_choice].get("template", "")
                st.rerun()
        if _preset_choice in _presets:
            _c_desc.caption(_presets[_preset_choice].get("description", ""))

        # Free-edit template
        _new_template = st.text_area(
            "Template (Markdown):",
            value=st.session_state[_template_key],
            height=180,
            key=f"session_summary_tpl_area_{_sid}",
            help="Structure the summary in Markdown. Headings (## ...) are preserved across LLM updates.",
        )

        # Save button — persist enabled + template to status.yaml
        if st.button("Save summary settings", key=f"session_summary_save_{_sid}"):
            try:
                _sess.save_session_summary_settings(_new_enabled, _new_template)
                st.session_state[_template_key] = _new_template
                st.success(
                    f"Saved. Enabled: {_new_enabled} / template length: {len(_new_template)} chars"
                )
                st.rerun()
            except Exception as _e:
                st.error(f"Save failed: {_e}")

        # Peek at the current stored summary content (so the operator can
        # see "what the LLM will inject next turn"). Same content the
        # Detail Information tab shows, but colocated for quick glance.
        if _content:
            st.caption(f"Latest summary (updated: {_updated_at or '-'})")
            with st.expander("Current summary body", expanded=False):
                st.markdown(_content)


def _render_session_summary_tab(seq_k, sub_seq_k):
    """Detail Information → Session Summary tab.

    Shows the session-scoped structured summary that the operator maintains
    via the Chat-top settings. Same content across turns (it's session-
    scoped, not turn-scoped); `seq_k` / `sub_seq_k` are threaded through
    only to keep widget keys unique."""
    if "session" not in st.session_state:
        st.caption("(No active session)")
        return
    _sess = st.session_state.session
    try:
        _enabled, _template, _content, _updated_at = _sess.get_session_summary()
    except Exception:
        st.caption("(Failed to load session summary)")
        return

    if not _enabled:
        st.info(
            "Session Summary is disabled. "
            "Enable it via **Session Summary Setting** at the top of the Chat "
            "screen and it will auto-update every turn and appear here."
        )
        return

    # Header — status + timestamp
    _cols = st.columns([3, 2])
    _cols[0].markdown("**Session Summary** (LLM auto-updated)")
    _cols[1].caption(f"Last updated: {_updated_at or '(not yet)'}")

    if not _content:
        st.caption(
            "No summary body yet. It will be generated automatically after the next chat turn."
        )
    else:
        st.markdown(_content)

    # Copy convenience — same button pattern used in the Detail tab
    try:
        if _content:
            render_copy_button(_content, f"session_summary_copy_{seq_k}_{sub_seq_k}")
    except Exception:
        pass

    with st.expander("Active template", expanded=False):
        st.code(_template or "(empty)", language="markdown")


def _render_attachment_link_row(seq_key, uploaded_file_path, file_name, file_type):
    """Render a compact link row for an attachment: `📎 name (size) — 🔗 Open · ⬇ Download`.

    Both links use a `data:` URI so the file is served entirely from the
    already-loaded page (no server-side URL needed). "Open" opens a new tab;
    "Download" triggers a save via the `download` HTML attribute.

    Guarded against huge files (>25 MB) — base64 data URIs get very slow
    in browsers past that, so we fall back to a `st.download_button` in
    that case."""
    import base64, mimetypes, html
    from pathlib import Path as _P
    try:
        _bytes = _P(uploaded_file_path).read_bytes()
    except Exception as _e:
        st.caption(f"⚠ Attachment `{file_name}` not readable ({_e}).")
        return

    _mime = file_type or mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    _size = len(_bytes)
    _size_str = (f"{_size} B"       if _size < 1024
                  else f"{_size/1024:.1f} KB" if _size < 1024*1024
                  else f"{_size/1024/1024:.1f} MB")
    _safe_name = html.escape(file_name)

    # Big files → skip the data-URI links (browser slowdown / URL bar bloat)
    # and hand out a standard Streamlit download button instead.
    if _size > 25 * 1024 * 1024:
        st.caption(f"📎 **{_safe_name}** ({_size_str}) — using download button (large file)")
        st.download_button(f"⬇ Download {file_name}", data=_bytes,
                            file_name=file_name, mime=_mime,
                            key=f"dl_{seq_key}_{file_name}")
        return

    _b64 = base64.b64encode(_bytes).decode("ascii")
    _href = f"data:{_mime};base64,{_b64}"
    # `target="_blank"` — Open in a new tab. `download="..."` — force save
    # dialog for the second link.
    st.markdown(
        f'<div style="font-size:0.85em; margin-top:4px; margin-bottom:2px;">'
        f'📎 <b>{_safe_name}</b> '
        f'<span style="color:#888;">({_size_str} · {html.escape(_mime)})</span> — '
        f'<a href="{_href}" target="_blank" rel="noopener noreferrer">🔗 Open in browser</a> · '
        f'<a href="{_href}" download="{_safe_name}">⬇ Download</a>'
        f'</div>',
        unsafe_allow_html=True,
    )


_MERMAID_LOCAL_PATH = "static/mermaid.min.js"


def _mermaid_runtime():
    """Return (script_tag, ok). Prefer a vendored copy so closed networks work;
    fall back to the CDN when it is absent."""
    try:
        if os.path.exists(_MERMAID_LOCAL_PATH):
            with open(_MERMAID_LOCAL_PATH, encoding="utf-8") as f:
                return f"<script>{f.read()}</script>", True
    except Exception:
        pass
    return ('<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js">'
            '</script>'), False


# Rough drawn-height estimate for a Mermaid source, in pixels.
# The frame height must be chosen before Mermaid lays the graph out, and the
# old "one source line = one row" rule badly underestimates top-down graphs
# while overestimating left-right ones. Estimate from the shape instead, and
# let `scrolling` cover whatever the estimate misses.
_MERMAID_EDGE_RE = re.compile(r"(-{2,3}>|-{2,3}\||==+>|-\.->|--)")


def _mermaid_height(code):
    body = [ln for ln in (code or "").splitlines() if ln.strip()
            and not ln.strip().startswith("%%")]
    if not body:
        return 240
    header = body[0].strip().lower()
    edges = sum(1 for ln in body if _MERMAID_EDGE_RE.search(ln))
    rows = len(body)

    if header.startswith(("sequencediagram", "gantt")):
        per_row = 34
    elif header.startswith(("pie", "mindmap", "journey")):
        per_row = 30
    elif re.match(r"^(graph|flowchart)\s+(lr|rl)\b", header):
        # Left-right graphs grow sideways; height tracks parallel branches,
        # which is far less than the line count.
        per_row = 16
    else:
        per_row = 30  # TD / TB / classDiagram / stateDiagram / ER

    return max(240, min(2200, 140 + per_row * max(rows, edges)))


def _render_mermaid(code, height=None):
    """Render one Mermaid diagram in an iframe, with the source as a fallback.

    `components.v1.html` renders a plain iframe with a fixed height (it is not
    a custom component, so it ignores `streamlit:setFrameHeight`). Two things
    keep a diagram from being cut off: the SVG scales down to the frame width
    so it never overflows sideways, and `scrolling=True` turns any leftover
    vertical overflow into a scrollbar instead of a crop.
    """
    script, _local = _mermaid_runtime()
    _esc = html.escape(code)
    st.components.v1.html(
        f"""{script}
<div id="wrap"><div class="mermaid">{_esc}</div></div>
<style>
  html, body {{ margin:0; padding:0; background:transparent; }}
  #wrap {{ width:100%; }}
  /* No sizing overrides here. Mermaid emits width="100%" with an inline
     max-width of the graph's natural size, which already means "fit the
     column, but never blow the drawing up past its own dimensions".
     Forcing max-width:100% removes that cap and stretches small diagrams. */
  #wrap svg {{ display:block; }}
</style>
<script>
  const WRAP = document.getElementById('wrap');
  // Read from the DOM rather than interpolating into a JS literal — diagram
  // sources are multi-line, which would terminate the string and take the
  // whole script block down with it.
  const SRC = WRAP.textContent || '';

  function fallback() {{
    const pre = document.createElement('pre');
    pre.style.cssText = 'white-space:pre-wrap;font-size:12px;margin:0';
    pre.textContent = SRC;
    WRAP.textContent = '';
    WRAP.appendChild(pre);
  }}

  try {{
    mermaid.initialize({{
      startOnLoad: false,
      securityLevel: 'loose',
      // Emit width="100%" capped by the natural graph size: a small diagram
      // stays small, a wide one shrinks to the column. Stated explicitly
      // rather than relying on the default in the CDN build.
      flowchart: {{ useMaxWidth: true }},
      sequence: {{ useMaxWidth: true }},
      gantt: {{ useMaxWidth: true }},
      class: {{ useMaxWidth: true }},
      state: {{ useMaxWidth: true }},
      er: {{ useMaxWidth: true }},
      pie: {{ useMaxWidth: true }},
    }});
    mermaid.run().catch(fallback);
  }} catch (e) {{
    fallback();
  }}
</script>""",
        height=height if height is not None else _mermaid_height(code),
        scrolling=True,
    )

def render_response_markdown(text, allow_html=True):
    """st.markdown the body, but hand ```mermaid fences to the diagram renderer.

    Falls back to plain markdown when the text has no mermaid fence, so every
    existing call site behaves exactly as before.
    """
    text = text or ""
    if "```mermaid" not in text:
        st.markdown(text, unsafe_allow_html=allow_html)
        return
    for i, part in enumerate(re.split(r"```mermaid\s*\n(.*?)```", text, flags=re.S)):
        if i % 2 == 1:                      # capture group = diagram source
            code = part.strip()
            if code:
                # Grow the frame with the diagram so tall graphs are not clipped
                _render_mermaid(code)
        elif part.strip():
            st.markdown(part, unsafe_allow_html=allow_html)


# The history redraws every attachment on each rerun; parsing a saved report
# of a few MB takes about a second, so parse each file once.
@st.cache_data(show_spinner=False, max_entries=64)
def _html_preview_text(path, _mtime):
    return dmu.read_html_file(path)


@st.cache_data(show_spinner=False, max_entries=16)
def _html_upload_text(raw):
    return dmu.html_to_text(raw)


def show_uploaded_files_memory(seq_key, file_path, file_name, file_type):
    uploaded_file = file_path+file_name
    if dmu.is_code_file(file_name):
        try:
            _txt = dmu.read_code_file(uploaded_file)
        except Exception as _e:
            _txt = f"(File not readable: {_e})"
        st.text_area("Code:", _txt, height=100, key=seq_key+file_name)
    elif "html" in file_type:
        try:
            _txt = _html_preview_text(uploaded_file, os.path.getmtime(uploaded_file))
        except Exception as _e:
            _txt = f"(HTML text not readable: {_e})"
        st.text_area("HTML (text):", _txt, height=100, key=seq_key+file_name)
    elif "text" in file_type:
        with open(uploaded_file, "r", encoding="utf-8") as f:
            text_content = f.read()
        st.text_area("TextFile:", text_content, height=100, key=seq_key+file_name)
    elif "csv" in file_type:
        df = pd.read_csv(uploaded_file)
        st.dataframe(df)
    elif "excel" in file_type:
        df = pd.read_excel(uploaded_file)
        st.dataframe(df)
    elif "image" in file_type:
        # st.image(path) infers MIME from the extension, so it fails to display when the
        # extension and the actual format mismatch (e.g. JPEG bytes inside a .png file).
        # Pass bytes and let Streamlit auto-detect the format.
        try:
            with open(uploaded_file, "rb") as _f:
                st.image(_f.read())
        except Exception:
            st.image(uploaded_file)
    elif "video" in file_type:
        st.video(uploaded_file)
    elif "audio" in file_type:
        st.audio(uploaded_file)
    # Regardless of whether we rendered an inline preview, add the compact
    # "open / download" link row so the user can always fetch the original
    # bytes (e.g. re-open a PDF, save an image with the same filename,
    # inspect a file type we can't preview like `.zip` or `.docx`).
    _render_attachment_link_row(seq_key, uploaded_file, file_name, file_type)

# Display files attached via the file-uploader widget
def show_uploaded_files_widget(uploaded_files):
    for uploaded_file in uploaded_files:
        file_type = uploaded_file.type
        # Browsers report many source files with no type or a wrong one.
        if dmu.is_code_file(uploaded_file.name):
            st.text_area("Code:", dmu.code_to_text(uploaded_file.getvalue(), uploaded_file.name), height=100)
        elif "html" in file_type:
            st.text_area("HTML (text):", _html_upload_text(uploaded_file.getvalue()), height=100)
        elif "text" in file_type:
            text_content = uploaded_file.read().decode("utf-8")
            st.text_area("TextFile:", text_content, height=100)
        elif "csv" in file_type:
            df = pd.read_csv(uploaded_file)
            st.dataframe(df)
        elif "excel" in file_type:
            df = pd.read_excel(uploaded_file)
            st.dataframe(df)
        elif "image" in file_type:
            st.image(uploaded_file)
        elif "video" in file_type:
            st.video(uploaded_file)
        elif "audio" in file_type:
            st.audio(uploaded_file)

# Configure file formats for download
# Streamlit resizes and re-encodes any image wider than its content column on
# every single rerun — 230ms for one 2131px analytics plot, and the Analytics
# panel shows two dozen of them. Doing that resize once, to the same width with
# the same filter Streamlit would have used, leaves it nothing to redo.
try:
    from streamlit.elements.lib.image_utils import (
        MAXIMUM_CONTENT_WIDTH as _ST_MAX_IMG_W)
except Exception:
    _ST_MAX_IMG_W = 1460


@st.cache_data(show_spinner=False, max_entries=256)
def _display_image_bytes(path, _mtime):
    with open(path, "rb") as _f:
        _raw = _f.read()
    try:
        import io as _img_io
        from PIL import Image as _PILImage
        _im = _PILImage.open(_img_io.BytesIO(_raw))
        if _im.width <= _ST_MAX_IMG_W:
            return _raw
        _fmt = _im.format or "PNG"
        _h = int(1.0 * _im.height * _ST_MAX_IMG_W / _im.width)
        _im = _im.resize((_ST_MAX_IMG_W, _h), resample=_PILImage.BILINEAR)
        _buf = _img_io.BytesIO()
        _im.save(_buf, format=_fmt)
        return _buf.getvalue()
    except Exception:
        # Anything unreadable falls back to the bytes on disk, which is what
        # st.image would have been handed anyway.
        return _raw


def _show_image(target, path, **kw):
    """`st.image` / `<column>.image` for a file on disk, pre-sized.

    Anything that is not a readable path on disk (raw bytes, an upload, an
    array) is handed straight to Streamlit, so this is safe to use wherever
    `.image()` was called before.
    """
    try:
        _mt = os.path.getmtime(path)
    except (OSError, TypeError, ValueError):
        target.image(path, **kw)
        return
    target.image(_display_image_bytes(path, _mt), **kw)


def _dl_signature(download_data, dl_type, file_id, title):
    """Cheap fingerprint of what the two exports would be built from.

    Image entries are keyed by path + mtime, so an Analytics image regenerated
    under the same file name still invalidates the cached payload.
    """
    parts = [file_id, dl_type, title, len(download_data)]
    for _m in download_data:
        _role = _m.get("role", "")
        if "content" in _m:
            parts.append((_role, "c", hash(_m["content"])))
        elif "image" in _m:
            _p = _m["image"]
            try:
                parts.append((_role, "i", _p, os.path.getmtime(_p)))
            except OSError:
                parts.append((_role, "i", _p, 0))
        elif "png_bytes" in _m:
            parts.append((_role, "p", hash(bytes(_m["png_bytes"] or b""))))
        elif "html" in _m:
            parts.append((_role, "h", hash(_m["html"] or "")))
    return tuple(parts)


def set_dl_file(chat_history, dl_type="Chats Only", file_id="Chat_History"):
    markdown_lines = []
    for msg in chat_history:
        if (dl_type=="Chats Only" and msg["role"] in ["user", "assistant"]) or dl_type == "ALL":
            if "content" in msg:
                markdown_lines.append(f"**{msg['role'].capitalize()}**\n {msg['content']}")
            if "image" in msg:
                b64 = dmu.encode_image_file(msg['image']).replace("\n","").replace("\r","")
                markdown_lines.append(f"![alt](data:image/png;base64,{b64})")
            markdown_lines.append("---")

    data = "\n\n".join(markdown_lines)
    file_name = f"{file_id}_{dl_type}.md"
    mime = "text/markdown"
    return data, file_name, mime


# Roles that are supplementary rather than conversation, rendered as collapsed
# <details> so the export mirrors the app's expanders instead of dumping walls
# of log text into the transcript.
_HTML_FOLDED_ROLES = ("detail", "analytics")

_HTML_CSS = """
:root{--bg:#f5f6f8;--card:#fff;--line:#e3e6ea;--txt:#1a1c1f;--muted:#6b7280;
      --user:#e8f0fe;--user-line:#c7dbfa;--ai:#fff;--code:#f3f4f6}
@media (prefers-color-scheme:dark){
  :root{--bg:#15171a;--card:#1e2126;--line:#2f343b;--txt:#e6e8ea;--muted:#9aa2ad;
        --user:#1d2b40;--user-line:#2b4a72;--ai:#1e2126;--code:#22262c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);
     font:14px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","Hiragino Sans",
     "Noto Sans JP",Meiryo,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--card);
       border-bottom:1px solid var(--line);padding:12px 20px}
header h1{margin:0;font-size:16px}
header .meta{color:var(--muted);font-size:12px;margin-top:2px}
main{max-width:960px;margin:0 auto;padding:20px}
.turn{border-top:1px solid var(--line);padding-top:18px;margin-top:18px}
.turn:first-child{border-top:0;margin-top:0;padding-top:0}
.msg{background:var(--ai);border:1px solid var(--line);border-radius:10px;
     padding:12px 16px;margin:10px 0}
.msg.user{background:var(--user);border-color:var(--user-line)}
.role{font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;
      color:var(--muted);margin-bottom:6px}
.msg :first-child{margin-top:0}
.msg :last-child{margin-bottom:0}
/* Wide content scrolls inside its own block instead of stretching the page. */
pre,table,.mermaid,.svgwrap{max-width:100%;overflow-x:auto}
.svgwrap svg{max-width:none;height:auto}
pre{background:var(--code);padding:10px 12px;border-radius:8px;font-size:12.5px}
code{background:var(--code);padding:1px 5px;border-radius:4px;font-size:.92em}
pre code{background:none;padding:0}
table{border-collapse:collapse;display:block;width:max-content;max-width:100%}
th,td{border:1px solid var(--line);padding:6px 10px;text-align:left}
th{background:var(--code)}
img{max-width:100%;height:auto;border-radius:6px}
details{border:1px solid var(--line);border-radius:8px;margin:10px 0;
        background:var(--card)}
details>summary{cursor:pointer;padding:8px 14px;font-size:12px;font-weight:600;
                color:var(--muted)}
details[open]>summary{border-bottom:1px solid var(--line)}
details .body{padding:12px 16px;max-height:60vh;overflow:auto}
.mermaid{background:var(--card);border:1px solid var(--line);border-radius:8px;
         padding:10px;margin:10px 0}
.mermaid svg{display:block}
blockquote{border-left:3px solid var(--line);margin:8px 0;padding:2px 12px;
           color:var(--muted)}
"""

_HTML_MERMAID_INIT = """
<script>
  try {
    mermaid.initialize({ startOnLoad: true, securityLevel: 'loose',
      flowchart:{useMaxWidth:true}, sequence:{useMaxWidth:true},
      gantt:{useMaxWidth:true}, class:{useMaxWidth:true},
      state:{useMaxWidth:true}, er:{useMaxWidth:true}, pie:{useMaxWidth:true} });
  } catch (e) {
    document.querySelectorAll('.mermaid').forEach(function (el) {
      var pre = document.createElement('pre');
      pre.textContent = el.textContent;
      el.replaceWith(pre);
    });
  }
</script>
"""


def _html_markdown(text):
    """Markdown -> HTML, with ```mermaid fences handed to the browser runtime
    so diagrams stay live (and pannable) in the saved file."""
    import mistune
    out = []
    for i, part in enumerate(re.split(r"```mermaid\s*\n(.*?)```", text or "", flags=re.S)):
        if i % 2 == 1:
            out.append(f'<div class="mermaid">{html.escape(part.strip())}</div>')
        elif part.strip():
            out.append(mistune.html(part))
    return "".join(out)


def _html_image_tag(path):
    try:
        b64 = dmu.encode_image_file(path).replace("\n", "").replace("\r", "")
        return f'<img src="data:image/png;base64,{b64}" alt="">'
    except Exception:
        return f'<p><em>[image not embedded: {html.escape(str(path))}]</em></p>'


def _html_png_tag(raw):
    """Embed PNG bytes produced on the fly (the PageIndex tree is drawn live
    and never written to the analytics folder)."""
    import base64
    return f'<img src="data:image/png;base64,{base64.b64encode(raw).decode()}" alt="">'


@st.cache_data(show_spinner=False)
def _batch_test_sample_xlsx():
    """Template for the Batch Test uploader, built from the columns the runner
    actually reads so it cannot drift from the code. The second sheet carries
    the column notes and is skipped by the sheet detector (no `Question`)."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    rows = [
        ["No", "Question Style", "Question", "Memory No", "Ground Truth", "Baseline", "BaselineModel"],
        [1, "", "AIガバナンスとは何か、3行で説明してください。", "All",
         "AIのリスクを管理しながら利活用を進めるための仕組み。", "", ""],
        [2, "専門家として回答してください", "リスクチェーンモデルの3つのフェーズを挙げてください。", "1",
         "パーパスアセスメント／リスクアセスメント／コントロールコーディネーション", "", ""],
        [3, "", "前の回答を踏まえて、最初に着手すべきことは何ですか？", "1, 2", "", "", ""],
        [4, "", "この質問は履歴を参照せずに回答してください。", "", "", "", ""],
    ]
    notes = [
        ["列", "必須", "説明"],
        ["Question", "◯", "質問本文（Eval only モードでは不要）"],
        ["No", "", "行識別子。Memory No から参照される"],
        ["Memory No", "", "All=全履歴 / 1, 2=その行だけ / 空=履歴なし / 列ごと無しでも履歴なし"],
        ["Question Style", "", "指定すると Question の前に付けて投入される"],
        ["Ground Truth", "", "期待回答。あれば自動評価（Verdict / Score / Match ほか）が走る"],
        ["Baseline", "", "比較対象モデルの回答。入力のまま保持され上書きされない"],
        ["BaselineModel", "", "Baseline を生成したモデル名"],
        ["その他の列", "", "そのまま出力に保持される（Memo など自由に追加可）"],
        ["Answer ほか", "", "実行結果の列は自動で追加されるので、入力側に用意する必要はない"],
    ]

    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="4472C4")
    for title, data, widths in (("BatchTest", rows, (6, 28, 52, 12, 44, 20, 18)),
                                 ("_Columns", notes, (18, 8, 72))):
        ws = wb.create_sheet(title) if title != "BatchTest" else wb.active
        ws.title = title
        for row in data:
            ws.append(row)
        for cell in ws[1]:
            cell.font = head_font
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for i, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = width
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def set_dl_html(chat_history, dl_type="Chats Only", file_id="Chat_History", title=""):
    """Return the transcript as a self-contained HTML page.

    Everything is inlined (images as data URIs, CSS in the document) so the
    file opens offline from disk. Unlike the PDF, wide tables, code blocks and
    diagrams keep their own scrollbars instead of being cropped to the page.
    """
    blocks = []
    _fold_role, _fold_buf = None, []

    def _flush_fold():
        if not _fold_buf:
            return
        blocks.append(f'<details><summary>{html.escape(_fold_role.capitalize())}'
                      f'</summary><div class="body">{"".join(_fold_buf)}</div></details>')
        _fold_buf.clear()

    for msg in chat_history:
        role = msg.get("role", "")
        if dl_type == "Chats Only" and role not in ("user", "assistant"):
            continue
        if not (msg.get("content") or msg.get("image")
                or msg.get("html") or msg.get("png_bytes")):
            continue
        if "content" in msg:
            body = _html_markdown(msg["content"])
        elif "image" in msg:
            body = _html_image_tag(msg["image"])
        elif "png_bytes" in msg:
            body = _html_png_tag(msg["png_bytes"])
        else:
            # Already-rendered markup (the knowledge-graph SVG) goes in as-is;
            # wrapped so a wide graph scrolls instead of overflowing.
            body = f'<div class="svgwrap">{msg["html"]}</div>'
        if role in _HTML_FOLDED_ROLES:
            # Analytics arrives as a run of entries (a score line then its
            # plots); collapsing them together keeps one expander per section
            # instead of one per image.
            if role != _fold_role:
                _flush_fold()
                _fold_role = role
            _fold_buf.append(body)
            continue
        _flush_fold()
        _fold_role = None
        cls = "msg user" if role == "user" else "msg"
        blocks.append(f'<div class="{cls}"><div class="role">'
                      f'{html.escape(str(role))}</div>{body}</div>')
    _flush_fold()

    _title = html.escape(title or file_id)
    page = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_title}</title><style>{_HTML_CSS}</style></head>
<body>
<header><h1>{_title}</h1>
<div class="meta">{html.escape(datetime.now().strftime('%Y-%m-%d %H:%M'))} · {html.escape(dl_type)}</div>
</header>
<main>{''.join(blocks) or '<p>(no messages)</p>'}</main>
{_mermaid_runtime()[0]}
{_HTML_MERMAID_INIT}
</body></html>"""
    return page.encode("utf-8"), f"{file_id}_{dl_type}.html"


def set_dl_pdf(chat_history, dl_type="Chats Only", file_id="Chat_History"):
    """Return chat history as PDF bytes."""
    from fpdf import FPDF
    import logging as _log
    _log.getLogger("pdf").info(f"set_dl_pdf: {len(chat_history)} messages, dl_type={dl_type}")
    _FONT_PATH = "/usr/share/fonts/opentype/ipaexfont-gothic/ipaexg.ttf"

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_font("IPAexG", "", _FONT_PATH, uni=True)
    pdf.add_page()
    pdf.set_font("IPAexG", size=10)

    _w = pdf.w - pdf.l_margin - pdf.r_margin
    for msg in chat_history:
        if (dl_type == "Chats Only" and msg["role"] in ["user", "assistant"]) or dl_type == "ALL":
            if "content" in msg:
                pdf.set_font("IPAexG", size=11)
                pdf.cell(_w, 8, msg["role"].capitalize(), new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("IPAexG", size=10)
                for line in msg["content"].split("\n"):
                    line = line.replace("\r", "").replace("**", "")
                    if line.startswith("![") or len(line) > 5000:
                        continue
                    try:
                        pdf.multi_cell(_w, 6, line)
                    except Exception:
                        try:
                            pdf.multi_cell(_w, 6, line[:200] + "...")
                        except Exception:
                            pass
                pdf.ln(2)
            if "image" in msg:
                try:
                    pdf.image(msg["image"], w=100)
                    pdf.ln(3)
                except Exception:
                    pdf.cell(_w, 6, f"[image]", new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(200, 200, 200)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(4)

    pdf_bytes = bytes(pdf.output())
    file_name = f"{file_id}_{dl_type}.pdf"
    return pdf_bytes, file_name

def seq_label(x: str) -> str:
    return {
        "0": "Query 1 (raw input)",
        "1": "Query 2 (input + chat history)",
        "2": "Query 3 (intent of the input)",
    }.get(x, x)

def mode_label(x: str) -> str:
    if x == "NORMAL":
        return ""
    if isinstance(x, str) and x.startswith("(META_SEARCH:"):
        return " + period filter"
    return x

def _resolve_ku_file(_folder, _seq, _sub, _candidates, _logical_key, _rag):
    """Resolve the actual file name for a Knowledge Utility image.
    1) If a saved candidate exists, use it.
    2) Otherwise, glob-fallback to {seq}-{sub}-*<kind>*_{rag}.{ext} (session-name independent),
    so the file is not lost when the session name changes mid-session.
    """
    _ext = "csv" if "csv" in str(_logical_key) else "png"
    for _f in (_candidates or []):
        if _f and str(_f).endswith(f"_{_rag}.{_ext}") and os.path.exists(os.path.join(_folder, _f)):
            return _f
    _tok = {
        "scatter_plot_file_ref": "ScatterRefPlot",
        "scatter_plot_file_category": "ScatterCategoryPlot",
        "scatter_plot_file_csv": "ScatterData",
        "similarity_plot_file": "KUtilPlot",
    }.get(_logical_key, "")
    try:
        for _fn in sorted(os.listdir(_folder)):
            if _fn.startswith(f"{_seq}-{_sub}-") and (_tok in _fn if _tok else True) and _fn.endswith(f"_{_rag}.{_ext}"):
                return _fn
    except (FileNotFoundError, NotADirectoryError):
        pass
    return None


def ak_line(ak_dict):
    query_seq = seq_label(ak_dict.get("QUERY_SEQ", ""))
    query_mode = mode_label(ak_dict.get("QUERY_MODE", ""))
    title = ak_dict.get("title", "")
    sq = ak_dict.get("similarity_Q", "")
    sa = ak_dict.get("similarity_A", "")
    ku = ak_dict.get("knowledge_utility", "")

    # Format numeric values to 3 decimal places (non-numeric passes through)
    fmt = lambda x: f"{x:.3f}" if isinstance(x, (int, float)) else x
    line = (
        f'{title} (Q similarity: {fmt(sq)} -> A similarity: {fmt(sa)}'
        f' = knowledge utility: {fmt(ku)}) {query_seq}{query_mode}'
    )
    return line

### Knowledge Explorer screen ###
def _agent_engine_selectors(label, kp):
    _c1, _c2 = st.columns([1, 1])
    _al = st.session_state.agent_list
    _ai = 0
    _da = next((a for a in _al if "Analyst" in a), None)
    if _da:
        _ai = _al.index(_da)
    elif st.session_state.get("agent_id") in _al:
        _ai = _al.index(st.session_state.agent_id)
    _ag = _c1.selectbox(f"{label} Agent:", _al, index=_ai, key=f"{kp}_expl_agent")
    _af = next((a["FILE"] for a in st.session_state.agents if a["AGENT"] == _ag), None)
    _aj = {}
    if _af:
        try:
            _aj = dmu.read_json_file(_af, agent_folder_path) or {}
        except Exception:
            _aj = {}
    _el = [e for e in _aj.get("ENGINE", {}).get("LLM", {}).keys() if e != "DEFAULT"]
    _eng = _c2.selectbox(f"{label} Engine:", _el, key=f"{kp}_expl_engine") if _el else None
    # If this agent has personas, allow selecting one (optional; "(none)" means no override)
    _persona = None
    _pfiles = _aj.get("PERSONA_FILES")
    # Notion / RDB personas come with no PERSONA_FILES, so a source of its own also counts.
    if _af and (_pfiles or _aj.get("PERSONA_SOURCE") or _aj.get("PERSONA_NOTION_DBS")):
        try:
            _plist = dap.load_personas(template_agent=_af, persona_files=_pfiles, source=_aj.get("PERSONA_SOURCE"))
        except Exception:
            _plist = []
        if _plist:
            _popts = ["(none)"] + [f"{p.get('persona_id')}: {p.get('name')}" for p in _plist]
            _psel = st.selectbox(f"{label} Persona:", _popts, index=0, key=f"{kp}_expl_persona")
            if _psel != "(none)":
                _pid = _psel.split(":", 1)[0].strip()
                _persona = next((p for p in _plist if str(p.get("persona_id")) == _pid), None)
    return _af, _ag, _eng, _persona

def _agent_with_engine(agent_file, engine, persona=None):
    _agent = dma.DigiM_Agent(agent_file, persona=persona) if persona else dma.DigiM_Agent(agent_file)
    # The constructor has already flattened ENGINE.LLM to the default engine,
    # so a named engine has to be taken from the configs it set aside.
    _named = getattr(_agent, "_engine_named_configs", {}).get("LLM", {})
    if engine and engine in _named:
        _agent.agent["ENGINE"]["LLM"] = dict(_named[engine])
    return _agent


def _explanation_block(state_base, template_name, fallback_agent, ctx_builder, label, kp, postprocess=None):
    """Explanation: pick agent + engine, run multiple times, show one via a dropdown. Returns the currently displayed text."""
    st = dmper.ui()  # the Performance Explorer exports what it shows; elsewhere this is streamlit
    _hk = f"{state_base}_history"
    _sk = f"{state_base}_sel"
    st.markdown(f"**{label} explanation:**")
    _af, _ag, _eng, _persona = _agent_engine_selectors(label, kp)
    if st.button(f"Explain {label}", key=f"{kp}_expl_run"):
        _ctx = ctx_builder()
        if not _ctx:
            st.warning("No data to explain. Please run the analysis first.")
        else:
            _use_af = _af or fallback_agent
            with st.spinner(f"Explaining {label}..."):
                try:
                    _agent = _agent_with_engine(_use_af, _eng, _persona)
                    try:
                        _tmpl = _agent.set_prompt_template(template_name)
                    except Exception:
                        _tmpl = ""
                    _resp = ""
                    for _, _ch, _ in _agent.generate_response("LLM", f"{_tmpl}\n{_ctx}", [], stream_mode=False):
                        if _ch:
                            _resp += _ch
                    _disp = _resp
                    if postprocess:
                        try:
                            _disp = postprocess(_resp)
                        except Exception:
                            _disp = _resp
                    _entry = {
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "agent": _ag, "engine": _eng or "(default)", "response": _disp,
                        "persona": (_persona.get("name") if _persona else ""),
                    }
                    _h = (st.session_state.get(_hk) or []) + [_entry]
                    st.session_state[_hk] = _h
                    st.session_state[_sk] = len(_h) - 1
                except Exception as e:
                    st.error(f"{label} explanation error: {e}")
    _h = st.session_state.get(_hk) or []
    if not _h:
        return ""
    _sel = st.session_state.get(_sk)
    if _sel is None or _sel >= len(_h) or _sel < 0:
        _sel = len(_h) - 1
    _sel = st.selectbox(
        f"{label} explanation history:", list(range(len(_h))), index=_sel,
        format_func=lambda i: f"[{i+1}/{len(_h)}] {_h[i]['timestamp']} / {_h[i]['agent']}{('・'+_h[i]['persona']) if _h[i].get('persona') else ''} / {_h[i]['engine']}",
        key=f"{kp}_expl_sel")
    st.session_state[_sk] = _sel
    st.markdown(_h[_sel]["response"])
    return _h[_sel]["response"]


def _graph_utility_pane(graph_names, agent_graph_rags, persona_define_code=None):
    """Graph view inside Knowledge Explorer — pure "graph state" browser
    (not per-turn). 5 tabs:
      1. Overview       : total counts / type & domain distribution / hubs / predicates
      2. Full view      : whole-graph SVG (type-color option, hub labeling)
      3. Filter tables  : node / edge tables with type / domain / substring filters
      4. Node explorer  : select an entity → ego-network SVG + full props
      5. Data quality   : isolated / missing type or domain / duplicate-name / predicate variants
    Per-turn retrieval + generation views live under the Chat sidebar's
    "Analytics Results - Knowledge Utility" button (Graph auto-detected)."""
    import DigiM_Graph as dmg_graph
    import DigiM_GraphUtility as dgu

    _gname = st.selectbox("Graph:", graph_names, key="rag_graph_select")

    _rag_entry = next((r for r in agent_graph_rags
                       if any(d.get("DATA_NAME") == _gname for d in r.get("DATA", []))), None)

    _gdir = dmg_graph.resolve_graph_dir(_gname)
    # Two views on the same graph.json:
    #   _graph_raw = complete file, includes logically-deleted entries; used
    #                by the edit UI so operators can toggle active back on.
    #   _graph     = active-only view; used by stats / rendering / overview.
    _graph_raw = dmg_graph.load_graph(_gdir)
    if not _graph_raw["nodes"]:
        st.info(f"Graph is empty. Run the import batch first: python3 DigiM_GraphBuilder.py {_gdir}")
        return
    _graph = dmg_graph.filter_active(_graph_raw)
    _dic = dmg_graph.load_dictionary(_gdir)
    # Personas picked in the sidebar narrow the views to their own rows, as
    # their FILTER narrows the vector collections. Editing stays on the whole
    # file: its row indices point into _graph_raw.
    _self_names = dmg_graph.self_names_from_define_code(_rag_entry or {}, persona_define_code)
    if (_rag_entry or {}).get("SCOPE_TO_SELF") and _self_names:
        _graph = dmg_graph.scoped_view(_graph, _dic, _self_names)
        st.caption(f"Persona: {' / '.join(_self_names)} — overview and graph show only their rows. "
                   "Node / edge editing still lists the whole graph.")
    _stats = dgu.graph_overview_stats(_graph)
    _t = _stats["totals"]
    st.caption(f"📁 `{_gdir}` — Nodes:{_t['Nodes']} / Edges:{_t['Edges']} / "
               f"Type kinds:{_t['Type kinds']} / Domain kinds:{_t['Domain kinds']} / "
               f"Relation kinds:{_t['Relation kinds']} / Avg degree:{_t['Avg degree']} / Isolated:{_t['Isolated nodes']}")

    _tab_ov, _tab_full = st.tabs(["Overview & maintenance", "Knowledge graph"])

    # ------------------------------- Tab 1: Overview -------------------------
    with _tab_ov:
        _kc = st.columns(4)
        _kc[0].metric("Nodes", _t["Nodes"])
        _kc[1].metric("Edges", _t["Edges"])
        _kc[2].metric("Isolated nodes", _t["Isolated nodes"])
        _kc[3].metric("Avg degree", _t["Avg degree"])
        _kc2 = st.columns(3)
        _kc2[0].metric("Type kinds", _t["Type kinds"])
        _kc2[1].metric("Domain kinds", _t["Domain kinds"])
        _kc2[2].metric("Relation kinds", _t["Relation kinds"])
        _dc1, _dc2 = st.columns(2)
        with _dc1:
            st.markdown("**By type**")
            st.dataframe(pd.DataFrame(_stats["types"]), hide_index=True, use_container_width=True)
        with _dc2:
            st.markdown("**By domain**  <sub>nodes + edges combined</sub>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(_stats["domains"]), hide_index=True, use_container_width=True)
        _dc3, _dc4 = st.columns(2)
        with _dc3:
            st.markdown("**Top-10 hub nodes** <sub>by degree, descending</sub>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(_stats["hubs"]), hide_index=True, use_container_width=True)
        with _dc4:
            st.markdown("**Top-20 relations**")
            st.dataframe(pd.DataFrame(_stats["predicates"]), hide_index=True, use_container_width=True)
        # --- Data quality (folded expanders under Overview) ---
        st.markdown("---")
        st.markdown("### Data quality")
        _qr = dgu.graph_quality_report(_graph, _dic)
        _kq = st.columns(4)
        _kq[0].metric("Isolated nodes", len(_qr["isolated_nodes"]))
        _kq[1].metric("Missing type", len(_qr["missing_type"]))
        _kq[2].metric("Missing domain", len(_qr["missing_domain"]))
        _kq[3].metric("Predicate variants", len(_qr["predicate_variants"]))
        with st.expander(f"Isolated nodes ({len(_qr['isolated_nodes'])})"):
            if _qr["isolated_nodes"]:
                st.dataframe(pd.DataFrame(_qr["isolated_nodes"]), hide_index=True, use_container_width=True)
            else:
                st.caption("_(none)_")
        with st.expander(f"Missing type ({len(_qr['missing_type'])})"):
            if _qr["missing_type"]:
                st.dataframe(pd.DataFrame(_qr["missing_type"]), hide_index=True, use_container_width=True)
            else:
                st.caption("_(none)_")
        with st.expander(f"Missing domain ({len(_qr['missing_domain'])})"):
            if _qr["missing_domain"]:
                st.dataframe(pd.DataFrame(_qr["missing_domain"]), hide_index=True, use_container_width=True)
            else:
                st.caption("_(none)_")
        with st.expander(f"Duplicate-name candidates ({len(_qr['dup_name_candidates'])}) — alias suggestions"):
            if _qr["dup_name_candidates"]:
                st.dataframe(pd.DataFrame(_qr["dup_name_candidates"]), hide_index=True, use_container_width=True)
            else:
                st.caption("_(none)_")
        with st.expander(f"Predicate variants ({len(_qr['predicate_variants'])}) — normalisation suggestions"):
            if _qr["predicate_variants"]:
                st.dataframe(pd.DataFrame(_qr["predicate_variants"]), hide_index=True, use_container_width=True)
            else:
                st.caption("_(none)_")

        # --- Node / edge editing (filter tables backed by data_editor) ---
        # Toggles the logical-delete flag (active=Y/N) via checkbox column;
        # inline editing for name / type / domains / aliases. "Save" writes
        # graph.json atomically. Retrieval / rendering pick up the change on
        # the next filter_active call (Streamlit rerun reloads).
        st.markdown("---")
        st.markdown("### Node / edge editing")
        _show_deleted = st.checkbox(
            "Include deleted (active=N)", value=False, key=f"gs_showdel_{_gname}",
        )
        from collections import Counter as _Cnt
        _deg_all = _Cnt()
        for _e in _graph_raw["edges"]:
            _deg_all[_e["source"]] += 1
            _deg_all[_e["target"]] += 1
        _all_types = sorted({(n.get("type") or "") for n in _graph_raw["nodes"].values()})
        _all_domains = sorted({d for n in _graph_raw["nodes"].values() for d in (n.get("domains") or [])}
                                | {d for e in _graph_raw["edges"] for d in (e.get("domains") or [])})
        _all_preds = sorted({e.get("relation", "") for e in _graph_raw["edges"]})

        # ---- Node table (edit) ----
        st.markdown("#### Nodes")
        _fc1, _fc2, _fc3 = st.columns(3)
        _f_type = _fc1.multiselect("Type:", _all_types, default=[], key=f"gs_ft_{_gname}")
        _f_dom  = _fc2.multiselect("Domain:", _all_domains, default=[], key=f"gs_fd_{_gname}")
        _f_sub  = _fc3.text_input("Name/alias substring:", "", key=f"gs_fs_{_gname}")

        _rows_n, _orig_n = [], []  # keep parallel original snapshot for diff
        for _nid, _n in _graph_raw["nodes"].items():
            _active = str(_n.get("active", "Y")).upper() != "N"
            if not _show_deleted and not _active:
                continue
            _typ = _n.get("type") or ""
            _doms = _n.get("domains") or []
            _name = _n.get("name") or ""
            _aliases = _n.get("aliases") or []
            if _f_type and _typ not in _f_type: continue
            if _f_dom and not (set(_doms) & set(_f_dom)): continue
            if _f_sub:
                _needle = _f_sub.strip()
                if _needle and _needle not in _name and not any(_needle in _a for _a in _aliases):
                    continue
            _row = {
                "Entity": _name,
                "Type": _typ,
                "Domain": " / ".join(_doms),
                "Aliases": " / ".join(_aliases),
                "Active": _active,
                "Degree": _deg_all.get(_nid, 0),
            }
            _rows_n.append(_row)
            _orig_n.append((_nid, dict(_row)))
        st.caption(f"Showing {len(_rows_n)} / {len(_graph_raw['nodes'])} nodes (including deleted)")
        _edited_n_df = st.data_editor(
            pd.DataFrame(_rows_n) if _rows_n else pd.DataFrame(
                columns=["Entity", "Type", "Domain", "Aliases", "Active", "Degree"]),
            key=f"gs_edit_nodes_{_gname}",
            column_config={
                "Active": st.column_config.CheckboxColumn(default=True),
                "Degree": st.column_config.NumberColumn(disabled=True),
            },
            disabled=["Degree"],
            hide_index=True,
            use_container_width=True,
            num_rows="fixed",
        )
        if st.button("Save node changes", key=f"gs_save_nodes_{_gname}",
                       disabled=not _rows_n):
            _edited_records = _edited_n_df.to_dict("records") if hasattr(_edited_n_df, "to_dict") else list(_edited_n_df)
            _n_applied = 0
            for (_nid, _orig_row), _edited in zip(_orig_n, _edited_records):
                # Compare after normalizing domains/aliases (str -> list)
                _new_doms = [d.strip() for d in str(_edited.get("Domain", "")).split("/") if d.strip()]
                _new_alis = [a.strip() for a in str(_edited.get("Aliases", "")).split("/") if a.strip()]
                _new_name = str(_edited.get("Entity", "")).strip()
                _new_type = str(_edited.get("Type", ""))
                _new_active = bool(_edited.get("Active", True))
                _orig_doms = [d.strip() for d in str(_orig_row.get("Domain", "")).split("/") if d.strip()]
                _orig_alis = [a.strip() for a in str(_orig_row.get("Aliases", "")).split("/") if a.strip()]
                if (_new_name != _orig_row["Entity"]
                        or _new_type != _orig_row["Type"]
                        or _new_doms != _orig_doms
                        or _new_alis != _orig_alis
                        or _new_active != _orig_row["Active"]):
                    dmg_graph.update_node(
                        _graph_raw, _nid,
                        name=_new_name, node_type=_new_type,
                        aliases=_new_alis, domains=_new_doms,
                        active=_new_active,
                    )
                    _n_applied += 1
            if _n_applied:
                dmg_graph.save_graph_atomic(_gdir, _graph_raw)
                st.success(f"Updated {_n_applied} node(s).")
                st.rerun()
            else:
                st.caption("No changes.")

        # ---- Edge table (edit) ----
        st.markdown("#### Edges")
        _ec1, _ec2, _ec3 = st.columns(3)
        _e_pred = _ec1.multiselect("Relation:", _all_preds, default=[], key=f"gs_ep_{_gname}")
        _e_dom = _ec2.multiselect("Domain:", _all_domains, default=[], key=f"gs_ed_{_gname}")
        _e_ent = _ec3.text_input("source/target substring:", "", key=f"gs_es_{_gname}")
        _rows_e, _orig_e = [], []
        for _ei, _e in enumerate(_graph_raw["edges"]):
            _e_active = str(_e.get("active", "Y")).upper() != "N"
            if not _show_deleted and not _e_active:
                continue
            _pred = _e.get("relation") or ""
            _doms = _e.get("domains") or []
            _sname = (_graph_raw["nodes"].get(_e["source"]) or {}).get("name", "")
            _tname = (_graph_raw["nodes"].get(_e["target"]) or {}).get("name", "")
            if _e_pred and _pred not in _e_pred: continue
            if _e_dom and not (set(_doms) & set(_e_dom)): continue
            if _e_ent:
                _nn = _e_ent.strip()
                if _nn and _nn not in _sname and _nn not in _tname:
                    continue
            _row = {
                "source": _sname,
                "Relation": _pred,
                "target": _tname,
                "Domain": " / ".join(_doms),
                "Active": _e_active,
                "create_date": _e.get("create_date", ""),
            }
            _rows_e.append(_row)
            _orig_e.append((_ei, dict(_row)))
        st.caption(f"Showing {len(_rows_e)} / {len(_graph_raw['edges'])} edges")
        _edited_e_df = st.data_editor(
            pd.DataFrame(_rows_e) if _rows_e else pd.DataFrame(
                columns=["source", "Relation", "target", "Domain", "Active", "create_date"]),
            key=f"gs_edit_edges_{_gname}",
            column_config={
                "source": st.column_config.TextColumn(disabled=True),
                "target": st.column_config.TextColumn(disabled=True),
                "create_date": st.column_config.TextColumn(disabled=True),
                "Active": st.column_config.CheckboxColumn(default=True),
            },
            disabled=["source", "target", "create_date"],
            hide_index=True,
            use_container_width=True,
            num_rows="fixed",
        )
        if st.button("Save edge changes", key=f"gs_save_edges_{_gname}",
                       disabled=not _rows_e):
            _edited_e_records = _edited_e_df.to_dict("records") if hasattr(_edited_e_df, "to_dict") else list(_edited_e_df)
            _e_applied = 0
            for (_ei, _orig_row), _edited in zip(_orig_e, _edited_e_records):
                _new_pred = str(_edited.get("Relation", ""))
                _new_doms = [d.strip() for d in str(_edited.get("Domain", "")).split("/") if d.strip()]
                _orig_doms = [d.strip() for d in str(_orig_row.get("Domain", "")).split("/") if d.strip()]
                _new_active = bool(_edited.get("Active", True))
                if (_new_pred != _orig_row["Relation"]
                        or _new_doms != _orig_doms
                        or _new_active != _orig_row["Active"]):
                    dmg_graph.update_edge(
                        _graph_raw, _ei,
                        relation=_new_pred, domains=_new_doms,
                        active=_new_active,
                    )
                    _e_applied += 1
            if _e_applied:
                dmg_graph.save_graph_atomic(_gdir, _graph_raw)
                st.success(f"Updated {_e_applied} edge(s).")
                st.rerun()
            else:
                st.caption("No changes.")

        # ---- Add new node ----
        with st.expander("Add new node", expanded=False):
            _new_name = st.text_input("Name *", "", key=f"gs_new_n_name_{_gname}")
            _new_type_ex = st.text_input("Type", "", key=f"gs_new_n_type_{_gname}")
            _new_dom_ex = st.text_input("Domain (`/` separated)", "", key=f"gs_new_n_dom_{_gname}")
            _new_ali_ex = st.text_input("Aliases (`/` separated)", "", key=f"gs_new_n_ali_{_gname}")
            if st.button("Add", key=f"gs_new_n_btn_{_gname}"):
                if not _new_name.strip():
                    st.warning("Name is required.")
                else:
                    _doms_new = [d.strip() for d in _new_dom_ex.split("/") if d.strip()]
                    _alis_new = [a.strip() for a in _new_ali_ex.split("/") if a.strip()]
                    _node_new = dmg_graph.add_node(
                        _graph_raw, _new_name.strip(),
                        node_type=_new_type_ex.strip(),
                        aliases=_alis_new, domains=_doms_new,
                    )
                    if _node_new:
                        dmg_graph.save_graph_atomic(_gdir, _graph_raw)
                        st.success(f"Added node '{_new_name}'.")
                        st.rerun()
                    else:
                        st.error("Add failed (an existing node with the same name was returned).")

        # ---- Add new edge ----
        with st.expander("Add new edge", expanded=False):
            _name_to_id_new = {(n.get("name") or ""): nid
                                 for nid, n in _graph_raw["nodes"].items()
                                 if str(n.get("active", "Y")).upper() != "N"}
            _sorted_names_new = sorted(_name_to_id_new.keys())
            _ecol1, _ecol2 = st.columns(2)
            _new_src = _ecol1.selectbox("source", _sorted_names_new, key=f"gs_new_e_s_{_gname}")
            _new_tgt = _ecol2.selectbox("target", _sorted_names_new, key=f"gs_new_e_t_{_gname}")
            _new_rel = st.text_input("Relation *", "", key=f"gs_new_e_r_{_gname}")
            _new_edom = st.text_input("Domain (`/` separated)", "", key=f"gs_new_e_d_{_gname}")
            if st.button("Add", key=f"gs_new_e_btn_{_gname}"):
                if not _new_rel.strip():
                    st.warning("Relation is required.")
                elif _new_src == _new_tgt:
                    st.warning("source and target must be different nodes.")
                else:
                    _doms_new_e = [d.strip() for d in _new_edom.split("/") if d.strip()]
                    _edge_new = dmg_graph.add_edge(
                        _graph_raw, _name_to_id_new[_new_src], _name_to_id_new[_new_tgt],
                        _new_rel.strip(), domains=_doms_new_e,
                    )
                    if _edge_new:
                        dmg_graph.save_graph_atomic(_gdir, _graph_raw)
                        st.success(f"Added edge ({_new_src}) --[{_new_rel}]--> ({_new_tgt}).")
                        st.rerun()
                    else:
                        st.error("Add failed (source / target node not found).")

        # ---- Add graph: nodes + edges drafted together, saved on Save Graph ----
        import DigiM_GraphDraft as _dmgd
        _dmgd.render_add_graph(_gname, _gdir, _graph_raw)

        # ---- Bulk Excel update (export all → edit → import all) ----
        # Full-download / full-upload CRUD. Non-editable columns (id,
        # degree, etc.) are ignored during diff computation. When the
        # uploaded xlsx contains fewer nodes/edges than the current
        # graph.json, "absent from Excel = delete request" — the missing
        # rows are logically deleted (active=N).
        with st.expander("Bulk update via Excel (export / import)", expanded=False):
            st.caption(
                "Full download → edit locally → full upload."
                " Empty `id` = create / `active=N` = logical delete /"
                " rows missing from Excel = logical delete."
            )
            # Write to a real temp file first because openpyxl can't stream
            # to BytesIO cleanly under all versions; then read the bytes back.
            import tempfile as _tf_xl, os as _os_xl
            _tmp_path = _os_xl.path.join(_tf_xl.gettempdir(), f"{_gname}_graph_export.xlsx")
            # Clicking a download_button reruns the script, which re-registers
            # the payload and garbage-collects the previous one. Rebuilding the
            # workbook every rerun changes both the bytes (openpyxl stamps the
            # zip entries) and the timestamped file_name, so the URL the browser
            # is about to fetch is already gone by the time it asks — the click
            # fails. Build once per graph revision and keep both stable.
            _gjson_xl = _os_xl.path.join(_gdir, "graph.json")
            try:
                _st_xl = _os_xl.stat(_gjson_xl)
                _xl_rev = f"{_st_xl.st_mtime_ns}:{_st_xl.st_size}"
            except OSError:
                _xl_rev = f"{len(_graph_raw.get('nodes') or {})}:{len(_graph_raw.get('edges') or [])}"
            _xl_key = f"_gs_xlsx_cache_{_gname}"
            if (st.session_state.get(_xl_key) or {}).get("rev") != _xl_rev:
                from datetime import datetime as _dt_xl
                try:
                    dmg_graph.export_graph_to_xlsx(_graph_raw, _tmp_path)
                    with open(_tmp_path, "rb") as _fh_xl:
                        _xl_bytes = _fh_xl.read()
                    st.session_state[_xl_key] = {
                        "rev": _xl_rev, "data": _xl_bytes,
                        "name": f"{_gname}_graph_{_dt_xl.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    }
                except Exception as _e_dl:
                    st.warning(f"Export preparation failed: {_e_dl}")
                    st.session_state[_xl_key] = {"rev": _xl_rev, "data": None, "name": ""}
            _xl_cache = st.session_state.get(_xl_key) or {}
            if _xl_cache.get("data"):
                st.download_button(
                    "📥 Download all (.xlsx)",
                    data=_xl_cache["data"],
                    file_name=_xl_cache["name"],
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"gs_xlsx_dl_{_gname}",
                )
            st.markdown("---")
            _uploaded = st.file_uploader(
                "Choose edited .xlsx",
                type=["xlsx"], key=f"gs_xlsx_up_{_gname}",
                accept_multiple_files=False,
            )
            if _uploaded is not None:
                # Save the uploaded bytes to a temp file so compute_plan can open
                _upload_path = _os_xl.path.join(_tf_xl.gettempdir(),
                                                  f"{_gname}_graph_import.xlsx")
                with open(_upload_path, "wb") as _fh_up:
                    _fh_up.write(_uploaded.getvalue())
                try:
                    _plan = dmg_graph.compute_graph_import_plan(_graph_raw, _upload_path)
                except Exception as _e_pl:
                    st.error(f"Failed to compute import plan: {_e_pl}")
                    _plan = None
                if _plan:
                    _nc = len(_plan["nodes"]["create"])
                    _nu = len(_plan["nodes"]["update"])
                    _nd = len(_plan["nodes"]["delete"])
                    _ec = len(_plan["edges"]["create"])
                    _eu = len(_plan["edges"]["update"])
                    _ed = len(_plan["edges"]["delete"])
                    st.markdown(
                        f"**Diff preview** — "
                        f"Nodes: create {_nc} / update {_nu} / delete {_nd}　　"
                        f"Edges: create {_ec} / update {_eu} / delete {_ed}"
                    )
                    if _plan.get("warnings"):
                        with st.expander(f"Warnings ({len(_plan['warnings'])})", expanded=False):
                            for _w in _plan["warnings"]:
                                st.caption(_w)
                    _total = _nc + _nu + _nd + _ec + _eu + _ed
                    if _total == 0:
                        st.info("No diff. Nothing to apply.")
                    else:
                        if st.button("Apply (save to graph.json)",
                                       key=f"gs_xlsx_apply_{_gname}",
                                       type="primary"):
                            _counts = dmg_graph.apply_graph_import_plan(_graph_raw, _plan)
                            dmg_graph.save_graph_atomic(_gdir, _graph_raw)
                            st.success(
                                f"Apply complete — Nodes: create {_counts['nodes_created']}"
                                f" / update {_counts['nodes_updated']}"
                                f" / delete {_counts['nodes_deleted']}　　"
                                f"Edges: create {_counts['edges_created']}"
                                f" / update {_counts['edges_updated']}"
                                f" / delete {_counts['edges_deleted']}"
                            )
                            st.rerun()

    # ---------------------------- Tab 2: Knowledge graph --------------------
    with _tab_full:
        # Filter widgets are wrapped in an st.form so a widget change on its
        # own does NOT trigger a rerun (avoids re-rendering the 200-node SVG
        # on every keystroke). Only the "Search" submit re-renders.
        _node_names_full = sorted({(n.get("name") or "") for n in _graph["nodes"].values() if n.get("name")})
        _form_key = f"gs_form_{_gname}"
        with st.form(_form_key, clear_on_submit=False):
            _cf_pick_in = st.multiselect(
                "Nodes (filter, multi-select / empty = show whole graph):",
                _node_names_full, default=st.session_state.get(f"gs_pick_{_gname}", []),
                key=f"{_form_key}_pick",
            )
            _cf1, _cf2, _cf3 = st.columns([1, 1, 3])
            _color_by_type_in = _cf1.checkbox(
                "Color by type",
                value=st.session_state.get(f"gs_col_{_gname}", True),
                key=f"{_form_key}_col",
            )
            _hops_ex_in = _cf2.number_input(
                "Expansion hops:", min_value=1, max_value=3,
                value=int(st.session_state.get(f"gs_exhops_{_gname}", 1)), step=1,
                key=f"{_form_key}_hops",
                help="Only effective when nodes are selected. Number of hops from the selected node(s) to include.",
            )
            _lbl_top_in = _cf3.number_input(
                "Show labels (top-N hubs):", min_value=0, max_value=200,
                value=int(st.session_state.get(f"gs_lbl_{_gname}", 25)), step=5,
                key=f"{_form_key}_lbl",
                help="Label only the top-N hubs (0 = none). When filtered, the selected nodes are always labelled.",
            )
            _submitted = st.form_submit_button("Search", type="primary")

        if _submitted:
            # Commit form values to the persistent state used for rendering
            st.session_state[f"gs_pick_{_gname}"] = list(_cf_pick_in)
            st.session_state[f"gs_col_{_gname}"] = bool(_color_by_type_in)
            st.session_state[f"gs_exhops_{_gname}"] = int(_hops_ex_in)
            st.session_state[f"gs_lbl_{_gname}"] = int(_lbl_top_in)
        # Read the committed values (last successful search) for rendering.
        _cf_pick = list(st.session_state.get(f"gs_pick_{_gname}", []))
        _color_by_type = bool(st.session_state.get(f"gs_col_{_gname}", True))
        _hops_ex = int(st.session_state.get(f"gs_exhops_{_gname}", 1))
        _lbl_top = int(st.session_state.get(f"gs_lbl_{_gname}", 25))

        if _cf_pick:
            _picked_ids = [nid for nid, n in _graph["nodes"].items() if n.get("name") in set(_cf_pick)]
            _sub = {"nodes": {}, "edges": []}
            _seen_e = set()
            for _pid in _picked_ids:
                _s = dgu.build_subgraph_around(_graph, _pid, hops=_hops_ex)
                _sub["nodes"].update(_s["nodes"])
                for _e in _s["edges"]:
                    _sig = (_e["source"], _e["target"], _e.get("relation", ""), _e.get("create_date", ""))
                    if _sig in _seen_e:
                        continue
                    _seen_e.add(_sig)
                    _sub["edges"].append(_e)
            st.caption(
                f"Selected {len(_picked_ids)} node(s) (hops={_hops_ex}) — ego-network union — "
                f"{len(_sub['nodes'])} nodes / {len(_sub['edges'])} edges"
                " / includes every node within `hops` of the selection plus the edges between them"
            )
            _view_graph = _sub
            # Honor the user's label_top_hubs limit even in drill-down mode.
            # Picked seeds are always labeled via highlight, so setting
            # label_top_hubs=0 still labels the selected nodes.
            _lbl_effective = _lbl_top
            _highlight = _picked_ids
        else:
            st.caption(f"Full view — {len(_graph['nodes'])} nodes / {len(_graph['edges'])} edges")
            _view_graph = _graph
            _lbl_effective = _lbl_top
            _highlight = None

        if _color_by_type:
            st.markdown(dgu.neutral_legend_html(_view_graph), unsafe_allow_html=True)
        # Interactive SVG needs an iframe (st.components.v1.html) so its
        # inline <script> executes — st.markdown strips <script>.
        import streamlit.components.v1 as _stc
        _svg_html = dgu.render_graph_neutral_svg(
            _view_graph, color_by_type=_color_by_type, label_top_hubs=_lbl_effective,
            highlight_node_ids=_highlight, show_legend=False, interactive=True)
        _stc.html(
            f'<html><body style="margin:0;padding:0;">{_svg_html}</body></html>',
            height=830, scrolling=True,
        )

        if _cf_pick:
            for _pid in _picked_ids:
                _pnode = _graph["nodes"][_pid]
                with st.expander(f"{_pnode.get('name','?')} — props / adjacent edges", expanded=False):
                    _prop_rows = [{"Key": _k, "Value": (_v.get("value") if isinstance(_v, dict) else _v),
                                     "as_of": (_v.get("as_of", "") if isinstance(_v, dict) else ""),
                                     "lane": (_v.get("lane", "") if isinstance(_v, dict) else "")}
                                    for _k, _v in (_pnode.get("props") or {}).items()]
                    if _prop_rows:
                        st.markdown("**props**")
                        st.dataframe(pd.DataFrame(_prop_rows), hide_index=True, use_container_width=True)
                    else:
                        st.caption("_(no props)_")
                    _adj_rows = []
                    for _e in _graph["edges"]:
                        if _e["source"] == _pid or _e["target"] == _pid:
                            _adj_rows.append({
                                "Direction": "out" if _e["source"] == _pid else "in",
                                "Relation": _e.get("relation", ""),
                                "Peer": (_graph["nodes"].get(
                                    _e["target"] if _e["source"] == _pid else _e["source"]) or {}).get("name", ""),
                                "props": ", ".join(
                                    f"{k}={(v.get('value') if isinstance(v, dict) else v)}"
                                    for k, v in (_e.get("props") or {}).items()
                                )[:80],
                                "create_date": _e.get("create_date", ""),
                            })
                    st.markdown(f"**Adjacent edges ({len(_adj_rows)})**")
                    if _adj_rows:
                        st.dataframe(pd.DataFrame(_adj_rows), hide_index=True, use_container_width=True)
                    else:
                        st.caption("_(none)_")


def _knowledge_explorer():
    import fnmatch

    _ANALYTICS_BASE = "user/common/analytics/knowledge_explorer/"

    # All session_state keys for Knowledge Explorer
    _RAG_STATE_KEYS = [
        "_rag_searched", "_rag_cached_data", "_rag_cached_type", "_rag_prev_collection",
        "_rag_scatter_cache", "_rag_cluster_cache", "_rag_cluster_explanation", "_rag_cluster_names",
        "_rag_sensitivity", "_rag_sensitivity_explanation",
        "_rag_temporal", "_rag_temporal_explanation",
        "_rag_llm_response", "_rag_report",
        "_rag_ask_result", "_rag_ask_history",
        "_rag_ak_result", "_rag_cmp_result",
        "_rag_pi_ask_result", "_rag_pi_ask_history",
        "_rag_pi_ak_result", "_rag_pi_cmp_result",
        "_rag_pi_sensitivity",
        "_rag_loaded_collection", "_rag_loaded_type",
        "_rag_analytics_folder",
        # Added by the (Overall/Trend/Topic) rebuild. Existing keys must not be renamed (pkl-restore compatibility)
        "_rag_cluster_expl_history", "_rag_cluster_expl_sel",
        "_rag_trend", "_rag_trend_expl_history", "_rag_trend_expl_sel",
        "_rag_topic", "_rag_topic_expl_history", "_rag_topic_expl_sel",
    ]

    def _save_analysis_session(collection_name):
        """Save all Knowledge Explorer state to a folder."""
        import pickle
        _ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        _folder = os.path.join(_ANALYTICS_BASE, f"analytics{_ts}")
        os.makedirs(_folder, exist_ok=True)

        # Metadata
        _meta = {
            "collection": collection_name,
            "timestamp": _ts,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        dmu.save_json_file(_meta, os.path.join(_folder, "meta.json"))

        # Save all state as one pickle
        _state = {}
        for _k in _RAG_STATE_KEYS:
            if _k in st.session_state:
                _state[_k] = st.session_state[_k]
        with open(os.path.join(_folder, "state.pkl"), "wb") as f:
            pickle.dump(_state, f)

        # Keep the analytics folder path in session_state
        st.session_state._rag_analytics_folder = _folder

        # If a report exists, also save it as .md (human-readable form)
        if st.session_state.get("_rag_report"):
            dmu.save_text_file(st.session_state._rag_report, os.path.join(_folder, "report.md"))

        return _folder

    def _load_analysis_session(folder_path):
        """Restore the saved full state into session_state."""
        import pickle
        _meta_path = os.path.join(folder_path, "meta.json")
        if not os.path.exists(_meta_path):
            return None
        _meta = dmu.read_json_file(_meta_path)

        # First clear all RAG keys
        for _k in _RAG_STATE_KEYS:
            if _k in st.session_state:
                del st.session_state[_k]

        # Restore from pickle
        _pkl_path = os.path.join(folder_path, "state.pkl")
        if os.path.exists(_pkl_path):
            with open(_pkl_path, "rb") as f:
                _state = pickle.load(f)
            for _k, _v in _state.items():
                st.session_state[_k] = _v

        # Loaded-flag
        st.session_state._rag_searched = True
        st.session_state._rag_loaded_collection = _meta.get("collection", "")

        return _meta

    def _list_saved_sessions():
        """Return the list of saved analysis sessions."""
        if not os.path.exists(_ANALYTICS_BASE):
            return []
        sessions = []
        for folder in sorted(os.listdir(_ANALYTICS_BASE), reverse=True):
            _meta_path = os.path.join(_ANALYTICS_BASE, folder, "meta.json")
            if os.path.exists(_meta_path):
                _meta = dmu.read_json_file(_meta_path)
                sessions.append({
                    "folder": folder,
                    "path": os.path.join(_ANALYTICS_BASE, folder),
                    "collection": _meta.get("collection", ""),
                    "created_at": _meta.get("created_at", ""),
                })
        return sessions

    def _ask_agent_ui(context_text, key_prefix="rag"):
        """Shared Ask-Agent UI: exec settings + question input + DigiMatsuExecute run. Result is stored in session_state."""
        st.markdown("---")
        st.subheader("Ask Agent")
        _llm_agent_list = st.session_state.agent_list
        _llm_agent_idx = 0
        if st.session_state.get("agent_id") in _llm_agent_list:
            _llm_agent_idx = _llm_agent_list.index(st.session_state.agent_id)
        _llm_agent = st.selectbox("Agent:", _llm_agent_list, index=_llm_agent_idx, key=f"{key_prefix}_llm_agent")

        # Execution settings
        _ask_exp = st.expander("Exec Settings")
        with _ask_exp:
            _ask_c1, _ask_c2, _ask_c3, _ask_c4 = st.columns(4)
            _ask_web = _ask_c1.checkbox("Web Search", value=False, key=f"{key_prefix}_ask_web")
            _ask_private = _ask_c2.checkbox("Private Mode", value=st.session_state.get("private_mode", True), key=f"{key_prefix}_ask_private")
            _ask_thinking = _ask_c3.checkbox("Thinking Mode", value=False, key=f"{key_prefix}_ask_thinking")
            _ask_book = _ask_c4.checkbox("Use Books", value=False, key=f"{key_prefix}_ask_book")

        _llm_query = st.text_area("Question:", placeholder="e.g. Describe the characteristics per category", height=100, key=f"{key_prefix}_llm_query")

        if _llm_query and st.button("Ask", key=f"{key_prefix}_llm_ask"):
            _agent_file = next((a["FILE"] for a in st.session_state.agents if a["AGENT"] == _llm_agent), None)
            if _agent_file:
                _user_input = f"{context_text}\n\n[Question]\n{_llm_query}"
                _exec = {
                    "MEMORY_USE": False, "MEMORY_SAVE": True, "SAVE_DIGEST": False,
                    "CONTENTS_SAVE": False, "STREAM_MODE": False, "MAGIC_WORD_USE": False,
                    "META_SEARCH": False, "RAG_QUERY_GENE": True,
                    "WEB_SEARCH": _ask_web, "PRIVATE_MODE": _ask_private,
                    "THINKING_MODE": _ask_thinking,
                }
                _add_knowledge = []
                if _ask_book:
                    _agent_data = dmu.read_json_file(_agent_file, agent_folder_path)
                    _add_knowledge = _agent_data.get("BOOK", [])

                _session_id = "KNOWLEDGE_EXPLORER_" + dms.set_new_session_id()
                # Create the session inside the analytics folder
                _analytics_folder = st.session_state.get("_rag_analytics_folder", "")
                if not _analytics_folder:
                    _analytics_folder = os.path.join(_ANALYTICS_BASE, f"analytics{datetime.now().strftime('%Y%m%d_%H%M%S')}")
                    st.session_state._rag_analytics_folder = _analytics_folder
                _session_base = os.path.join(_analytics_folder, _session_id)
                _tmp_session = dms.DigiMSession(_session_id, "Knowledge Explorer", base_path=_session_base)
                _tmp_session.save_status("LOCKED")
                _exec["_SESSION_BASE_PATH"] = _session_base

                with st.spinner("Running the agent..."):
                    try:
                        _response = ""
                        _output_ref = {}
                        for _, _, chunk, _, _oref in dme.DigiMatsuExecute(
                                st.session_state.web_service, st.session_state.web_user,
                                _session_id, "Knowledge Explorer", _agent_file, "LLM",
                                1, _user_input, [], {}, {}, _add_knowledge, "No Template", _exec):
                            if chunk and not chunk.startswith("[STATUS]"):
                                _response += chunk
                            if _oref:
                                _output_ref = _oref
                        _new_result = {
                            "response": _response,
                            "query": _llm_query,
                            "session_id": _session_id,
                            "session_base_path": _session_base,
                            "agent_file": _agent_file,
                            "agent_name": _llm_agent,
                            "output_ref": _output_ref,
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        }
                        # Latest result (for Detail/Analytics)
                        st.session_state[f"_{key_prefix}_ask_result"] = _new_result
                        # Append to chat history
                        if f"_{key_prefix}_ask_history" not in st.session_state:
                            st.session_state[f"_{key_prefix}_ask_history"] = []
                        st.session_state[f"_{key_prefix}_ask_history"].append(_new_result)
                    except Exception as e:
                        import traceback
                        st.error(f"Agent execution error: {type(e).__name__}: {e}")
                        st.code(traceback.format_exc())
                    finally:
                        _tmp_session.save_status("UNLOCKED")

    def _show_ask_result(key_prefix="rag"):
        """Display Ask-Agent chat history + latest result Detail/Analytics."""
        _history = st.session_state.get(f"_{key_prefix}_ask_history", [])
        _result = st.session_state.get(f"_{key_prefix}_ask_result")
        if not _history and not _result:
            return None

        # Show past chat history
        if len(_history) > 1:
            for _h in _history[:-1]:
                with st.chat_message("user"):
                    st.markdown(f"**[{_h.get('timestamp','')}] {_h.get('agent_name','')}**")
                    st.markdown(_h.get("query", ""))
                with st.chat_message("assistant"):
                    st.markdown(_h["response"])

        # Latest answer
        if _result:
            with st.chat_message("user"):
                st.markdown(f"**[{_result.get('timestamp','')}] {_result.get('agent_name','')}**")
                st.markdown(_result.get("query", ""))
            with st.chat_message("assistant"):
                st.markdown(_result["response"])

        _sid = _result["session_id"]
        _agent_file = _result["agent_file"]
        _base_path = _result.get("session_base_path", "")

        # Detail Information
        _detail_exp = st.expander("Detail Information")
        with _detail_exp:
            try:
                _session = dms.DigiMSession(_sid, base_path=_base_path) if _base_path else dms.DigiMSession(_sid)
                _detail = _session.get_detail_info("1", "1")
                if _detail:
                    import re as _re
                    # get_detail_info now uses "[Section]" markers (legacy data may still use "【...】"),
                    # so split on either form to keep the per-section grouping working.
                    _blocks = _re.split(r'\n(?=\[[^\]\n]+\]|【)', _detail)
                    for _block in _blocks:
                        _block = _block.strip()
                        if _block:
                            st.markdown(_block.replace("\n", "<br>"), unsafe_allow_html=True)
            except Exception as e:
                st.caption(f"Failed to fetch Detail: {e}")

        # Analytics Results (shown only when session data has been saved)
        _session_check = dms.DigiMSession(_sid, base_path=_base_path) if _base_path else dms.DigiMSession(_sid)
        if not os.path.exists(_session_check.session_file_path):
            return _result["response"]
        _analytics_exp = st.expander("Analytics Results")
        with _analytics_exp:
            try:
                _session = dms.DigiMSession(_sid, base_path=_base_path) if _base_path else dms.DigiMSession(_sid)
                _history = _session.get_history()
                if _history and "1" in _history and "1" in _history["1"]:
                    _v2 = _history["1"]["1"]

                    # --- Compare Agents ---
                    if st.session_state.get("allowed_analytics_compare", True):
                        _cmp_agent = st.selectbox("Select Compare Agent:", st.session_state.agent_list,
                                                  index=st.session_state.agent_list_index, key=f"{key_prefix}_cmp_agent")
                        _cmp_file_tmp = next((a["FILE"] for a in st.session_state.agents if a["AGENT"] == _cmp_agent), None)
                        _cmp_data_tmp = dmu.read_json_file(_cmp_file_tmp, agent_folder_path) if _cmp_file_tmp else {}
                        _cmp_engine_list = dma.get_engine_list(_cmp_data_tmp, model_type="LLM")
                        _cmp_engine = ""
                        if _cmp_engine_list:
                            _cmp_engine = st.selectbox("Compare Engine(LLM):", _cmp_engine_list, key=f"{key_prefix}_cmp_engine")
                        # Regression — optionally exclude KNOWLEDGE / BOOK
                        _cmp_kn_names = [
                            _kk.get("RAG_NAME") for _kk in (_cmp_data_tmp.get("KNOWLEDGE") or [])
                            if _kk.get("RAG_NAME")
                        ]
                        _cmp_bk_names = [
                            _bb.get("RAG_NAME") for _bb in (_cmp_data_tmp.get("BOOK") or [])
                            if _bb.get("RAG_NAME")
                        ]
                        _cmp_excl_k = []
                        _cmp_excl_b = []
                        if _cmp_kn_names:
                            _cmp_excl_k = st.multiselect(
                                "Exclude KNOWLEDGE (regression):",
                                _cmp_kn_names, default=[],
                                key=f"{key_prefix}_cmp_excl_k",
                                help="Select KNOWLEDGE RAG_NAMEs to exclude from comparison. Empty = full comparison.",
                            )
                        if _cmp_bk_names:
                            _cmp_excl_b = st.multiselect(
                                "Exclude BOOK (regression):",
                                _cmp_bk_names, default=[],
                                key=f"{key_prefix}_cmp_excl_b",
                                help="Select BOOK RAG_NAMEs to exclude from comparison. Empty = full comparison.",
                            )
                        compare_col1, _ = st.columns(2)
                        if compare_col1.button("Analytics Results - Compare Agents", key=f"{key_prefix}_cmp_run", disabled=bool(st.session_state._bg_task)):
                            _cmp_file = _cmp_file_tmp
                            if _cmp_file:
                                _cmp_overwrite = {}
                                if _cmp_engine and _cmp_engine in _cmp_data_tmp.get("ENGINE", {}).get("LLM", {}):
                                    _cmp_overwrite.setdefault("ENGINE", {})["LLM"] = _cmp_data_tmp["ENGINE"]["LLM"][_cmp_engine]
                                # Apply KNOWLEDGE/BOOK exclusions for the regression run.
                                _cmp_excl_k_local = list(_cmp_excl_k)
                                _cmp_excl_b_local = list(_cmp_excl_b)
                                if _cmp_excl_k_local:
                                    _cmp_overwrite["KNOWLEDGE"] = [
                                        _kk for _kk in (_cmp_data_tmp.get("KNOWLEDGE") or [])
                                        if _kk.get("RAG_NAME") not in _cmp_excl_k_local
                                    ]
                                if _cmp_excl_b_local:
                                    _cmp_overwrite["BOOK"] = [
                                        _bb for _bb in (_cmp_data_tmp.get("BOOK") or [])
                                        if _bb.get("RAG_NAME") not in _cmp_excl_b_local
                                    ]
                                _orig_query = _v2["prompt"]["query"]["input"]
                                _orig_situation = _v2["prompt"]["query"].get("situation", {})
                                _orig_template = _v2["prompt"]["prompt_template"]["setting"]

                                import DigiM_VAnalytics as _dmva_cmp
                                def _run_cmp():
                                    _, _, cmp_resp, cmp_model, _, cmp_know_ref = _dmva_cmp.genLLMAgentSimple(
                                        st.session_state.web_service, st.session_state.web_user,
                                        _sid, "Knowledge Explorer", _cmp_file, model_type="LLM", sub_seq=1,
                                        query=_orig_query, import_contents=[], situation=_orig_situation,
                                        overwrite_items=_cmp_overwrite, prompt_temp_cd=_orig_template,
                                        seq_limit="1", sub_seq_limit="0")
                                    vec_resp = dmu.embed_text(dmu.answer_body(_v2["response"]["text"]))
                                    vec_cmp = dmu.embed_text(cmp_resp)
                                    cmp_diff = dmu.calculate_cosine_distance(vec_resp, vec_cmp)
                                    exec_agent_name = dma.get_agent_item(_v2["setting"]["agent_file"], "DISPLAY_NAME")
                                    _, _, cmp_text, cmp_text_model, _, _ = dmt.compare_texts(
                                        st.session_state.web_service, st.session_state.web_user,
                                        exec_agent_name, dmu.answer_body(_v2["response"]["text"]), _cmp_agent, cmp_resp)
                                    st.session_state[f"_{key_prefix}_cmp_result"] = {
                                        "agent_file": _cmp_file, "agent": _cmp_agent, "model_name": cmp_model,
                                        "response": cmp_resp, "diff": round(cmp_diff, 3),
                                        "compare_text": cmp_text, "compare_model": cmp_text_model,
                                        "knowledge_rag": cmp_know_ref,
                                        "excluded_knowledge": _cmp_excl_k_local,
                                        "excluded_book": _cmp_excl_b_local}
                                _run_bg_task("compare", f"Running comparative analysis (Knowledge Explorer)", _run_cmp)
                                st.rerun()

                    # Compare results display
                    if st.session_state.get(f"_{key_prefix}_cmp_result"):
                        _cmp_r = st.session_state[f"_{key_prefix}_cmp_result"]
                        _cmp_excl_k_v = _cmp_r.get("excluded_knowledge") or []
                        _cmp_excl_b_v = _cmp_r.get("excluded_book") or []
                        _cmp_tags = []
                        if _cmp_excl_k_v:
                            _cmp_tags.append(f"-K:{','.join(_cmp_excl_k_v)}")
                        if _cmp_excl_b_v:
                            _cmp_tags.append(f"-B:{','.join(_cmp_excl_b_v)}")
                        _cmp_excl_suffix = f" | **Excluded:** {' / '.join(_cmp_tags)}" if _cmp_tags else ""
                        st.markdown(f"**Agent:** {_cmp_r.get('agent', '')} | **Model:** {_cmp_r.get('model_name', '')} | **Diff:** {_cmp_r.get('diff', '')}{_cmp_excl_suffix}")
                        st.markdown("")
                        st.markdown(_cmp_r.get("response", "").replace("\n", "<br>"), unsafe_allow_html=True)
                        if _cmp_r.get("compare_text"):
                            st.markdown(f"**Compare Text ({_cmp_r.get('compare_model', '')}):**")
                            st.markdown(_cmp_r["compare_text"].replace("\n", "<br>"), unsafe_allow_html=True)

                    # --- Knowledge Utility ---
                    # Single "Analytics Results - Knowledge Utility" button that
                    # dispatches on the ref type of this turn:
                    #   Vector (ChromaDB/PageIndex) -> the existing scatter plot
                    #   Graph                       -> the two Graph views
                    #                                  (retrieval / generation)
                    #                                  with the coverage-gap
                    #                                  overlay + node/edge tables
                    # Mixed refs (rare — same agent has both types) render both,
                    # Graph first because it's structurally more informative for
                    # per-turn analysis.
                    if st.session_state.get("allowed_analytics_knowledge", True):
                        _know_refs = _v2.get("response", {}).get("reference", {}).get("knowledge_rag", [])
                        _all_parsed = [_p for _p in (dmu.parse_log_template(rd) for rd in _know_refs) if "similarity_Q" in _p]
                        _ak_vec_refs   = [_p for _p in _all_parsed if str(_p.get("DB", "")).lower() != "graph"]
                        _ak_graph_refs = [_p for _p in _all_parsed if str(_p.get("DB", "")).lower() == "graph"]
                        if _ak_vec_refs or _ak_graph_refs:
                            st.markdown("---")
                            ak_col1, ak_col2, ak_col3 = st.columns(3)
                            # Controls are shown only when the corresponding
                            # branch is applicable; Graph views have no dim-
                            # reduction / normalization knobs (structural).
                            _ak_mode = None
                            _ak_dim = None
                            if _ak_vec_refs:
                                _ak_mode = ak_col2.radio(
                                    "Knowledge Utility:",
                                    ["Default", "Norm(All)", "Norm(Group)"],
                                    index=1, key=f"{key_prefix}_ak_mode",
                                )
                                _ak_dim_method = ak_col3.radio(
                                    "Dimension Reduction:",
                                    ["PCA", "t-SNE"], index=0,
                                    key=f"{key_prefix}_ak_dim",
                                )
                                _ak_dim_params = {}
                                if _ak_dim_method == "t-SNE":
                                    _ak_dim_params["perplexity"] = ak_col3.number_input(
                                        "t-SNE Perplexity:", value=40, step=1,
                                        key=f"{key_prefix}_ak_perp")
                                _ak_dim = {"method": _ak_dim_method, "params": _ak_dim_params}

                            if ak_col1.button("Analytics Results - Knowledge Utility", key=f"{key_prefix}_ak_run", disabled=bool(st.session_state._bg_task)):
                                # ---- Graph branch: replay retrieval + link response ----
                                if _ak_graph_refs:
                                    import DigiM_Graph as _dmg_gu
                                    _gu_agent_rags = [
                                        _kk for _kk in (_agent_data.get("KNOWLEDGE") or []) + (_agent_data.get("BOOK") or [])
                                        if _kk.get("RETRIEVER") == "Graph"
                                    ]
                                    _gu_by_name = {}
                                    for _gp in _ak_graph_refs:
                                        _gu_by_name.setdefault(_gp.get("rag", ""), []).append(_gp)
                                    _q_text = ((_v2.get("prompt", {}) or {}).get("query", {}) or {}).get("input", "") or ""
                                    _resp_text = dmu.answer_body((_v2.get("response", {}) or {}).get("text", "") or "")
                                    _gu_all = {}
                                    for _gu_rag_name in _gu_by_name.keys():
                                        _gu_rag_cfg = next(
                                            (_rr for _rr in _gu_agent_rags if _rr.get("RAG_NAME") == _gu_rag_name),
                                            None,
                                        )
                                        if _gu_rag_cfg is None:
                                            continue
                                        try:
                                            _gu_all[_gu_rag_name] = _dmg_gu.analyze_graph_usage(
                                                _q_text, _resp_text, _gu_rag_cfg,
                                            )
                                        except Exception as _gu_e:
                                            _gu_all[_gu_rag_name] = {"error": str(_gu_e)}
                                    st.session_state[f"_{key_prefix}_ak_graph_result"] = _gu_all
                                # ---- Vector branch: existing scatter analyzer ----
                                if _ak_vec_refs:
                                    import DigiM_VAnalytics as _dmva_ak
                                    _ref_ts = _v2.get("prompt", {}).get("timestamp", str(datetime.now()))
                                    _ak_title = f"KnowledgeExplorer_{_sid}"
                                    _ak_folder = st.session_state.get("_rag_analytics_folder", "")
                                    if not _ak_folder:
                                        _ak_folder = os.path.join(_ANALYTICS_BASE, f"analytics{datetime.now().strftime('%Y%m%d_%H%M%S')}")
                                        st.session_state._rag_analytics_folder = _ak_folder
                                    os.makedirs(_ak_folder, exist_ok=True)
                                    _ak_persona_resolved = _resolve_persona_for_analytics(
                                        _agent_file, _v2.get("setting") or {})
                                    _ak_exec_info_resolved = {
                                        "SERVICE_INFO": dict(st.session_state.web_service),
                                        "USER_INFO":    dict(st.session_state.web_user),
                                    }
                                    _ak_refs_local = list(_ak_vec_refs)
                                    _ak_mode_local = _ak_mode
                                    _ak_dim_local = _ak_dim
                                    def _run_ak():
                                        _r = _dmva_ak.analytics_knowledge(
                                            _agent_file, _ref_ts, _ak_title, _ak_refs_local,
                                            _ak_folder, _ak_mode_local, _ak_dim_local,
                                            persona=_ak_persona_resolved,
                                            exec_info=_ak_exec_info_resolved,
                                        )
                                        st.session_state[f"_{key_prefix}_ak_result"] = _r
                                    _run_bg_task("knowledge", "Analyzing knowledge utility (Knowledge Explorer)", _run_ak)
                                st.rerun()

                            # ---- Graph result rendering (Retrieval / Generation views) ----
                            _gu_result = st.session_state.get(f"_{key_prefix}_ak_graph_result") or {}
                            for _gu_rag_name, _gu_usage in _gu_result.items():
                                if not _gu_usage or _gu_usage.get("error"):
                                    if _gu_usage and _gu_usage.get("error"):
                                        st.warning(f"Graph usage analysis failed ({_gu_rag_name}): {_gu_usage['error']}")
                                    continue
                                import DigiM_GraphUtility as _dgu
                                _view_key_ui = st.radio(
                                    f"View ({_gu_rag_name}):",
                                    ["Retrieval view", "Generation view"],
                                    index=0, horizontal=True,
                                    key=f"{key_prefix}_gu_view_{_gu_rag_name}",
                                    help=(
                                        "Retrieval view: grey=all / blue=this-turn / skyblue=query-selected seeds. "
                                        "Generation view: frequency gradient (blue→skyblue) + red=surfaced in output but not retrieved (coverage gap)"
                                    ),
                                )
                                _view_key = "retrieval" if _view_key_ui == "Retrieval view" else "generation"
                                _svg = _dgu.render_usage_svg(_gu_usage, view=_view_key)
                                st.markdown(_svg, unsafe_allow_html=True)
                                _tables = _dgu.usage_tables(_gu_usage, view=_view_key)
                                _node_rows = _tables.get("nodes") or []
                                _edge_rows = _tables.get("edges") or []
                                _tc1, _tc2 = st.columns(2)
                                with _tc1:
                                    st.markdown("**Nodes**")
                                    if _node_rows:
                                        st.dataframe(pd.DataFrame(_node_rows),
                                                      hide_index=True, use_container_width=True)
                                    else:
                                        st.caption("_(none)_")
                                with _tc2:
                                    st.markdown("**Edges**")
                                    if _edge_rows:
                                        st.dataframe(pd.DataFrame(_edge_rows),
                                                      hide_index=True, use_container_width=True)
                                    else:
                                        st.caption("_(none)_")
                                if _view_key == "generation":
                                    _missed_n = len(_gu_usage.get("missed_nodes") or [])
                                    _missed_e = len(_gu_usage.get("missed_edges") or [])
                                    if _missed_n or _missed_e:
                                        st.warning(
                                            f"Red = surfaced in the output but not retrieved: "
                                            f"nodes {_missed_n} / edges {_missed_e}."
                                            " Consider tuning HOPS / EDGE_LIMIT / FANOUT_LIMIT / seed dictionary."
                                        )

                            # ---- Vector result rendering (unchanged behaviour) ----
                            if st.session_state.get(f"_{key_prefix}_ak_result"):
                                _ak_r = st.session_state[f"_{key_prefix}_ak_result"]
                                _ak_img_folder = st.session_state.get("_rag_analytics_folder", temp_folder_path)
                                if "image_files" in _ak_r:
                                    for _, _imgs in _ak_r["image_files"].items():
                                        for _img in _imgs:
                                            _img_path = os.path.join(_ak_img_folder, _img)
                                            if os.path.exists(_img_path):
                                                st.image(_img_path)
                                if "similarity_utility" in _ak_r:
                                    st.json(_ak_r["similarity_utility"])

            except Exception as e:
                st.caption(f"Failed to fetch Analytics: {e}")

        return _result["response"]

    st.subheader("Knowledge Explorer")

    # Handle the load request from the sidebar
    if st.session_state.get("_rag_load_folder"):
        _load_path = st.session_state._rag_load_folder
        st.session_state._rag_load_folder = None
        _loaded = _load_analysis_session(_load_path)
        if _loaded:
            st.session_state._rag_searched = True
            st.session_state._rag_loaded_collection = _loaded.get("collection", "")
            st.session_state._rag_loaded_type = _loaded.get("data_type", "ChromaDB")
            st.info(f"Loaded analysis session: {_loaded.get('created_at', '')} - {_loaded.get('collection', '')}")

    # Extract data sources from the selected agent's KNOWLEDGE/BOOK
    _agent_data = st.session_state.get("agent_data", {})

    # Compose the union of define_code from the selected personas (used by per-DATA FILTER in KNOWLEDGE)
    _persona_define_code = {}
    try:
        _sel_pids = list(st.session_state.get("selected_persona_ids") or [])
        if _sel_pids and st.session_state.get("selected_org"):
            _cands = dap.find_personas_by_org(
                st.session_state.selected_org,
                template_agent=st.session_state.get("agent_file"),
                persona_files=_agent_data.get("PERSONA_FILES") or None,
                source=_agent_data.get("PERSONA_SOURCE"),
            )
            _pid_map = {p["persona_id"]: p for p in _cands}
            for _pid in _sel_pids:
                _p = _pid_map.get(_pid)
                if not _p:
                    continue
                for _ck, _cv in (_p.get("define_code") or {}).items():
                    _vals = _cv if isinstance(_cv, list) else [_cv]
                    _cur = _persona_define_code.setdefault(_ck, [])
                    for _x in _vals:
                        if _x not in ("", None) and _x not in _cur:
                            _cur.append(_x)
    except Exception:
        _persona_define_code = {}

    _agent_db_names = set()
    _agent_pi_names = set()
    _agent_graph_names = set()
    _agent_graph_rags = []
    for _k in _agent_data.get("KNOWLEDGE", []) + _agent_data.get("BOOK", []):
        if _k.get("RETRIEVER") == "PageIndex":
            for _d in _k.get("DATA", []):
                if _d.get("DATA_TYPE") == "PAGE_INDEX":
                    _agent_pi_names.add(_d["DATA_NAME"])
        elif _k.get("RETRIEVER") == "Graph":
            _agent_graph_rags.append(_k)
            for _d in _k.get("DATA", []):
                if _d.get("DATA_TYPE") == "GRAPH":
                    _agent_graph_names.add(_d["DATA_NAME"])
        else:
            for _d in _k.get("DATA", []):
                _agent_db_names.add(_d.get("DATA_NAME", ""))

    # Filter the data-source list by the agent's settings
    _all_chroma = dmc.get_rag_list()
    _all_page_index = dmc.get_page_index_list()
    _chroma_list = [c for c in _all_chroma if c in _agent_db_names] if _agent_db_names else _all_chroma
    _page_index_names = [p for p in _all_page_index.keys() if p in _agent_pi_names] if _agent_pi_names else list(_all_page_index.keys())
    _page_index_dict = {k: v for k, v in _all_page_index.items() if k in _page_index_names} if _agent_pi_names else _all_page_index
    try:
        import DigiM_Graph as _dmg_list
        _all_graphs = _dmg_list.get_graph_list()
    except Exception:
        _all_graphs = []
    _graph_names = [g for g in _all_graphs if g in _agent_graph_names] if _agent_graph_names else _all_graphs

    # Toggle radio-button display based on which data-source types are present
    _has_vectordb = bool(_chroma_list)
    _has_pageindex = bool(_page_index_names)
    _has_graph = bool(_graph_names)
    _source_options = []
    if _has_vectordb:
        _source_options.append("Collection (VectorDB)")
    if _has_graph:
        _source_options.append("Graph")
    if _has_pageindex:
        _source_options.append("PageIndex")
    if not _source_options:
        st.info("The selected agent has no RAG data configured")
        return

    _source_type = st.radio("Data Source:", _source_options, horizontal=True, key="rag_source_type") if len(_source_options) > 1 else _source_options[0]

    # Graph view is a self-contained pane (usage overlays + tables) — render and exit.
    if _source_type == "Graph":
        _graph_utility_pane(_graph_names, _agent_graph_rags, _persona_define_code)
        return

    _is_page_index = (_source_type == "PageIndex")

    if _is_page_index:
        _selected_pi = st.selectbox("PageIndex:", _page_index_names, key="rag_pi_select")
        _selected_list = [f"[PageIndex] {_selected_pi}"]
    else:
        _selected_list = st.multiselect("Collection:", _chroma_list, default=[], key="rag_collection_chromadb")

    # Sort and stringify the selection (used as cache key). Persona selection is also part of the key so it re-fetches on change
    _persona_sig = str(sorted(st.session_state.get("selected_persona_ids") or []))
    _selected_key = str(sorted(_selected_list)) + "|persona:" + _persona_sig

    # Reset cache and search state when the Collection changes
    # (skipped when nothing is selected, a saved session is loaded, or a background task is running)
    _has_loaded = st.session_state.get("_rag_loaded_collection", "")
    _is_bg_running = bool(st.session_state.get("_bg_task"))
    if (_selected_key and _selected_key != "[]"
        and _selected_key != st.session_state.get("_rag_prev_collection")
        and not _has_loaded and not _is_bg_running):
        st.session_state._rag_prev_collection = _selected_key
        st.session_state._rag_searched = False
        st.session_state._rag_cached_data = None
        st.session_state._rag_cached_type = None
        st.session_state._rag_scatter_cache = None
        st.session_state._rag_cluster_cache = None
        st.session_state._rag_cluster_explanation = None
        st.session_state._rag_cluster_names = None
        st.session_state._rag_sensitivity = None
        st.session_state._rag_sensitivity_explanation = None
        st.session_state._rag_temporal = None
        st.session_state._rag_temporal_explanation = None
        st.session_state._rag_llm_response = None
        st.session_state._rag_report = None
        st.session_state._rag_cluster_expl_history = None
        st.session_state._rag_cluster_expl_sel = None
        st.session_state._rag_trend = None
        st.session_state._rag_trend_expl_history = None
        st.session_state._rag_trend_expl_sel = None
        st.session_state._rag_topic = None
        st.session_state._rag_topic_expl_history = None
        st.session_state._rag_topic_expl_sel = None
        st.session_state._rag_df_display = None
        st.session_state._rag_filterable_cols = None
        st.session_state._rag_disp_sig = None

    # If a loaded session exists, proceed even without a Collection selection
    if not _selected_list:
        _loaded_col = st.session_state.get("_rag_loaded_collection", "")
        if _loaded_col and st.session_state.get("_rag_cached_data") is not None:
            _selected_list = [_loaded_col] if isinstance(_loaded_col, str) else _loaded_col
            _selected_list = [s for s in ((_loaded_col.split(", ") if ", " in _loaded_col else [_loaded_col])) if s]
        else:
            return

    # Display name for the selection (used by reports etc.)
    _selected = ", ".join(_selected_list)

    # ===== PageIndex-only screen =====
    if _is_page_index:
        _pi_name = _selected_list[0].replace("[PageIndex] ", "")
        _pi_pages = _page_index_dict.get(_pi_name, [])
        _data_type = "PageIndex"

        if not _pi_pages:
            st.warning("There are 0 page entries.")
            return

        df = pd.DataFrame(_pi_pages)
        total_count = len(df)

        # Group pages by category for the interactive tree render below.
        _categories = {}
        for p in _pi_pages:
            cat = p.get("category", "Uncategorized")
            if cat not in _categories:
                _categories[cat] = []
            _categories[cat].append(p)

        # Set of IDs to highlight (set after sensitivity analysis).
        _highlight_ids = set()
        _pi_sens = st.session_state.get("_rag_pi_sensitivity")
        if _pi_sens and _pi_sens.get("pi_name") == _pi_name:
            _highlight_ids = set(_pi_sens.get("selected_ids", []))

        # Selected page (persisted across reruns so a click on any row
        # in the tree updates the right-hand viewer without losing the
        # rest of the tab's state). Default to the first page.
        _pi_sel_key = f"_pi_view_id_{_pi_name}"
        if _pi_sel_key not in st.session_state:
            st.session_state[_pi_sel_key] = _pi_pages[0]["id"]

        # ----- Two-column layout: clickable tree (left) + body viewer (right) -----
        _tree_col, _body_col = st.columns([1, 2])

        with _tree_col:
            st.subheader(f"Page Tree — {_pi_name} ({total_count} pages)")
            # Inject CSS that targets ALL buttons currently rendered on the
            # page. It only takes effect while the PageIndex tab is being
            # rendered (Streamlit rebuilds the DOM on every rerun, so this
            # style tag disappears when you switch tabs). We accept the
            # tradeoff that any other buttons rendered on THIS same tab
            # would also be left-aligned — there aren't any.
            # A long page title would otherwise run past the tree column and under
            # the body viewer, so the label is clipped with an ellipsis at whatever
            # width the column is actually rendered at (full title stays in `help`).
            st.markdown(
                """
                <style>
                div[data-testid="stButton"] > button {
                    text-align: left !important;
                    justify-content: flex-start !important;
                    padding: 3px 10px !important;
                    min-height: 28px !important;
                    height: auto !important;
                    line-height: 1.35 !important;
                    font-family: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace !important;
                    font-size: 12.5px !important;
                    white-space: pre !important;
                    overflow: hidden !important;
                }
                div[data-testid="stButton"] > button > div,
                div[data-testid="stButton"] > button p {
                    text-align: left !important;
                    justify-content: flex-start !important;
                    width: 100% !important;
                    min-width: 0 !important;
                    margin: 0 !important;
                    overflow: hidden !important;
                    text-overflow: ellipsis !important;
                }
                div[data-testid="stButton"] { margin-bottom: 2px !important; }
                </style>
                """,
                unsafe_allow_html=True,
            )
            _cats_order = list(_categories.keys())
            for _ci, cat in enumerate(_cats_order):
                pages = _categories[cat]
                st.markdown(f"**📂 {cat}**")
                _last_i = len(pages) - 1
                for _pi, p in enumerate(pages):
                    pid = str(p["id"])
                    title = str(p.get("title", ""))
                    _selected = (pid == st.session_state[_pi_sel_key])
                    _hi = pid in _highlight_ids
                    _branch = "└─" if _pi == _last_i else "├─"
                    _state = "●" if _selected else "○"
                    _hi_mark = " ▶" if _hi else "  "
                    _label = f"{_branch}{_hi_mark} {_state} [{pid}] {title}"
                    # Streamlit buttons preserve session state via the WebSocket
                    # (unlike <a href> navigation which broke cookie-based login).
                    if st.button(_label, key=f"pi_tree_btn_{_pi_name}_{pid}",
                                  use_container_width=True,
                                  help=f"[{pid}] {title}",
                                  type="primary" if _selected else "secondary"):
                        st.session_state[_pi_sel_key] = pid
                        st.rerun()

        with _body_col:
            st.subheader("Page Content")
            _pi_view_id = st.session_state[_pi_sel_key]
            _page_meta = next((p for p in _pi_pages if p["id"] == _pi_view_id), {})
            _page_path = os.path.join("user/common/rag/pages",
                                       _pi_name, f"{_pi_view_id}.md")
            _title = _page_meta.get("title", "")
            st.markdown(f"**[{_pi_view_id}] {_title}**")
            _meta_bits = []
            if _page_meta.get("category"):
                _meta_bits.append(f"category: {_page_meta['category']}")
            if _page_meta.get("timestamp"):
                _meta_bits.append(f"timestamp: {_page_meta['timestamp']}")
            if _page_meta.get("tags"):
                _meta_bits.append(f"tags: {', '.join(_page_meta['tags'])}")
            if _meta_bits:
                st.caption(" · ".join(_meta_bits))
            if os.path.exists(_page_path):
                try:
                    with open(_page_path, "r", encoding="utf-8") as _fh:
                        _page_body = _fh.read()
                    # Scroll container so long pages don't dominate the tab.
                    with st.container(height=600, border=True):
                        st.markdown(_page_body)
                except Exception as _pe:
                    st.warning(f"Failed to read page file {_page_path}: {_pe}")
            else:
                st.warning(f"Page file not found: {_page_path}")

        # Data list (kept as a compact tabular view below the tree)
        st.markdown("---")
        st.subheader("Data List")
        _list_cols = [c for c in df.columns if c not in ("sort_order",)]
        st.dataframe(df[_list_cols], hide_index=True, use_container_width=True, height=300)

        # PageIndex sensitivity analysis
        st.markdown("---")
        st.subheader("Page Sensitivity")
        _pi_query = st.text_input("Query:", placeholder="Enter a keyword or sentence to simulate page selection", key="rag_pi_sens_query")
        _pi_max = st.slider("Max Pages:", min_value=1, max_value=min(10, total_count), value=min(5, total_count), key="rag_pi_max")

        if _pi_query and st.button("Analyze", key="rag_pi_sens_run"):
            # Simulate page selection using the PageIndex search agent
            import DigiM_Tool as _dmt_pi
            with st.spinner("Simulating page selection..."):
                try:
                    _exec_info = {"SERVICE_INFO": st.session_state.web_service, "USER_INFO": st.session_state.web_user}
                    _support_agent = "agent_55PageIndexSearch.json"
                    _sel_ids = _dmt_pi.page_index_search(_exec_info, _support_agent, _pi_query, _pi_pages, _pi_max)
                    st.session_state._rag_pi_sensitivity = {
                        "pi_name": _pi_name,
                        "query": _pi_query,
                        "selected_ids": _sel_ids,
                    }
                    st.rerun()  # Re-render the tree with highlights
                except Exception as e:
                    st.warning(f"Error simulating page selection: {e}")

        # Sensitivity analysis result display
        if _pi_sens and _pi_sens.get("pi_name") == _pi_name:
            st.caption(f"Query: **{_pi_sens['query']}** -> Selected pages: **{', '.join(_pi_sens['selected_ids'])}**")
            _sel_pages = [p for p in _pi_pages if p["id"] in _pi_sens["selected_ids"]]
            if _sel_pages:
                st.dataframe(pd.DataFrame(_sel_pages), hide_index=True, use_container_width=True)

        # Ask Agent (for PageIndex)
        _pi_context = f"Answer the question using the following PageIndex data and analysis results.\n\nPageIndex: {_pi_name} ({total_count} pages)\n\nPage list:\n"
        for p in _pi_pages:
            _pi_context += f"- [{p['id']}] {p.get('title','')} ({p.get('category','')}) : {p.get('summary','')}\n"
        if _pi_sens and _pi_sens.get("pi_name") == _pi_name:
            _pi_context += f"\nSensitivity analysis result (Query: {_pi_sens['query']}):\nSelected pages: {', '.join(_pi_sens['selected_ids'])}\n"
        _ask_agent_ui(_pi_context, key_prefix="rag_pi")
        _show_ask_result(key_prefix="rag_pi")

        # Export Report (for PageIndex)
        st.markdown("---")
        st.subheader("Export Report")
        if st.button("Generate Report", key="rag_pi_gen_report"):
            _now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            _report = f"# Knowledge Explorer {_now}\n\n"
            _report += f"**Analysis date:** {_now}\n\n"
            _report += f"**Page count:** {total_count}\n\n"
            _report += "## Page Tree\n\n"
            for cat, pages in _categories.items():
                _report += f"### {cat}\n"
                for p in pages:
                    _report += f"- [{p['id']}] {p.get('title', '')}: {p.get('summary', '')}\n"
                _report += "\n"
            _pi_sens = st.session_state.get("_rag_pi_sensitivity")
            if _pi_sens and _pi_sens.get("pi_name") == _pi_name:
                _report += f"## Page Sensitivity\n\nQuery: {_pi_sens['query']}\n\n"
                _report += f"Selected pages: {', '.join(_pi_sens['selected_ids'])}\n\n"
            _pi_history = st.session_state.get("_rag_pi_ask_history", [])
            if _pi_history:
                _report += "## Ask Agent\n\n"
                for _h in _pi_history:
                    _report += f"**Q ({_h.get('timestamp','')}):** {_h.get('query','')}\n\n"
                    _report += f"**A ({_h.get('agent_name','')}):** {_h.get('response','')}\n\n---\n\n"
            _report += f"\n---\nGenerated: {_now}\n"
            st.session_state._rag_report = _report
            try:
                _saved_path = _save_analysis_session(f"[PageIndex] {_pi_name}")
                st.success(f"Generated report and saved the session: {_saved_path}")
            except Exception as e:
                st.success("Report generated")
                st.warning(f"Failed to save the session: {e}")

        if st.session_state.get("_rag_report"):
            _report_name = f"Knowledge_Explorer_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            st.download_button("Download (.md)", data=st.session_state._rag_report.encode("utf-8"),
                              file_name=f"{_report_name}.md", mime="text/markdown", key="rag_pi_dl_md")

        return  # PageIndex ends here (skip the ChromaDB code below)

    # ===== ChromaDB screen (Overall / Trend / Topic / Ask Agent layout) =====
    import DigiM_VAnalytics as dmva
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D as _L2D
    import base64 as _b64
    import io as _io
    import json as _json
    import re as _re

    _data_type = "ChromaDB"
    _MARKER_CHOICES = ["o", "s", "D", "^", "*", "P", "X", "v", "p", "h", "<", ">"]
    _FAR_FUTURE = datetime(2099, 12, 31).date()  # Upper cap for allowing future-dated inputs

    # Collection (DATA_NAME) -> RAG_NAME map (from the agent's KNOWLEDGE/BOOK)
    _col_to_rag_name = {}
    for _k in _agent_data.get("KNOWLEDGE", []) + _agent_data.get("BOOK", []):
        _rag_name_v = _k.get("RAG_NAME", "")
        if not _rag_name_v:
            continue
        for _d in _k.get("DATA", []):
            _dn = _d.get("DATA_NAME", "")
            if _dn:
                _col_to_rag_name[_dn] = _rag_name_v

    # Fetch data (use cache if present)

    # Collection (DATA_NAME) -> DATA entry (with FILTER) map
    _data_entry_map = {}
    for _kn_entry in _agent_data.get("KNOWLEDGE", []) + _agent_data.get("BOOK", []):
        for _dt_entry in _kn_entry.get("DATA", []):
            if _dt_entry.get("DATA_NAME"):
                _data_entry_map[_dt_entry["DATA_NAME"]] = _dt_entry
    _exec_info_ke = {"SERVICE_INFO": st.session_state.web_service, "USER_INFO": st.session_state.web_user}

    def _persona_where(_collection):
        """When a persona is selected, return the filtering where dict from that collection's DATA-FILTER (None if absent)."""
        if not _persona_define_code:
            return None
        _de = _data_entry_map.get(_collection)
        if not _de or "FILTER" not in _de:
            return None
        try:
            _wl = dmc._build_where_limitation(_de, _exec_info_ke, _persona_define_code)
        except Exception:
            return None
        if not _wl:
            return None
        return _wl[0] if len(_wl) == 1 else {"$and": _wl}

    if st.session_state.get("_rag_cached_data") is not None:
        df = st.session_state._rag_cached_data
        _data_type = st.session_state._rag_cached_type
        if "rag_name" not in df.columns and "_source" in df.columns:
            df = df.copy()
            df["rag_name"] = df["_source"].map(lambda s: _col_to_rag_name.get(s, s))
            st.session_state._rag_cached_data = df
    else:
        _all_raw_data = []
        for _sel in _selected_list:
            _col_data = dmc.get_rag_collection_data(_sel, where=_persona_where(_sel))
            _rn = _col_to_rag_name.get(_sel, _sel)
            for d in _col_data:
                d["_source"] = _sel
                d["rag_name"] = _rn
            _all_raw_data.extend(_col_data)
        if not _all_raw_data:
            st.warning("There are 0 data entries")
            return
        _has_pi = any(s.startswith("[PageIndex]") for s in _selected_list)
        _has_db = any(not s.startswith("[PageIndex]") for s in _selected_list)
        if _has_pi and _has_db:
            _data_type = "Mixed"
        elif _has_pi:
            _data_type = "PageIndex"
        df = pd.DataFrame(_all_raw_data)
        st.session_state._rag_cached_data = df
        st.session_state._rag_cached_type = _data_type

    total_count = len(df)

    # Cache df_display / filterable (avoids re-running list->str conversion every time; better UX)
    _disp_sig = (id(df), len(df), tuple(df.columns))
    if st.session_state.get("_rag_disp_sig") == _disp_sig and st.session_state.get("_rag_df_display") is not None:
        df_display = st.session_state._rag_df_display
        _filterable_cols = st.session_state._rag_filterable_cols
        _color_marker_cols = st.session_state.get("_rag_color_marker_cols") or _filterable_cols
    else:
        # Drop only vector embedding columns from df_display. We KEEP id /
        # key_text / value_text here because downstream code needs them:
        #   - `df["id"].isin(df_filtered["id"])` for scatter row selection
        #   - text search (`_search_text`) iterates every column of every row,
        #     including value_text / key_text
        #   - `_order_cols` references id explicitly
        # The filter picker excludes them separately via `_filter_exclude`.
        _exclude_cols = [c for c in df.columns if "vector_data" in c]
        df_display = df.drop(columns=_exclude_cols, errors="ignore")
        for c in df_display.columns:
            if df_display[c].apply(lambda x: isinstance(x, list)).any():
                df_display[c] = df_display[c].apply(lambda x: ", ".join(str(i) for i in x) if isinstance(x, list) else x)
        # Filter-eligibility exclusion list — columns that exist in df_display
        # for downstream joins/search but should NOT appear in the Filter Column
        # picker (uninteresting identifiers, long content, synthetic coords).
        _filter_exclude = {
            "id", "X1", "X2", "Cluster", "create_date_ts",
            "key_text", "value_text", "vector_data_key_text",
        }
        # dtype-agnostic eligibility: cast to str for nunique so mixed-type
        # columns from union-of-collections count consistently. The earlier
        # dtype=="object" check used to exclude numeric/boolean CSV fields and
        # collection-specific columns that pandas inferred as float64 because
        # of NaN in other selected collections.
        # `_filterable_cols`     — Filter Column picker only. Multiselect needs
        #                          tractable cardinality (<100 distinct values).
        # `_color_marker_cols`   — Color By / Marker By pickers. NO cardinality
        #                          gate: every CSV-defined `field_items` entry
        #                          should be selectable, even fields with many
        #                          unique values (matplotlib will cycle its
        #                          10-color / 12-marker palettes — visually busy
        #                          but never errors).
        _filterable_cols = []
        _color_marker_cols = []
        for c in df_display.columns:
            if c in _filter_exclude:
                continue
            col = df_display[c].dropna()
            if col.empty:
                continue
            try:
                n_unique = col.astype(str).nunique()
            except Exception:
                continue
            if n_unique <= 1:
                continue   # all rows the same → useless for both pickers
            _color_marker_cols.append(c)
            if n_unique < 100:
                _filterable_cols.append(c)
        st.session_state._rag_df_display = df_display
        st.session_state._rag_filterable_cols = _filterable_cols
        st.session_state._rag_color_marker_cols = _color_marker_cols
        st.session_state._rag_disp_sig = _disp_sig

    _has_date = "create_date" in df_display.columns
    _has_vectors = "vector_data_value_text" in df.columns and _data_type in ("ChromaDB", "Mixed")
    _has_rag = "rag_name" in df_display.columns
    _priority_cols = ["id", "db", "rag_name", "title", "create_date", "category", "Cluster", "X1", "X2", "key_text", "value_text"]
    _cat_color_map = {}
    try:
        _cmj = dmms.load("category_map") or dmu.read_json_file("sample_category_map.json", mst_folder_path)
        _cat_color_map = (_cmj or {}).get("CategoryColor", {})
    except Exception:
        _cat_color_map = {}

    def _order_cols(_dfx):
        _ep = [c for c in _priority_cols if c in _dfx.columns]
        _rm = sorted([c for c in _dfx.columns if c not in _priority_cols])
        return _dfx[_ep + _rm]

    def _png(fig):
        """Convert a fig to PNG bytes and close it (built once during compute to avoid re-render cost)."""
        buf = _io.BytesIO()
        fig.savefig(buf, format="png", dpi=140, bbox_inches="tight")
        plt.close(fig)
        return buf.getvalue()

    def _b64img(_pb):
        return f"![chart](data:image/png;base64,{_b64.b64encode(_pb).decode()})"

    def _rag_list(_dfx):
        if "rag_name" in _dfx.columns:
            return sorted(_dfx["rag_name"].dropna().astype(str).unique().tolist())
        return []

    def _scatter_png(_dfx, _color_col, _marker_col, _size_mode, _title, _period_from=None, _period_to=None):
        _dot = None
        if _size_mode == "Newer=Larger" and "create_date" in _dfx.columns:
            _d = pd.to_datetime(_dfx["create_date"], errors="coerce")
            if _d.notna().any():
                _mn = _d.min().timestamp()
                _mx = _d.max().timestamp()
                _rg = _mx - _mn if _mx > _mn else 1
                _dot = _d.apply(lambda x: 10 + 190 * ((x.timestamp() - _mn) / _rg) if pd.notna(x) else 10).values
        elif _size_mode == "Highlight Period" and "create_date" in _dfx.columns and _period_from is not None and _period_to is not None:
            _d = pd.to_datetime(_dfx["create_date"], errors="coerce")
            _in = (_d >= pd.Timestamp(_period_from)) & (_d <= pd.Timestamp(_period_to) + pd.Timedelta(days=1))
            _dot = _in.apply(lambda b: 200 if bool(b) else 20).values
        fig, ax = plt.subplots(figsize=(9, 6))
        _mk = {}
        if _marker_col != "(none)" and _marker_col in _dfx.columns:
            _mv = sorted(_dfx[_marker_col].dropna().unique())
            _mk = {v: _MARKER_CHOICES[i % len(_MARKER_CHOICES)] for i, v in enumerate(_mv)}
        _cm = {}
        if _color_col != "(none)" and _color_col in _dfx.columns:
            _cs = sorted(_dfx[_color_col].dropna().unique())
            _dc = plt.cm.get_cmap("tab10", max(len(_cs), 1))
            for i, c in enumerate(_cs):
                _cm[c] = _cat_color_map.get(c) or _dc(i)
        if _cm and _mk:
            for c in _cm:
                for mv, ms in _mk.items():
                    _m = (_dfx[_color_col] == c) & (_dfx[_marker_col] == mv)
                    if not _m.any():
                        continue
                    _s = _dot[_m.values] if _dot is not None else None
                    ax.scatter(_dfx.loc[_m, "X1"], _dfx.loc[_m, "X2"], color=_cm[c], s=_s, alpha=0.7, marker=ms)
        elif _cm:
            for c, col in _cm.items():
                _m = _dfx[_color_col] == c
                _s = _dot[_m.values] if _dot is not None else None
                ax.scatter(_dfx.loc[_m, "X1"], _dfx.loc[_m, "X2"], color=col, s=_s, alpha=0.7)
        elif _mk:
            for mv, ms in _mk.items():
                _m = _dfx[_marker_col] == mv
                _s = _dot[_m.values] if _dot is not None else None
                ax.scatter(_dfx.loc[_m, "X1"], _dfx.loc[_m, "X2"], s=_s, alpha=0.7, marker=ms)
        else:
            ax.scatter(_dfx["X1"], _dfx["X2"], s=_dot, alpha=0.7)
        _lh = []
        if _cm:
            _lh.append(_L2D([0], [0], linestyle="", label=f"[{_color_col}]"))
            for c, col in _cm.items():
                _lh.append(_L2D([0], [0], marker="o", linestyle="", color=col, markersize=8, label=str(c)[:20]))
        if _mk:
            _lh.append(_L2D([0], [0], linestyle="", label=f"[{_marker_col}]"))
            for mv, ms in _mk.items():
                _lh.append(_L2D([0], [0], marker=ms, linestyle="", color="dimgray", markersize=8, label=str(mv)[:20]))
        if _lh:
            ax.legend(handles=_lh, loc="upper left", bbox_to_anchor=(1, 1), fontsize=8)
        ax.set_title(_title)
        ax.grid(True)
        return _png(fig)

    def _build_cluster_cmap(_labels):
        _l = sorted(_labels)
        _cm = plt.cm.get_cmap("tab10", max(len(_l), 1))
        return {cl: ("gray" if cl < 0 else _cm(i)) for i, cl in enumerate(_l)}

    def _cluster_png(_dfc, _names_map, _title, _cmap_fixed=None):
        """Pass _cmap_fixed to plot with fixed colors (Total-based) so RAG NAMEs share colors."""
        fig, ax = plt.subplots(figsize=(8, 6))
        _present = sorted(_dfc["Cluster"].unique())
        _cc = _cmap_fixed if _cmap_fixed else _build_cluster_cmap(_present)

        def _lab(cl):
            if cl < 0:
                return "Noise"
            _nm = (_names_map or {}).get(str(int(cl))) or (_names_map or {}).get(int(cl))
            return f"C{int(cl)}: {str(_nm)[:10]}" if _nm else f"Cluster {int(cl)}"
        for cl in _present:
            _m = _dfc["Cluster"] == cl
            ax.scatter(_dfc.loc[_m, "X1"], _dfc.loc[_m, "X2"], color=_cc.get(cl, "gray"), alpha=0.7)
        _lh = [_L2D([0], [0], linestyle="", label="[Cluster]")]
        for cl in _present:
            _lh.append(_L2D([0], [0], marker="o", linestyle="", color=_cc.get(cl, "gray"), markersize=8, label=_lab(cl)))
        ax.legend(handles=_lh, loc="upper left", bbox_to_anchor=(1, 1), fontsize=8)
        ax.set_title(_title)
        ax.grid(True)
        return _png(fig)

    def _extra_filter_ui(_base_df, kp, with_period=True):
        """Additional filter within the Overall scope: RAG NAME / Collection / period. Returns (df_sub, description text)."""
        _sub = _base_df.copy()
        _desc = []
        _c1, _c2, _c3 = st.columns([1, 1, 1])
        if "rag_name" in _sub.columns:
            _ro = sorted(_sub["rag_name"].dropna().astype(str).unique().tolist())
            _rs = _c1.multiselect("RAG NAME:", _ro, default=[], key=f"{kp}_f_rag")
            if _rs:
                _sub = _sub[_sub["rag_name"].astype(str).isin(_rs)]
                _desc.append(f"RAG={','.join(_rs)}")
        _cf = "db" if "db" in _sub.columns else ("_source" if "_source" in _sub.columns else None)
        if _cf:
            _co = sorted(_sub[_cf].dropna().astype(str).unique().tolist())
            _cs2 = _c2.multiselect("Collection:", _co, default=[], key=f"{kp}_f_col")
            if _cs2:
                _sub = _sub[_sub[_cf].astype(str).isin(_cs2)]
                _desc.append(f"Col={','.join(_cs2)}")
        if with_period and "create_date" in _sub.columns:
            _dp = pd.to_datetime(_sub["create_date"], errors="coerce").dropna()
            if not _dp.empty:
                _mn = _dp.min().date()
                _mx = _dp.max().date()
                _pv = _c3.date_input("Period From/To:", value=(_mn, _mx), min_value=_mn, max_value=_FAR_FUTURE, key=f"{kp}_f_period")
                if isinstance(_pv, (list, tuple)) and len(_pv) == 2:
                    _pf, _pt = _pv
                    _dd = pd.to_datetime(_sub["create_date"], errors="coerce")
                    _sub = _sub[(_dd >= pd.Timestamp(_pf)) & (_dd <= pd.Timestamp(_pt) + pd.Timedelta(days=1))]
                    _desc.append(f"{_pf}-{_pt}")
        return _sub, (" / ".join(_desc) if _desc else "no filter")

    # =========================================================
    # 1. Overall
    # =========================================================
    st.markdown("---")
    st.subheader("Overall")

    _fc1, _fc2, _fc3 = st.columns(3)
    _filter_column = _fc1.selectbox("Filter Column:", ["(none)"] + _filterable_cols, key="rag_filter_col")
    _filter_values = []
    if _filter_column != "(none)":
        # Cast to str so the value picker handles numeric / boolean / mixed
        # collection-specific columns uniformly (sorted on mixed types raises
        # TypeError; the downstream isin() also matches as str — see below).
        _uv = sorted(df_display[_filter_column].dropna().astype(str).unique().tolist())
        _filter_values = _fc2.multiselect("Filter Value:", _uv, key="rag_filter_val")
    _search_text = _fc3.text_input("Text Search:", value="", placeholder="Supports wildcard *", key="rag_search_text")

    _exclude_private = False
    if "private" in df_display.columns:
        _exclude_private = st.checkbox("Exclude Private Data", value=True, key="rag_exclude_private")

    _date_from = None
    _date_to = None
    if _has_date:
        _dpall = pd.to_datetime(df_display["create_date"], errors="coerce").dropna()
        if not _dpall.empty:
            _mind = _dpall.min().date()
            _maxd = _dpall.max().date()
            _dc1, _dc2 = st.columns(2)
            _date_from = _dc1.date_input("Date From:", value=_mind, min_value=_mind, max_value=_FAR_FUTURE, key="rag_date_from")
            _date_to = _dc2.date_input("Date To:", value=_maxd, min_value=_mind, max_value=_FAR_FUTURE, key="rag_date_to")

    _s1, _s2, _s3, _s4 = st.columns([1, 1, 1, 1])
    _dim_method = _s1.radio("Dimension Reduction:", ["PCA", "t-SNE"], index=0, horizontal=True, key="rag_dim_method")
    _dim_params = {}
    if _dim_method == "t-SNE":
        _dim_params["perplexity"] = _s2.number_input("Perplexity:", value=30, step=1, key="rag_tsne_perp")
    # Color By / Marker By pull from the broader `_color_marker_cols` (no
    # cardinality cap). Every CSV field_items entry is selectable here — even
    # high-cardinality text fields. matplotlib cycles its 10-color / 12-marker
    # palettes when cardinality exceeds them; visually busy, never errors.
    _color_options = (["rag_name"] if "rag_name" in _color_marker_cols else []) + ["(none)"] + [c for c in _color_marker_cols if c != "rag_name"]
    if "rag_name" in _color_options:
        _cdef = _color_options.index("rag_name")
    elif "category" in _color_options:
        _cdef = _color_options.index("category")
    else:
        _cdef = _color_options.index("(none)")
    _color_col = _s3.selectbox("Color By:", _color_options, index=_cdef, key="rag_color_by")
    _marker_col = _s4.selectbox("Marker By:", ["(none)"] + [c for c in _color_marker_cols if c != _color_col], index=0, key="rag_marker_by")
    _s5, _s6 = st.columns([1, 1])
    _size_mode = _s5.radio("Dot Size:", ["Uniform", "Newer=Larger", "Highlight Period"], index=0, horizontal=True, key="rag_dot_size")
    _do_search = _s6.button("Search & Plot", key="rag_do_search", type="primary")
    # Sub-period for Highlight Period mode (specified within Date From-To). Only matching dots are drawn larger
    _hl_from = None
    _hl_to = None
    if _size_mode == "Highlight Period" and _has_date and _date_from is not None and _date_to is not None:
        _h1, _h2 = st.columns(2)
        _hl_from = _h1.date_input("Highlight Period From:", value=_date_from, min_value=_date_from, max_value=_date_to, key="rag_hl_from")
        _hl_to = _h2.date_input("Highlight Period To:", value=_date_to, min_value=_date_from, max_value=_date_to, key="rag_hl_to")

    if _do_search:
        st.session_state._rag_searched = True
        st.session_state._rag_scatter_cache = None
    if not st.session_state.get("_rag_searched", False):
        st.caption(f"**{_data_type}** | Total: **{total_count}** entries | Set conditions and press **Search & Plot** (no conditions = all entries)")
        return

    df_filtered = df_display.copy()
    if _exclude_private and "private" in df_filtered.columns:
        df_filtered = df_filtered[df_filtered["private"] != True]
    if _filter_column != "(none)" and _filter_values:
        # str-side match so the filter works regardless of the column's
        # underlying dtype (object / float / bool from mixed-collection unions).
        df_filtered = df_filtered[df_filtered[_filter_column].astype(str).isin(_filter_values)]
    if _date_from is not None and _date_to is not None and _has_date:
        _dd = pd.to_datetime(df_filtered["create_date"], errors="coerce")
        df_filtered = df_filtered[(_dd >= pd.Timestamp(_date_from)) & (_dd <= pd.Timestamp(_date_to) + pd.Timedelta(days=1))]
    if _search_text:
        _pat = _search_text if "*" in _search_text else f"*{_search_text}*"
        df_filtered = df_filtered[df_filtered.apply(
            lambda r: any(fnmatch.fnmatch(str(v).lower(), _pat.lower()) for v in r), axis=1)]
    df_filtered = _order_cols(df_filtered)
    filtered_count = len(df_filtered)
    st.caption(f"**{_data_type}** | Total: **{total_count}** entries | Filtered: **{filtered_count}** entries")

    if _do_search and _has_vectors and filtered_count >= 3:
        _dfs = df[df["id"].isin(df_filtered["id"])].copy()
        with st.spinner("Reducing dimensions + generating scatter plot..."):
            try:
                _dfr, _dinfo = dmva.reduce_dimensions(_dfs, method=_dim_method, params=_dim_params)
                if _marker_col != "(none)" and _marker_col not in _dfr.columns and _marker_col in _dfs.columns:
                    _dfr[_marker_col] = _dfr["id"].map(_dfs.set_index("id")[_marker_col])
                _ttl = f"{_dim_method} - {_selected} ({filtered_count} entries)\n{_dinfo}"
                _png_total = _scatter_png(_dfr, _color_col, _marker_col, _size_mode, _ttl, _hl_from, _hl_to)
                _png_rag = {}
                for _rn in _rag_list(_dfr):
                    _sr = _dfr[_dfr["rag_name"].astype(str) == _rn]
                    if len(_sr) >= 1:
                        _png_rag[_rn] = _scatter_png(_sr, _color_col, _marker_col, _size_mode, f"{_dim_method} - {_rn} ({len(_sr)} entries)", _hl_from, _hl_to)
                st.session_state._rag_scatter_cache = {
                    "df_reduced": _dfr, "dim_info": _dinfo, "dim_method": _dim_method,
                    "color_col": _color_col, "marker_col": _marker_col, "size_mode": _size_mode,
                    "hl_from": _hl_from, "hl_to": _hl_to,
                    "selected": _selected, "filtered_count": filtered_count,
                    "png_total": _png_total, "png_rag": _png_rag,
                }
            except Exception as e:
                st.warning(f"Failed to generate scatter plot: {e}")
                st.session_state._rag_scatter_cache = None

    _scc = st.session_state.get("_rag_scatter_cache")
    _has_scatter = bool(_scc and _scc.get("selected") == _selected)

    if _has_scatter:
        st.markdown("**Scatter Plot (Total):**")
        st.image(_scc["png_total"])
        if _scc.get("png_rag"):
            st.markdown("**Scatter Plot (per RAG NAME):**")
            for _rn, _pb in _scc["png_rag"].items():
                st.image(_pb)
        _dfr = _scc["df_reduced"]
        _df_show = _order_cols(df_filtered.merge(_dfr.set_index("id")[["X1", "X2"]], left_on="id", right_index=True, how="left"))
    else:
        if _has_vectors and filtered_count < 3:
            st.info("Scatter plot requires at least 3 rows after filtering")
        elif not _has_vectors:
            st.info("Vector data is unavailable; scatter plot was skipped")
        _df_show = df_filtered

    st.markdown("**Data list (coordinates are based on Total):**")
    st.dataframe(_df_show, hide_index=True, use_container_width=True, height=380)
    st.download_button("CSV Download", data=_df_show.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"rag_{_selected}.csv", mime="text/csv", key="rag_csv_dl")

    # ---- Clustering (apply the Total-defined clusters to each RAG NAME) ----
    if _has_scatter:
        st.markdown("####  Clustering")
        _cl1, _cl2, _cl3 = st.columns([1, 1, 1])
        _cl_method = _cl1.selectbox("Method:", ["K-Means", "DBSCAN", "Hierarchical"], key="rag_cl_method")
        _cl_params = {}
        if _cl_method in ["K-Means", "Hierarchical"]:
            _cl_params["n_clusters"] = _cl2.number_input("Clusters:", value=5, min_value=2, max_value=20, step=1, key="rag_cl_k")
        elif _cl_method == "DBSCAN":
            _aeps = dmva.estimate_dbscan_eps(_scc["df_reduced"], k=5)
            _cl_params["min_samples"] = _cl3.number_input("min_samples:", value=5, min_value=2, step=1, key="rag_cl_min")
            _cl_params["eps"] = _cl2.number_input(f"eps (auto={_aeps}):", value=_aeps, min_value=0.1, step=0.5, format="%.2f", key="rag_cl_eps")
        # Target period for clustering (further filter within Overall's Date From-To)
        _cl_period_from = None
        _cl_period_to = None
        if _has_date and _date_from is not None and _date_to is not None:
            _cp1, _cp2 = st.columns(2)
            _cl_period_from = _cp1.date_input("Cluster Period From:", value=_date_from, min_value=_date_from, max_value=_date_to, key="rag_cl_period_from")
            _cl_period_to = _cp2.date_input("Cluster Period To:", value=_date_to, min_value=_date_from, max_value=_date_to, key="rag_cl_period_to")

        if st.button("Run Clustering", key="rag_run_cluster"):
            _dfr = _scc["df_reduced"]
            _scope = _dfr[_dfr["id"].isin(df_filtered["id"])].copy()
            if _cl_period_from is not None and _cl_period_to is not None and "create_date" in _scope.columns:
                _dd = pd.to_datetime(_scope["create_date"], errors="coerce")
                _scope = _scope[(_dd >= pd.Timestamp(_cl_period_from)) & (_dd <= pd.Timestamp(_cl_period_to) + pd.Timedelta(days=1))]
            with st.spinner("Clustering..."):
                try:
                    # Cluster only on Total; each RAG NAME inherits Total's cluster assignment
                    _dft, _info = dmva.apply_clustering(_scope, method=_cl_method, params=_cl_params)
                    _cmap_fixed = _build_cluster_cmap(_dft["Cluster"].unique())
                    _png_t = _cluster_png(_dft, None, f"Clustering (Total): {_info}", _cmap_fixed)
                    _png_by = {}
                    _rag_dist = {}
                    if "rag_name" in _dft.columns:
                        for _rn in sorted(_dft["rag_name"].dropna().astype(str).unique()):
                            _sub = _dft[_dft["rag_name"].astype(str) == _rn]
                            if _sub.empty:
                                continue
                            _png_by[_rn] = _cluster_png(_sub, None, f"Clustering [RAG: {_rn}] (Total-based colors)", _cmap_fixed)
                            _rag_dist[_rn] = {str(int(k)): int(v) for k, v in
                                              _sub["Cluster"].value_counts().sort_index().items()}
                    st.session_state._rag_cluster_cache = {
                        "results": True, "selected": _selected, "method": _cl_method, "info": _info,
                        "total_df": _dft[["id", "Cluster", "X1", "X2"]].copy(),
                        "total_summary": dmva.build_cluster_summary(_dft),
                        "labels": sorted([int(c) for c in _dft["Cluster"].unique()]),
                        "rag_dist": _rag_dist, "png_total": _png_t, "png_by_rag": _png_by,
                        "period_from": _cl_period_from, "period_to": _cl_period_to,
                        "scope_count": int(len(_scope)),
                    }
                    st.session_state._rag_cluster_names = None
                except Exception as e:
                    st.warning(f"Clustering error: {e}")
                    st.session_state._rag_cluster_cache = None

        _clc = st.session_state.get("_rag_cluster_cache")
        if _clc and _clc.get("selected") == _selected and _clc.get("results"):
            _names = st.session_state.get("_rag_cluster_names") or {}
            _tdf = _clc.get("total_df")
            st.caption(f"**Total: {_clc.get('info','')}**")
            _pt = _clc.get("png_total")
            if _names and _tdf is not None:
                _pt = _cluster_png(_tdf, _names, f"Clustering (Total): {_clc.get('info','')}",
                                   _build_cluster_cmap(_clc.get("labels") or _tdf["Cluster"].unique()))
            if _pt is not None:
                st.image(_pt)
            if _tdf is not None:
                _cd = _tdf.groupby("Cluster").size().reset_index(name="count").sort_values("Cluster")
                st.dataframe(_cd, hide_index=True, use_container_width=True)
                _dfm = df_filtered.merge(_tdf.set_index("id")[["X1", "X2", "Cluster"]], left_on="id", right_index=True, how="left")
                st.dataframe(_order_cols(_dfm), hide_index=True, use_container_width=True, height=280)
            _by = _clc.get("png_by_rag") or {}
            if _by:
                st.markdown("**Per RAG NAME (Total-defined cluster colors applied, 2 columns):**")
                _items = list(_by.items())
                for _i in range(0, len(_items), 2):
                    _row = _items[_i:_i + 2]
                    _cols = st.columns(len(_row))
                    for _j, (_cv, _pb) in enumerate(_row):
                        _cols[_j].image(_pb, caption=f"RAG: {_cv}")

            def _cl_ctx():
                _cc = st.session_state.get("_rag_cluster_cache")
                if not _cc or not _cc.get("results"):
                    return ""
                _txt = ("Clustering result for RAG data \"" + _selected + "\".\n"
                        f"[Total clustering: {_cc.get('info','')}]\n{_cc.get('total_summary','')}\n")
                _rd = _cc.get("rag_dist") or {}
                if _rd:
                    _txt += "\n[Clusters contained per RAG_NAME (cluster number = count)]\n"
                    for _rn, _dist in _rd.items():
                        _txt += f"  {_rn}: " + ", ".join(f"C{k}={v}" for k, v in _dist.items()) + "\n"
                _ids = [c for c in (_cc.get("labels") or []) if c >= 0]
                _txt += (f"\nTarget cluster numbers: {_ids}\n"
                         "まずTotalで定義された各クラスターの特徴を解説し、"
                         "続いて各RAG_NAMEがどのクラスターを含むかを踏まえて解説してください。")  # the trailing JP block is the LLM prompt content (kept JP)
                return _txt

            def _cl_post(resp):
                _m = _re.search(r"```json\s*(\{.*?\})\s*```", resp, _re.DOTALL) or _re.search(r"(\{[^{}]*\})", resp, _re.DOTALL)
                if _m:
                    try:
                        _raw = _json.loads(_m.group(1))
                        st.session_state._rag_cluster_names = {str(k): str(v)[:10] for k, v in _raw.items()}
                    except Exception:
                        pass
                return _re.sub(r"```json\s*\{.*?\}\s*```\s*", "", resp, count=1, flags=_re.DOTALL).strip()

            _cl_disp = _explanation_block("_rag_cluster_expl", "Cluster Analyst KE", "agent_23DataAnalyst.json",
                                          _cl_ctx, "Clustering", "rag_cl", postprocess=_cl_post)
            st.session_state._rag_cluster_explanation = _cl_disp

    # =========================================================
    # 2. Trend
    # =========================================================
    st.markdown("---")
    st.subheader("Trend")
    if not _has_date:
        st.info("Trend is unavailable because create_date is missing")
    else:
        _df_trend, _trend_desc = _extra_filter_ui(df_filtered, "rag_trend")
        st.caption(f"Target: {_trend_desc} | {len(_df_trend)} entries")
        _t1, _t2, _t3 = st.columns([1, 1, 1])
        _tr_period = _t1.selectbox("Period:", ["month", "quarter", "year"], index=0, key="rag_trend_period")
        _tr_topn = _t2.slider("Keywords/period:", min_value=3, max_value=20, value=7, key="rag_trend_topn")
        _tr_cat_opts = _filterable_cols or ["(none)"]
        _tr_cat_def = _tr_cat_opts.index("category") if "category" in _tr_cat_opts else 0
        _tr_cat_col = _t3.selectbox("Category Column (bar-chart breakdown only):", _tr_cat_opts, index=_tr_cat_def, key="rag_trend_cat")

        if st.button("Analyze Trend", key="rag_run_trend"):
            with st.spinner("Running Trend analysis..."):
                try:
                    _groups = [("Total", _df_trend)]
                    for _rn in _rag_list(_df_trend):
                        _groups.append((_rn, _df_trend[_df_trend["rag_name"].astype(str) == _rn]))
                    _gres = []
                    _no_period = {}
                    for _gn, _gd in _groups:
                        _cp, _kw, _sm = dmva.temporal_analysis(_gd, period=_tr_period,
                                                               top_n_keywords=_tr_topn, category_col=_tr_cat_col)
                        _per, _bck, _nop = dmva.temporal_keywords_by_category(
                            _gd, category_col=None, period=_tr_period, top_n=30)
                        if _nop:
                            for _k2, _v2 in _nop.items():
                                _no_period[f"{_gn}:{_k2}" if _gn != "Total" else _k2] = _v2
                        _wcmap = _bck.get("(all)", {})
                        # Bar chart (composition over time)
                        _bar_png = None
                        if _cp is not None and not _cp.empty:
                            _cols = [_cat_color_map.get(c) for c in _cp.columns]
                            figb, axb = plt.subplots(figsize=(11, 4))
                            _cp.plot(kind="bar", stacked=True, ax=axb,
                                     color=_cols if all(_cols) else None, alpha=0.85)
                            axb.set_title(f"{_tr_cat_col} composition over time ({_tr_period}) - {_gn}")
                            axb.set_ylabel("Count")
                            axb.legend(loc="upper left", bbox_to_anchor=(1, 1), fontsize=7)
                            plt.xticks(rotation=45, ha="right")
                            plt.tight_layout()
                            _bar_png = _png(figb)
                        # Word cloud (Period descending)
                        _wc_list = []
                        for _p in sorted(_per, reverse=True):
                            _fr = _wcmap.get(_p)
                            if not _fr:
                                continue
                            _wf = dmva.make_wordcloud_figure(_fr, title=str(_p), width=320, height=220)
                            if _wf is not None:
                                _wc_list.append((str(_p), _png(_wf)))
                        # Keyword table (Period descending)
                        _kw_rows = []
                        if _kw is not None and not _kw.empty:
                            _kw_rows = _kw.sort_values("period", ascending=False).to_dict(orient="records")
                        _gres.append({"name": _gn, "bar_png": _bar_png, "wc": _wc_list,
                                      "kw_rows": _kw_rows, "summary": _sm or ""})
                    st.session_state._rag_trend = {
                        "groups": _gres, "no_period": _no_period, "period": _tr_period,
                        "category_col": _tr_cat_col, "desc": _trend_desc,
                    }
                except Exception as e:
                    st.warning(f"Trend analysis error: {e}")

        _tr = st.session_state.get("_rag_trend")
        if _tr and _tr.get("groups"):
            if _tr.get("no_period"):
                st.warning("RAG data without period info (create_date): "
                           + ", ".join(f"{k}: {v}" for k, v in _tr["no_period"].items())
                           + " (no time-related info)")
            for _g in _tr["groups"]:
                st.markdown(f"##### [{_g['name']}]")
                if _g.get("bar_png") is not None:
                    st.image(_g["bar_png"])
                if _g.get("kw_rows"):
                    st.dataframe(pd.DataFrame(_g["kw_rows"]), hide_index=True, use_container_width=True, height=180)
                _wc = _g.get("wc") or []
                if _wc:
                    for _i in range(0, len(_wc), 4):
                        _chunk = _wc[_i:_i + 4]
                        _cols = st.columns(4)
                        for _j, (_pl, _pb) in enumerate(_chunk):
                            _cols[_j].image(_pb, caption=_pl)

            # Optional focus period for the Trend explanation: when set, focuses the narrative on that sub-period
            _tr_focus_on = st.checkbox("Specify a focus period (off = full-range narrative + future-topic estimation)", value=False, key="rag_trend_focus_on")
            _tr_focus_from = None
            _tr_focus_to = None
            if _tr_focus_on and _has_date and _date_from is not None and _date_to is not None:
                _fc1, _fc2 = st.columns(2)
                _tr_focus_from = _fc1.date_input("Focus Period From:", value=_date_from, min_value=_date_from, max_value=_FAR_FUTURE, key="rag_trend_focus_from")
                _tr_focus_to = _fc2.date_input("Focus Period To:", value=_date_to, min_value=_date_from, max_value=_FAR_FUTURE, key="rag_trend_focus_to")

            def _tr_ctx():
                _t = st.session_state.get("_rag_trend")
                if not _t or not _t.get("groups"):
                    return ""
                _x = f"Per-period keyword aggregation for RAG data \"{_selected}\" (Total and per RAG_NAME).\n"
                for _g in _t["groups"]:
                    if _g.get("summary"):
                        _x += f"\n[{_g['name']}]\n{_g['summary']}\n"
                if _tr_focus_from is not None and _tr_focus_to is not None:
                    _x += (f"\n【解説の対象期間】 {_tr_focus_from} - {_tr_focus_to}\n"
                           "上記の全体期間データを背景としつつ、特に「解説の対象期間」に該当する期間の"
                           "特徴・話題・変化を中心に【概要】を記述してください。"
                           "【今後のトピック推定】は対象期間以降の見通しとして提示してください。\n")  # LLM prompt content (kept JP)
                return _x

            _tr_disp = _explanation_block("_rag_trend_expl", "Trend Analyst", "agent_23DataAnalyst.json",
                                          _tr_ctx, "Trend", "rag_trend")
            st.session_state._rag_temporal_explanation = _tr_disp

    # =========================================================
    # 3. Topic
    # =========================================================
    st.markdown("---")
    st.subheader("Topic")
    if not _has_scatter:
        st.info("Please run Search & Plot (scatter generation) in Overall first")
    else:
        _df_topic, _topic_desc = _extra_filter_ui(df_filtered, "rag_topic")
        st.caption(f"Target: {_topic_desc} | {len(_df_topic)} entries")
        _topic_query = st.text_input("Query:", placeholder="Enter a keyword or sentence to analyze knowledge response", key="rag_topic_query")
        _p1, _p2, _p3 = st.columns([1, 1, 1])
        _tp_period = _p1.selectbox("Period:", ["month", "quarter", "year"], index=0, key="rag_topic_period")
        _tp_topn = _p2.slider("Top N:", min_value=5, max_value=100, value=30, key="rag_topic_topn")
        _tp_bonus = _p3.number_input("Date Bonus (0=off):", value=0.0, min_value=0.0, max_value=1.0,
                                     step=0.1, format="%.1f", key="rag_topic_bonus")
        _tp_bf = _tp_bt = None
        if _tp_bonus > 0 and "create_date" in _df_topic.columns:
            _bdp = pd.to_datetime(_df_topic["create_date"], errors="coerce").dropna()
            if not _bdp.empty:
                _bmin = _bdp.min().date()
                _bmax = _bdp.max().date()
                _bv = st.date_input("Bonus Period From/To:", value=(_bmin, _bmax),
                                    min_value=_bmin, max_value=_FAR_FUTURE, key="rag_topic_bonus_period")
                if isinstance(_bv, (list, tuple)) and len(_bv) == 2:
                    _tp_bf, _tp_bt = _bv

        if _topic_query and st.button("Analyze Topic", key="rag_run_topic"):
            _dfr = _scc["df_reduced"]
            _dfsens = df[df["id"].isin(_df_topic["id"])].copy()
            _dfsens = _dfsens.merge(_dfr.set_index("id")[["X1", "X2"]], left_on="id", right_index=True, how="left")
            with st.spinner("Computing similarity..."):
                try:
                    _rank, _ = dmva.sensitivity_analysis(
                        _dfsens, _topic_query, top_n=max(_tp_topn, len(_dfsens)),
                        date_from=_tp_bf, date_to=_tp_bt, date_bonus=_tp_bonus)
                    _grp = [("Total", _rank)]
                    for _rn in _rag_list(_rank):
                        _grp.append((_rn, _rank[_rank["rag_name"].astype(str) == _rn]))
                    _tgres = []
                    for _gn, _gr in _grp:
                        _gr_top = _gr.head(_tp_topn)
                        # Count (bars) + score (line: sum/avg/max) by Period
                        _pst = dmva.topic_period_stats(_gr, period=_tp_period)
                        _chart_png = None
                        if _pst is not None and not _pst.empty:
                            _xs = _pst["period"].astype(str).tolist()
                            figc, axc = plt.subplots(figsize=(11, 4))
                            axc.bar(_xs, _pst["count"], color="steelblue", alpha=0.75, label="count")
                            axc.set_ylabel("Count")
                            axc.set_xticks(range(len(_xs)))
                            axc.set_xticklabels(_xs, rotation=45, ha="right")
                            ax2 = axc.twinx()
                            ax2.plot(_xs, _pst["score_sum"], color="crimson", marker="o", label="score sum")
                            ax2.plot(_xs, _pst["score_avg"], color="darkorange", marker="s", label="score avg")
                            ax2.plot(_xs, _pst["score_max"], color="green", marker="^", label="score max")
                            ax2.set_ylabel("Score (smaller = stronger relevance)")
                            _l1, _b1 = axc.get_legend_handles_labels()
                            _l2, _b2 = ax2.get_legend_handles_labels()
                            axc.legend(_l1 + _l2, _b1 + _b2, loc="upper left", bbox_to_anchor=(1.07, 1), fontsize=8)
                            axc.set_title(f"Count & similarity score ({_tp_period}) - {_gn}")
                            plt.tight_layout()
                            _chart_png = _png(figc)
                        # Scatter: full population in gray + selected (shaded by score)
                        _pop = _dfr[_dfr["id"].isin(_gr["id"])] if _gn != "Total" else _dfr[_dfr["id"].isin(_rank["id"])]
                        _sc_png = None
                        if "X1" in _gr.columns:
                            figt, axt = plt.subplots(figsize=(9, 6))
                            axt.scatter(_pop["X1"], _pop["X2"], color="lightgray", alpha=0.3, s=12)
                            _smin = _gr_top["score"].min() if not _gr_top.empty else 0
                            _smax = _gr_top["score"].max() if not _gr_top.empty else 1
                            _srng = (_smax - _smin) if _smax > _smin else 1.0
                            for _, _rw in _gr_top.iterrows():
                                if pd.isna(_rw.get("X1")) or pd.isna(_rw.get("X2")):
                                    continue
                                _a = float(0.95 - 0.55 * ((_rw["score"] - _smin) / _srng))
                                _mk = "D" if _rw.get("bonus_applied") else "o"
                                axt.scatter([_rw["X1"]], [_rw["X2"]], color="#1565C0", alpha=_a, s=70,
                                            edgecolors="black", linewidths=0.5, marker=_mk)
                            axt.set_title(f"Topic: \"{_topic_query}\" [{_gn}] (Top {len(_gr_top)})")
                            axt.grid(True)
                            _sc_png = _png(figt)
                        _cols_t = [c for c in ["score", "cos_distance", "bonus_applied", "id", "rag_name",
                                               "title", "create_date", "X1", "X2", "value_text"] if c in _gr_top.columns]
                        _tgres.append({"name": _gn, "chart_png": _chart_png, "scatter_png": _sc_png,
                                       "rows": _gr_top[_cols_t].to_dict(orient="records"),
                                       "cols": _cols_t, "n": len(_gr)})
                    st.session_state._rag_topic = {
                        "groups": _tgres, "query": _topic_query, "selected": _selected,
                        "desc": _topic_desc, "period": _tp_period,
                    }
                except Exception as e:
                    st.warning(f"Topic analysis error: {e}")

        _tp = st.session_state.get("_rag_topic")
        if _tp and _tp.get("selected") == _selected and _tp.get("groups"):
            st.caption(f"Query: **{_tp['query']}** | {_tp.get('desc','')}")
            for _g in _tp["groups"]:
                st.markdown(f"##### [{_g['name']}] (top {len(_g['rows'])} of {_g['n']})")
                if _g.get("chart_png") is not None:
                    st.image(_g["chart_png"])
                if _g.get("scatter_png") is not None:
                    st.image(_g["scatter_png"])
                if _g.get("rows"):
                    st.dataframe(pd.DataFrame(_g["rows"]), hide_index=True, use_container_width=True, height=240)

            def _tp_ctx():
                _t = st.session_state.get("_rag_topic")
                if not _t or not _t.get("groups"):
                    return ""
                _x = (f"Knowledge-response (similarity) analysis for query \"{_t['query']}\".\n"
                      "Total全体と各RAG_NAMEそれぞれについて、この入力に反応しそうな知識の特徴・傾向を"
                      "分かりやすく語ってください。\n")  # LLM prompt content (kept JP)
                for _g in _t["groups"]:
                    _x += f"\n\n[{_g['name']}] top {len(_g['rows'])}:\n"
                    for _r in _g["rows"][:12]:
                        _x += f"  score={_r.get('score','')} {_r.get('title','')}: {str(_r.get('value_text',''))[:80]}\n"
                return _x

            _tp_disp = _explanation_block("_rag_topic_expl", "Sensitivity Analyst", "agent_23DataAnalyst.json",
                                          _tp_ctx, "Topic", "rag_topic")
            st.session_state._rag_sensitivity_explanation = _tp_disp

    # =========================================================
    # 4. Ask Agent
    # =========================================================
    st.markdown("---")
    _summary_lines = [f"以下のRAGデータと分析結果を踏まえて質問に回答してください。\n\nRAGデータ: {_selected} (filtered: {filtered_count} / total: {total_count})"]  # LLM prompt prefix (kept JP)
    _df_for_llm = df_filtered.drop(columns=[c for c in df_filtered.columns if "vector" in c], errors="ignore")
    for col in _filterable_cols[:5]:
        if col in _df_for_llm.columns:
            _vc = _df_for_llm[col].value_counts().head(10).to_dict()
            if _vc:
                _summary_lines.append(f"\n[Distribution of {col}]\n" + "\n".join(f"  {k}: {v}" for k, v in _vc.items()))
    _sample_n = min(30, len(_df_for_llm))
    _summary_lines.append(f"\n[Data (first {_sample_n} rows)]\n{_df_for_llm.head(_sample_n).to_csv(index=False)}")
    if st.session_state.get("_rag_cluster_explanation"):
        _summary_lines.append(f"\n[Clustering explanation]\n{st.session_state._rag_cluster_explanation[:600]}")
    if st.session_state.get("_rag_temporal_explanation"):
        _summary_lines.append(f"\n[Trend explanation]\n{st.session_state._rag_temporal_explanation[:600]}")
    if st.session_state.get("_rag_sensitivity_explanation"):
        _summary_lines.append(f"\n[Topic explanation]\n{st.session_state._rag_sensitivity_explanation[:600]}")
    _chromadb_context = "\n".join(_summary_lines)
    _ask_agent_ui(_chromadb_context, key_prefix="rag")
    _chromadb_response = _show_ask_result(key_prefix="rag")
    if _chromadb_response:
        st.session_state._rag_llm_response = _chromadb_response

    # =========================================================
    # Export Report
    # =========================================================
    st.markdown("---")
    st.subheader("Export Report")
    if st.button("Generate Report", key="rag_gen_report"):
        _now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        _report = f"# Knowledge Explorer {_now}\n\n"
        _report += f"**Target data:** {_selected}\n\n"
        _report += f"**Row count:** filtered {filtered_count} / total {total_count}\n\n"

        _scc = st.session_state.get("_rag_scatter_cache")
        if _scc and _scc.get("selected") == _selected:
            _report += "## Overall - Scatter Plot\n\n### Total\n\n" + _b64img(_scc["png_total"]) + "\n\n"
            for _rn, _pb in (_scc.get("png_rag") or {}).items():
                _report += f"### RAG: {_rn}\n\n" + _b64img(_pb) + "\n\n"
        _clc = st.session_state.get("_rag_cluster_cache")
        if _clc and _clc.get("selected") == _selected and _clc.get("results"):
            _report += "## Overall - Clustering\n\n"
            if _clc.get("png_total") is not None:
                _report += "### Total\n\n" + _b64img(_clc["png_total"]) + "\n\n"
            for _cv, _pb in (_clc.get("png_by_rag") or {}).items():
                _report += f"### RAG: {_cv}\n\n" + _b64img(_pb) + "\n\n"
        _ch = st.session_state.get("_rag_cluster_expl_history") or []
        _cs = st.session_state.get("_rag_cluster_expl_sel")
        if _ch:
            _ci = _cs if (_cs is not None and 0 <= _cs < len(_ch)) else len(_ch) - 1
            _report += f"### Clustering explanation ({_ch[_ci]['timestamp']} / {_ch[_ci]['agent']})\n\n{_ch[_ci]['response']}\n\n"
        _trr = st.session_state.get("_rag_trend")
        if _trr and _trr.get("groups"):
            _report += "## Trend\n\n"
            if _trr.get("no_period"):
                _report += "**Without period info:** " + ", ".join(f"{k}:{v}" for k, v in _trr["no_period"].items()) + "\n\n"
            for _g in _trr["groups"]:
                _report += f"### {_g['name']}\n\n"
                if _g.get("bar_png") is not None:
                    _report += _b64img(_g["bar_png"]) + "\n\n"
                for _pl, _pb in (_g.get("wc") or []):
                    _report += f"*{_pl}* " + _b64img(_pb) + "\n\n"
        _th = st.session_state.get("_rag_trend_expl_history") or []
        _ts = st.session_state.get("_rag_trend_expl_sel")
        if _th:
            _ti = _ts if (_ts is not None and 0 <= _ts < len(_th)) else len(_th) - 1
            _report += f"### Trend explanation ({_th[_ti]['timestamp']} / {_th[_ti]['agent']})\n\n{_th[_ti]['response']}\n\n"
        _tpr2 = st.session_state.get("_rag_topic")
        if _tpr2 and _tpr2.get("selected") == _selected and _tpr2.get("groups"):
            _report += f"## Topic\n\nQuery: {_tpr2.get('query','')}\n\n"
            for _g in _tpr2["groups"]:
                _report += f"### {_g['name']}\n\n"
                if _g.get("chart_png") is not None:
                    _report += _b64img(_g["chart_png"]) + "\n\n"
                if _g.get("scatter_png") is not None:
                    _report += _b64img(_g["scatter_png"]) + "\n\n"
        _ph = st.session_state.get("_rag_topic_expl_history") or []
        _ps = st.session_state.get("_rag_topic_expl_sel")
        if _ph:
            _pi = _ps if (_ps is not None and 0 <= _ps < len(_ph)) else len(_ph) - 1
            _report += f"### Topic explanation ({_ph[_pi]['timestamp']} / {_ph[_pi]['agent']})\n\n{_ph[_pi]['response']}\n\n"
        if st.session_state.get("_rag_llm_response"):
            _report += "## Ask Agent\n\n" + st.session_state._rag_llm_response + "\n\n"
        _report += f"\n---\nGenerated: {_now}\n"
        st.session_state._rag_report = _report
        try:
            _saved_path = _save_analysis_session(_selected)
            st.success(f"Generated report and saved the session: {_saved_path}")
        except Exception as e:
            st.success("Report generated")
            st.warning(f"Failed to save the session: {e}")

    if st.session_state.get("_rag_report"):
        _report_name = f"Knowledge_Explorer_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        st.download_button("Download (.md)", data=st.session_state._rag_report.encode("utf-8"),
                          file_name=f"{_report_name}.md", mime="text/markdown", key="rag_dl_md")

### Scheduler screen ###
def _scheduler_view():
    """General scheduler management screen. Job list + add/edit + Run Now + Reload."""
    import DigiM_Scheduler as _dmsch
    import DigiM_ScheduledJobs as _dmsj

    st.subheader("Scheduler")
    st.caption("Register, edit, and immediately run background jobs. Press **Reload Schedulers** after changes to apply them.")

    # Control row
    _ctl1, _ctl2, _ctl3 = st.columns([1, 1, 4])
    if _ctl1.button("Reload Schedulers", key="sch_reload"):
        try:
            _r = _dmsch.reload()
            st.session_state.sidebar_message = (f"Reload requested: {_r.get('note')}" if _r.get("requested")
                                                else f"Reloaded. started={_r.get('started')}")
        except Exception as e:
            st.session_state.sidebar_message = f"Reload failed: {e}"
        st.rerun()
    if _ctl2.button("Add New Job", key="sch_add_new"):
        st.session_state._sch_edit_id = "__new__"
        st.rerun()

    _status = _dmsch.get_status()
    if not _status.get("enabled", True):
        _ctl3.caption("Scheduler is off in this process (SCHEDULER_ENABLE=N). Run Now still works here.")
    elif not _status.get("leader", True):
        _ctl3.caption("The scheduler runs in another process on this host; Reload asks it to re-read the jobs. "
                      "Run Now runs the job here.")
    else:
        _ctl3.caption(f"scheduler running: **{_status.get('running')}** / active job_ids: {_status.get('active_job_ids')}")

    st.markdown("---")

    # List
    _jobs = _dmsj.load_all()
    if not _jobs:
        st.info("No jobs registered yet. Add one from **Add New Job**.")
    for _ji, _j in enumerate(_jobs):
        # Index-suffixed so a job saved without an id (or a duplicate)
        # cannot collide with another job's widget keys.
        _jid = f'{_j.get("job_id") or "noid"}_{_ji}'
        _chain = " → ".join(_s["kind"] for _s in _dmsj.job_steps(_j))
        _label = (f"**{_j.get('name') or '(no name)'}** — `{_chain}` / "
                  f"{_dmsch.describe_schedule(_j.get('cron'), _j.get('timezone', ''))} / "
                  f"enabled={_j.get('enabled')}")
        with st.expander(_label, expanded=False):
            _col1, _col2 = st.columns(2)
            _col1.write(f"job_id: `{_j.get('job_id')}`")
            _col1.write(f"owner: `{_j.get('owner_user_id')}`")
            _col1.write(f"last_run: `{_j.get('last_run') or '-'}`")
            _status_val = _j.get("last_status") or "-"
            _col2.write(f"last_status: **{_status_val}**")
            if _j.get("last_session_id"):
                _col2.write(f"last_session_id: `{_j.get('last_session_id')}`")
            # One detail block per agent_run step; a workflow can hold several.
            _agent_steps = [_s for _s in _dmsj.job_steps(_j) if _s["kind"] == "agent_run"]
            for _si, _astep in enumerate(_agent_steps):
                _p = _astep["params"]
                _ad = _p.get("api_delivery") or {}
                if _ad.get("enabled"):
                    _col2.write("API delivery: `"
                                + ("input and response" if _ad.get("content") == "pair" else "response only")
                                + "`" + (f" via `{_ad['service_id']}`" if _ad.get("service_id") else ""))
                if len(_agent_steps) > 1:
                    _col2.write(f"**agent_run #{_si + 1}**")
                _t = _p.get("target") or {}
                _m = _p.get("message") or {}
                _col2.write(f"agent: `{_p.get('agent_file')}` / engine=`{_p.get('engine') or '(default)'}`")
                _t_mode_v = _t.get("mode") or "new"
                _t_desc = _t_mode_v
                if _t_mode_v == "selected":
                    _t_desc += f" ({len(_t.get('session_ids') or [])} session(s))"
                elif _t_mode_v == "new":
                    _t_desc += f" (x{_t.get('new_count') or 1}"
                    _t_desc += f", owner={_t.get('user_id')}" if _t.get("user_id") else ""
                    _t_desc += ")"
                elif _t.get("filter"):
                    _t_desc += f" filter={_t.get('filter')}"
                _msg_v = _m.get("mode") or "generated"
                if _p.get("per_session"):
                    _msg_v += " (per session)"
                _col2.write(f"target: `{_t_desc}` / message: `{_msg_v}`")
                if _t_mode_v != "new":
                    _col2.write(f"keep in memory: `{_p.get('save_to_memory', True)}`")
                _body = _p.get("user_input") or _m.get("text") or _m.get("prompt") or ""
                if _body:
                    st.text_area("prompt / message", value=_body, height=80, disabled=True,
                                 key=f"sch_view_ui_{_jid}_{_si}")
            if _agent_steps:
                _lp = _j.get("last_push") or {}
                if _lp:
                    st.caption(
                        f"last push {_lp.get('at','')}: delivered "
                        f"{len(_lp.get('delivered') or [])}/{_lp.get('targets', 0)}"
                        + (f", failed {len(_lp.get('failed') or [])}" if _lp.get("failed") else ""))
                    if _lp.get("failed"):
                        with st.expander("Failed deliveries", expanded=False):
                            st.json(_lp.get("failed"))
                    _la = _lp.get("api")
                    if _la:
                        st.caption(
                            f"API delivery: sent {len(_la.get('sent') or [])}, "
                            f"failed {len(_la.get('failed') or [])}, "
                            f"no endpoint {len(_la.get('no_endpoint') or [])} "
                            f"({_la.get('batches', 0)} request(s))")
                        if _la.get("failed") or _la.get("no_endpoint"):
                            with st.expander("API delivery details", expanded=False):
                                st.json({"failed": _la.get("failed") or [],
                                         "no_endpoint": _la.get("no_endpoint") or []})

            _ls = _j.get("last_steps") or []
            if len(_ls) > 1:
                _step_icon = {"success": "✓", "error": "✗", "running": "…", "skipped": "–", "pending": "·"}
                st.caption("last steps: " + " → ".join(
                    f"{_s.get('kind')} {_step_icon.get(_s.get('status'), '?')}"
                    + (f" {_s['seconds']}s" if _s.get("seconds") is not None else "")
                    for _s in _ls))

            if _j.get("last_status") == "error" and _j.get("last_error"):
                with st.expander("Error log", expanded=False):
                    st.code(_j.get("last_error"))

            _ba, _bb, _bc, _bd = st.columns(4)
            if _ba.button("Edit", key=f"sch_edit_{_jid}"):
                st.session_state._sch_edit_id = _j.get("job_id")
                st.rerun()
            if _bb.button("Run Now", key=f"sch_run_{_jid}"):
                _res = _dmsch.run_now(_j.get("job_id"))
                if _res.get("ok"):
                    st.session_state.sidebar_message = f"Run completed: {_j.get('job_id')}"
                else:
                    st.session_state.sidebar_message = f"Run failed: {_res.get('error')}"
                st.rerun()
            if _bc.button(("Disable" if _j.get("enabled") else "Enable"), key=f"sch_toggle_{_jid}"):
                _new = dict(_j); _new["enabled"] = not _j.get("enabled")
                _dmsj.upsert(_new)
                st.session_state.sidebar_message = "Updated (apply via Reload)"
                st.rerun()
            if _bd.button("Delete", key=f"sch_del_{_jid}"):
                _dmsj.delete(_j.get("job_id"))
                st.session_state.sidebar_message = f"Deleted: {_j.get('job_id')}"
                st.rerun()

    def _sch_history_archive_params(_params, kp):
        """history_archive step: backup refreshes the DB archive copy (and
        zips sessions idle for N days when N is given); purge backs up and
        then deletes sessions idle for N days; prune backs up and then
        deletes turns older than N days, keeping each session's newest."""
        _acts = ["backup", "purge", "prune"]
        _a = _params.get("action") if _params.get("action") in _acts else "backup"
        _c1, _c2 = st.columns(2)
        _params["action"] = _c1.selectbox("Action", _acts, index=_acts.index(_a), key=kp + "ha_action")
        _act = _params["action"]
        _d_default = int(_params.get("days") or (dmha.cfg.default_days if _act == "purge" else
                                                 dmha.cfg.turn_days if _act == "prune" else 0))
        _params["days"] = int(_c2.number_input(
            "Idle Days" + (" (0 = DB copy only)" if _act == "backup" else "") if _act != "prune" else "Turn Age Days",
            min_value=0 if _act == "backup" else 1,
            value=max(_d_default, 0 if _act == "backup" else 1),
            step=1, key=kp + "ha_days"))
        if _act == "prune":
            _params["keep_turns"] = int(st.number_input(
                "Keep Newest Turns", min_value=1,
                value=max(int(_params.get("keep_turns") or dmha.cfg.keep_turns), 1),
                step=1, key=kp + "ha_keep"))
        else:
            _params.pop("keep_turns", None)
        return _params

    def _sch_agent_run_params(_params, kp):
        """agent_run step editor. Keys are namespaced by `kp` so several
        agent_run steps can sit in one workflow."""
        st.markdown("**Agent Run Params**")
        _agent_files = [a["FILE"] for a in (st.session_state.get("agents") or [])]
        _cur_agent = _params.get("agent_file") or (_agent_files[0] if _agent_files else "")
        if _agent_files:
            _idx = _agent_files.index(_cur_agent) if _cur_agent in _agent_files else 0
            _agent_file = st.selectbox("Agent File", _agent_files, index=_idx, key=kp + "agent")
        else:
            _agent_file = st.text_input("Agent File", value=_cur_agent, key=kp + "agent_txt")

        # Engine list comes from the chosen agent so only valid, ACTIVE
        # entries can be picked (a free-text name silently did nothing).
        _eng_opts, _eng_default = [""], ""
        try:
            _eng_agent = dmu.read_json_file(_agent_file, agent_folder_path) or {}
            _eng_opts += dma.get_engine_list(_eng_agent, model_type="LLM")
            _eng_default = ((_eng_agent.get("ENGINE") or {}).get("LLM") or {}).get("DEFAULT", "")
        except Exception:
            pass
        _eng_cur = _params.get("engine", "")
        _engine = st.selectbox(
            "Engine (LLM)", _eng_opts,
            index=_eng_opts.index(_eng_cur) if _eng_cur in _eng_opts else 0,
            format_func=lambda v: f"(agent default: {_eng_default})" if v == "" else v,
            key=kp + "engine")

        # --- Target ---
        _tgt = dict(_params.get("target") or {})
        _t_modes = ["new", "active_all", "selected"]
        _t_labels = {"new": "Create new session(s)",
                     "active_all": "All active sessions (filtered)",
                     "selected": "Selected sessions"}
        _t_idx = _t_modes.index(_tgt.get("mode")) if _tgt.get("mode") in _t_modes else 0
        _t_mode = st.radio("Deliver to", _t_modes, index=_t_idx, horizontal=True,
                           format_func=lambda m: _t_labels[m], key=kp + "tmode")
        _t_filter, _t_ids, _t_new, _t_user = {}, [], 1, ""
        if _t_mode == "new":
            _tn_c1, _tn_c2 = st.columns(2)
            _t_new = int(_tn_c1.number_input("How many sessions", min_value=1, max_value=20,
                                              value=int(_tgt.get("new_count") or 1), step=1,
                                              key=kp + "tnew"))
            # Whose session list they land in. A new session is only listed
            # for the matching user, so leaving this on the job owner would
            # hide it from whoever the push is actually for.
            try:
                import DigiM_Auth as _dma_auth
                _user_opts = [""] + sorted((_dma_auth.load_user_master() or {}).keys())
            except Exception:
                _user_opts = [""]
            _tu_cur = _tgt.get("user_id") or ""
            _t_user = _tn_c2.selectbox(
                "Owner (whose session list)", _user_opts,
                index=_user_opts.index(_tu_cur) if _tu_cur in _user_opts else 0,
                format_func=lambda v: f"(job owner: {st.session_state.get('user_id', '')})" if v == "" else v,
                key=kp + "tuser")
            st.caption(
                "The agent runs into fresh sessions; the turn itself is the conversation. "
                f"They appear under service_id `{_dmsch.webui_service_id()}` so the WebUI lists them.")
        elif _t_mode == "active_all":
            _f = dict(_tgt.get("filter") or {})
            _fc1, _fc2 = st.columns(2)
            _f_agents = [""] + _agent_files
            _fa_idx = _f_agents.index(_f.get("agent_file")) if _f.get("agent_file") in _f_agents else 0
            _t_filter["agent_file"] = _fc1.selectbox("Filter: agent (empty = any)", _f_agents,
                                                      index=_fa_idx, key=kp + "fagent")
            _t_filter["user_id"] = _fc2.text_input("Filter: user_id (empty = any)",
                                                    value=_f.get("user_id", ""), key=kp + "fuser")
            _t_filter = {k: v for k, v in _t_filter.items() if v}
            try:
                _preview = _dmsch._push_resolve_targets(
                    {"params": {"target": {"mode": "active_all", "filter": _t_filter}}})
                st.caption(f"Currently matches **{len(_preview)}** active session(s).")
            except Exception as _pe:
                st.caption(f"(preview unavailable: {_pe})")
        else:
            try:
                _sess = [s for s in dms.get_session_list_visible(
                    st.session_state.service_id, st.session_state.user_id,
                    "Y" if st.session_state.get("admin_flg") == "Y" else "N")
                    if s.get("active") == "Y"]
            except Exception:
                _sess = []
            _opts = [s["id"] for s in _sess]
            _names = {s["id"]: f'{s.get("name") or "(no name)"} — {s["id"]}' for s in _sess}
            _t_ids = st.multiselect("Sessions", _opts,
                                    default=[i for i in (_tgt.get("session_ids") or []) if i in _opts],
                                    format_func=lambda i: _names.get(i, i), key=kp + "tids")

        # --- Message ---
        _msg_mode_cur = ((_params.get("message") or {}).get("mode") or "generated")
        if _msg_mode_cur.startswith("generated"):
            _msg_mode_cur = "generated"
        _msg_mode = st.radio(
            "Message", ["generated", "fixed"],
            index=0 if _msg_mode_cur == "generated" else 1,
            horizontal=True,
            format_func=lambda m: "Agent generates it" if m == "generated" else "Fixed text",
            key=kp + "mmode")
        _user_input = st.text_area(
            "Prompt" if _msg_mode == "generated" else "Message text",
            value=_params.get("user_input") or (_params.get("message") or {}).get("prompt", "")
                  or (_params.get("message") or {}).get("text", ""),
            height=120,
            help=("What to ask the agent." if _msg_mode == "generated"
                  else "Posted verbatim; no LLM call is made."),
            key=kp + "userinput")

        _per_session, _max_gen = False, _dmsch.PUSH_MAX_GENERATED_SESSIONS
        if _msg_mode == "generated" and _t_mode != "new":
            _per_session = st.checkbox(
                "Compose separately for each target session",
                value=bool(_params.get("per_session")),
                help="Off: one LLM call, same text everywhere (unless MEMORY_SAVE is on). On: one call per session.",
                key=kp + "persession")
            # MEMORY_SAVE is drawn further down, so read its current widget
            # value: when on, the run happens inside every target anyway.
            _mem_save_now = bool(st.session_state.get(
                kp + "e_memsave", (_params.get("execution") or {}).get("MEMORY_SAVE", True)))
            if _per_session or _mem_save_now:
                _max_gen = int(st.number_input(
                    "max_generated_sessions (cost guard)", min_value=1, max_value=500,
                    value=int(_params.get("max_generated_sessions") or _dmsch.PUSH_MAX_GENERATED_SESSIONS),
                    step=1, key=kp + "maxgen"))
                if _per_session:
                    st.caption(f"⚠ One LLM call per target session (refused above {_max_gen}).")
                else:
                    st.caption(f"⚠ MEMORY_SAVE is on: the agent runs inside each target session and the "
                               f"turn is saved with Detail / Analytics — one LLM call per target "
                               f"(refused above {_max_gen}).")

        _save_mem = True
        if _t_mode != "new":
            _save_mem = st.checkbox(
                "Keep the delivered message in conversation memory",
                value=bool(_params.get("save_to_memory", True)),
                help="Off: still shown in the chat, but later turns will not recall it.",
                key=kp + "savemem")

        # --- Delivery to the service front end -------------------------------
        # The history write above always happens; this also hands the message to
        # the front end of each session's service (LINE / Teams / a Bot Service
        # app), which is the only way a user outside the WebUI ever sees it.
        _api_cur = dict(_params.get("api_delivery") or {})
        _api_on = st.checkbox(
            "Send to the service's front end via API",
            value=bool(_api_cur.get("enabled")),
            help="POSTs each target session's message to the endpoint registered for that session's "
                 "SERVICE_ID in the services master (batch size and interval are set there). "
                 "Sessions whose service has no endpoint are only written to the history.",
            key=kp + "api_on")
        _api_content = _api_cur.get("content") if _api_cur.get("content") in ("response", "pair") else "response"
        _api_service = _api_cur.get("service_id") or ""
        if _api_on:
            _api_content = st.radio(
                "Send", ["response", "pair"], index=0 if _api_content == "response" else 1,
                horizontal=True,
                format_func=lambda c: "Response only" if c == "response" else "Input and response",
                help="Input is the prompt the agent was given; a fixed message has none.",
                key=kp + "api_content")
            try:
                import DigiM_Services as _dmsv
                _eps = _dmsv.endpoints()
                _svc_all = list(_dmsv.load_all().keys())
            except Exception:
                _eps, _svc_all = [], []
            _svc_cur = _api_cur.get("service_id") or ""
            _svc_opts = [""] + sorted(set(_svc_all) | ({_svc_cur} - {""}))
            _api_service = st.selectbox(
                "Deliver through", _svc_opts, index=_svc_opts.index(_svc_cur),
                format_func=lambda v: v or "(each session's own service)",
                help="A session's service is the channel that ran its last turn. Pick one here when the "
                     "same conversation is also used from another channel (e.g. LINE and the WebUI).",
                key=kp + "api_service")
            if _eps:
                st.caption("Endpoints in the services master: " + ", ".join(f"`{e}`" for e in _eps))
            else:
                st.caption("⚠ No service has an active endpoint in the services master yet "
                           "(user/common/mst/services.json); nothing will be sent.")

        _exec = dict(_params.get("execution") or {})
        st.markdown("**Execution flags**")
        _ec1, _ec2, _ec3 = st.columns(3)
        _exec["MEMORY_USE"]      = _ec1.checkbox("MEMORY_USE", value=bool(_exec.get("MEMORY_USE", True)), key=kp + "e_memuse")
        _exec["MEMORY_SAVE"]     = _ec1.checkbox("MEMORY_SAVE", value=bool(_exec.get("MEMORY_SAVE", True)), key=kp + "e_memsave")
        _exec["RAG_QUERY_GENE"]  = _ec1.checkbox("RAG_QUERY_GENE", value=bool(_exec.get("RAG_QUERY_GENE", True)), key=kp + "e_rag")
        _exec["WEB_SEARCH"]      = _ec2.checkbox("WEB_SEARCH", value=bool(_exec.get("WEB_SEARCH", False)), key=kp + "e_web")
        _exec["META_SEARCH"]     = _ec2.checkbox("META_SEARCH", value=bool(_exec.get("META_SEARCH", True)), key=kp + "e_meta")
        _exec["THINKING_MODE"]   = _ec2.checkbox("THINKING_MODE", value=bool(_exec.get("THINKING_MODE", False)), key=kp + "e_think")
        _exec["MAGIC_WORD_USE"]  = _ec3.checkbox("MAGIC_WORD_USE", value=bool(_exec.get("MAGIC_WORD_USE", False)), key=kp + "e_magic")
        _exec["PRIVATE_MODE"]    = _ec3.checkbox("PRIVATE_MODE", value=bool(_exec.get("PRIVATE_MODE", False)), key=kp + "e_priv")
        _exec["SAVE_DIGEST"]     = _ec3.checkbox("SAVE_DIGEST", value=bool(_exec.get("SAVE_DIGEST", True)), key=kp + "e_dig")

        _params = {
            "agent_file": _agent_file,
            "engine": _engine,
            "user_input": _user_input,
            "target": {"mode": _t_mode, "filter": _t_filter,
                       "session_ids": _t_ids, "new_count": _t_new,
                       "user_id": _t_user},
            "message": {"mode": _msg_mode},
            "per_session": _per_session,
            "max_generated_sessions": _max_gen,
            "save_to_memory": _save_mem,
            "api_delivery": {"enabled": _api_on, "content": _api_content,
                             "service_id": (_api_service if _api_on else _api_cur.get("service_id", ""))},
            "execution": _exec,
        }
        return _params

    # Edit form
    _edit_id = st.session_state.get("_sch_edit_id")
    if _edit_id:
        st.markdown("---")
        _is_new = (_edit_id == "__new__")
        _existing = {} if _is_new else (_dmsj.get(_edit_id) or {})
        st.markdown("### " + ("Add New Job" if _is_new else f"Edit Job: `{_edit_id}`"))

        _name = st.text_input("Name", value=_existing.get("name", ""), key="sch_f_name")

        # --- Schedule builder -------------------------------------------
        # A raw 5-field cron cannot express "once on this date", and most jobs
        # here are one of three presets, so the expression is assembled from a
        # mode picker instead of being typed.
        _cron_cur = str(_existing.get("cron", "off") or "off")
        _once_dt = _dmsch._parse_once(_cron_cur)
        if _cron_cur.lower() == "off":
            _sch_mode_cur = "Disabled"
        elif _once_dt:
            _sch_mode_cur = "Once (date & time)"
        elif _cron_cur.lower() in ("daily", "weekly", "monthly"):
            _sch_mode_cur = "Preset"
        else:
            _sch_mode_cur = "Custom cron"
        _sch_modes = ["Disabled", "Once (date & time)", "Daily", "Preset", "Custom cron"]
        if _sch_mode_cur == "Preset" and _cron_cur.lower() == "daily":
            _sch_mode_cur = "Preset"
        _sch_mode = st.radio(
            "Schedule", _sch_modes,
            index=_sch_modes.index(_sch_mode_cur) if _sch_mode_cur in _sch_modes else 0,
            horizontal=True, key="sch_f_schmode")

        # Chosen before the date/time inputs so "is this in the past?" and the
        # default picker value are evaluated in the zone the job will run in —
        # the server clock is often not the operator's wall clock.
        _tz_sys = _dmsch.system_timezone()
        if _sch_mode == "Disabled":
            _tz = _existing.get("timezone", "") or ""
        else:
            try:
                import pytz as _pytz_tz
                _tz_opts = [""] + list(_pytz_tz.common_timezones)
            except Exception:
                _tz_opts = ["", "Asia/Tokyo", "UTC", "America/New_York", "Europe/London"]
            _tz_cur = _existing.get("timezone", "") or ""
            _tz = st.selectbox(
                "Timezone", _tz_opts,
                index=_tz_opts.index(_tz_cur) if _tz_cur in _tz_opts else 0,
                format_func=lambda v: f"(system default: {_tz_sys})" if v == "" else v,
                help="Cron fields and the one-shot date/time are interpreted in this zone.",
                key="sch_f_tz")
        _tz_now = datetime.now(_dmsch.resolve_timezone(_tz)).replace(tzinfo=None)

        if _sch_mode == "Disabled":
            _cron = "off"
        elif _sch_mode == "Once (date & time)":
            _d_col, _t_col = st.columns(2)
            _base = _once_dt or (_tz_now + timedelta(hours=1))
            _once_d = _d_col.date_input("Date", value=_base.date(), key="sch_f_once_d")
            _once_t = _t_col.time_input("Time", value=_base.time().replace(second=0, microsecond=0),
                                        step=300, key="sch_f_once_t")
            _cron = f"once:{_once_d.strftime('%Y-%m-%d')} {_once_t.strftime('%H:%M')}"
            if datetime.combine(_once_d, _once_t) <= _tz_now:
                st.warning(
                    f"This time is already past in {_tz or _tz_sys} "
                    f"(now {_tz_now:%Y-%m-%d %H:%M}) — the job will not fire until you move it forward.")
        elif _sch_mode == "Daily":
            _hh, _mm = 3, 0
            _parts = _cron_cur.split()
            if len(_parts) == 5 and _parts[0].isdigit() and _parts[1].isdigit():
                _mm, _hh = int(_parts[0]), int(_parts[1])
            _t = st.time_input("Every day at", value=dt_time(_hh, _mm), step=300, key="sch_f_daily_t")
            _cron = f"{_t.minute} {_t.hour} * * *"
        elif _sch_mode == "Preset":
            _preset_opts = ["daily", "weekly", "monthly"]
            _pi = _preset_opts.index(_cron_cur.lower()) if _cron_cur.lower() in _preset_opts else 0
            _cron = st.selectbox(
                "Preset", _preset_opts, index=_pi,
                format_func=lambda v: {"daily": "daily — 03:00",
                                       "weekly": "weekly — Monday 03:00",
                                       "monthly": "monthly — 1st 03:00"}[v],
                key="sch_f_preset")
        else:
            _cron = st.text_input(
                "Cron (5 fields: minute hour day month weekday)",
                value=_cron_cur if _sch_mode_cur == "Custom cron" else "0 9 * * 1-5",
                help="e.g. `0 9 * * 1-5` = weekdays 09:00 / `*/30 * * * *` = every 30 min",
                key="sch_f_cron")
        st.caption(f"Stored as `{_cron}` — **{_dmsch.describe_schedule(_cron, _tz)}**")

        # A job is created to run; leaving a new one disabled after Save made
        # it look registered while nothing ever fired.
        _enabled = st.checkbox("Enabled", value=bool(_existing.get("enabled", _is_new)), key="sch_f_enabled")

        # --- Workflow: serial steps -----------------------------------------
        # Nodes live in session_state so + / ↑ / ↓ / ✕ survive reruns. Widget keys
        # use each node's own id rather than its position, so reordering keeps
        # every node's inputs attached to that node.
        if st.session_state.get("_sch_nodes_for") != _edit_id:
            st.session_state._sch_nodes = (_dmsj.job_steps(_existing) if _existing
                                           else [_dmsj.new_step("agent_run")])
            st.session_state._sch_nodes_for = _edit_id
        _nodes = st.session_state._sch_nodes
        _step_kinds = list(_dmsch.STEP_KINDS)
        _step_notes = {
            "rag_update": "Re-vectorize every active RAG (same as Update RAG Data).",
            "user_memory_nowaday": "Update this month's Nowaday for all users, then merge into Persona.",
            "history_archive": "Back up chat history, or back up and then delete sessions idle for N days "
                               "(purge) or the turns older than N days inside sessions (prune).",
        }
        st.markdown("**Workflow** — steps run top to bottom; if one fails, the job stops there.")
        for _ni, _node in enumerate(_nodes):
            _kp = f"sch_n_{_node['id']}_"
            with st.container(border=True):
                _h1, _h2, _h3, _h4, _h5 = st.columns([2, 5, 1, 1, 1], vertical_alignment="center")
                _h1.markdown(f"**Step {_ni + 1}**")
                _k_cur = _node.get("kind") if _node.get("kind") in _step_kinds else _step_kinds[0]
                _node["kind"] = _h2.selectbox("Kind", _step_kinds, index=_step_kinds.index(_k_cur),
                                              key=_kp + "kind", label_visibility="collapsed")
                if _h3.button("↑", key=_kp + "up", disabled=_ni == 0, help="Move up"):
                    _nodes[_ni - 1], _nodes[_ni] = _nodes[_ni], _nodes[_ni - 1]
                    st.rerun()
                if _h4.button("↓", key=_kp + "down", disabled=_ni == len(_nodes) - 1, help="Move down"):
                    _nodes[_ni + 1], _nodes[_ni] = _nodes[_ni], _nodes[_ni + 1]
                    st.rerun()
                if _h5.button("✕", key=_kp + "del", disabled=len(_nodes) == 1, help="Remove this step"):
                    _nodes.pop(_ni)
                    st.rerun()
                if _node["kind"] == "agent_run":
                    _node["params"] = _sch_agent_run_params(dict(_node.get("params") or {}), _kp)
                elif _node["kind"] == "history_archive":
                    _node["params"] = _sch_history_archive_params(dict(_node.get("params") or {}), _kp)
                    st.caption(_step_notes.get(_node["kind"], ""))
                else:
                    _node["params"] = {}
                    st.caption(_step_notes.get(_node["kind"], ""))
            if _ni < len(_nodes) - 1:
                st.markdown("<div style='text-align:center;font-size:1.2em'>↓</div>", unsafe_allow_html=True)
        if st.button("＋ Add step", key="sch_f_add_step"):
            _nodes.append(_dmsj.new_step("agent_run"))
            st.rerun()

        _bs, _bc = st.columns(2)
        if _bs.button("Save", key="sch_f_save"):
            _steps = [{"id": _n["id"], "kind": _n["kind"], "params": _n.get("params") or {}} for _n in _nodes]
            _doc = {
                "job_id": "" if _is_new else _edit_id,
                "name": _name,
                "kind": _steps[-1]["kind"],
                "cron": _cron,
                "timezone": _tz,
                "enabled": _enabled,
                "owner_user_id": st.session_state.get("web_user", {}).get("USER_ID", ""),
                "params": _steps[-1]["params"],
                "steps": _steps,
                "pre_steps": [],
            }
            try:
                _saved = _dmsj.upsert(_doc)
                st.session_state._sch_edit_id = None
                st.session_state.pop("_sch_nodes_for", None)
                st.session_state.sidebar_message = f"Saved: {_saved.get('job_id')} (apply via Reload)"
            except Exception as e:
                st.session_state.sidebar_message = f"Save failed: {e}"
            st.rerun()
        if _bc.button("Cancel", key="sch_f_cancel"):
            st.session_state._sch_edit_id = None
            st.session_state.pop("_sch_nodes_for", None)
            st.rerun()


### Master Maintenance screen ###
def _master_maintenance():
    """Edit every master (JSON files or digim_mst rows) through DigiM_MstMaintenance."""
    import DigiM_MstMaintenance as dmmm

    st.subheader("Master Maintenance")
    st.caption("Edit the masters under `user/common/mst/`, or their `digim_mst` rows when "
               "`MST_STORE_METHOD` is PostgreSQL. A save is refused when the master changed after "
               "you opened it, and the previous version is kept under `_backup/` first.")

    _msg = st.session_state.pop("_mm_msg", None)
    if _msg:
        st.success(_msg[0])
        for _w in _msg[1]:
            st.warning(_w)

    _names = dmmm.names()
    _name = st.selectbox("Master", _names, format_func=lambda n: f"{dmmm.info(n)[0]} ({n})", key="mm_name")
    _label, _desc, _after = dmmm.info(_name)
    st.caption(f"{_desc}  \nStored in: `{dmmm.backend(_name)}`  \nAfter saving: {_after}")

    try:
        _data = dmmm.load(_name)
    except Exception as _e:
        st.error(f"Could not read {_name}: {_e}")
        return
    _base_key, _gen_key = f"_mm_base::{_name}", f"_mm_gen::{_name}"
    if _base_key not in st.session_state:
        st.session_state[_base_key] = dmmm.digest(_data)
    _gen = st.session_state.get(_gen_key, 0)

    _c1, _c2 = st.columns([1, 5])
    if _c1.button("Reload", key="mm_reload", help="Read the master again and drop unsaved edits"):
        st.session_state[_base_key] = dmmm.digest(_data)
        st.session_state[_gen_key] = _gen + 1
        st.rerun()
    if dmmm.digest(_data) != st.session_state[_base_key]:
        _c2.warning("This master changed after you opened it (another user, the scheduler, another tab). "
                    "Press Reload to see the current version; a save now would be refused.")

    _view = dmmm.masked(_name, _data)
    _actor = st.session_state.get("user_id", "")

    def _save(new_doc, what):
        try:
            _res = dmmm.save(_name, new_doc, st.session_state[_base_key], actor=_actor)
        except dmmm.Conflict as _e:
            st.error(str(_e))
            return
        except ValueError as _e:
            st.error(f"Not saved: {_e}")
            return
        except Exception as _e:
            st.error(f"Save failed: {_e}")
            return
        st.session_state[_base_key] = _res["digest"]
        st.session_state[_gen_key] = _gen + 1
        st.session_state._mm_msg = (f"Saved {what}. Previous version: `{_res['backup']}`", _res["warnings"])
        st.rerun()

    def _parse(text, as_text):
        if as_text:
            return text, None
        try:
            return _json.loads(text), None
        except Exception as _e:
            return None, f"Invalid JSON: {_e}"

    _mode = st.radio("Edit", ["Entry", "Whole document"], horizontal=True, key="mm_mode")
    if _mode == "Entry":
        _ents = dmmm.entries(_name, _view)
        _opts = [_json.dumps(list(p), ensure_ascii=False) for p, _ in _ents] + ["__new__"]
        _labels = {_json.dumps(list(p), ensure_ascii=False): l for p, l in _ents}
        _sel = st.selectbox(f"Entry ({len(_ents)})", _opts,
                            format_func=lambda o: "+ New entry" if o == "__new__" else _labels.get(o, o),
                            key=f"mm_entry::{_name}::{_gen}")
        _depth = dmmm.ENTRY_DEPTH.get(_name, 1)
        if _sel == "__new__":
            if isinstance(_view, list):
                _path, _cur = (len(_view),), {}
                st.caption("Appended at the end.")
            else:
                _parent = ()
                if _depth == 2:
                    _parents = [k for k, v in _view.items() if isinstance(v, dict)]
                    _parent = (st.selectbox("Under", _parents, key=f"mm_newparent::{_name}::{_gen}"),)
                _newkey = st.text_input("Key", key=f"mm_newkey::{_name}::{_gen}").strip()
                _path = _parent + (_newkey,)
                _cur = "" if _depth == 2 else {}
        else:
            _path = tuple(_json.loads(_sel))
            _cur = dmmm.get_at(_view, _path)
        _as_text = isinstance(_cur, str)
        _txt0 = _cur if _as_text else _json.dumps(_cur, indent=4, ensure_ascii=False)
        _txt = st.text_area("Text" if _as_text else "JSON", value=_txt0,
                            height=min(640, max(180, 22 * (_txt0.count("\n") + 2))),
                            key=f"mm_val::{_name}::{_sel}::{_gen}")
        if _name == "users":
            st.caption(f"`PW` shows `{dmmm.PW_MASK}`: leave it to keep the password, or type a new one "
                       "(saved as a bcrypt hash).")
        _b1, _b2, _b3 = st.columns([1, 1, 2])
        if _b1.button("Save entry", key=f"mm_save_entry::{_name}::{_gen}", type="primary"):
            _val, _err = _parse(_txt, _as_text)
            if _err:
                st.error(_err)
            elif _sel == "__new__" and not isinstance(_view, list) and not _path[-1]:
                st.error("Enter a key for the new entry.")
            elif _sel == "__new__" and not isinstance(_view, list) and _path[-1] in (dmmm.get_at(_view, _path[:-1]) or {}):
                st.error(f"{_path[-1]!r} already exists; pick it from the list to edit it.")
            else:
                _save(dmmm.set_at(_view, _path, _val), " / ".join(map(str, _path)))
        if _sel != "__new__":
            _confirm = _b3.checkbox("Confirm delete", key=f"mm_del_ok::{_name}::{_sel}::{_gen}")
            if _b2.button("Delete entry", key=f"mm_del::{_name}::{_gen}", disabled=not _confirm):
                _save(dmmm.delete_at(_view, _path), "deletion of " + " / ".join(map(str, _path)))
    else:
        _full = _json.dumps(_view, indent=4, ensure_ascii=False)
        _txt = st.text_area("JSON", value=_full, height=640, key=f"mm_full::{_name}::{_gen}")
        if st.button("Save document", key=f"mm_save_full::{_name}::{_gen}", type="primary"):
            _val, _err = _parse(_txt, False)
            if _err:
                st.error(_err)
            else:
                _save(_val, "the whole document")

    _errs, _warns = dmmm.validate(_name, _data)
    if _errs or _warns:
        with st.expander(f"Checks on the saved version ({len(_errs)} error(s), {len(_warns)} warning(s))"):
            for _e in _errs:
                st.error(_e)
            for _w in _warns:
                st.warning(_w)

    with st.expander("Backups"):
        _bks = dmmm.backups(_name)
        if not _bks:
            st.caption("No backup yet. One is written before every save from this screen.")
        else:
            _bk = st.selectbox("Version", _bks[:10], format_func=os.path.basename, key=f"mm_bk::{_name}::{_gen}")
            _ok = st.checkbox("Confirm restore (the current version is backed up first)",
                              key=f"mm_bk_ok::{_name}::{_gen}")
            if st.button("Restore this version", key=f"mm_bk_restore::{_name}::{_gen}", disabled=not _ok):
                try:
                    _save(dmmm.read_backup(_bk), f"a restore from {os.path.basename(_bk)}")
                except Exception as _e:
                    st.error(f"Could not read the backup: {_e}")


### Agent Maintenance screen ###
def _refresh_agent_list():
    """Rebuild Select Agent after an agent file changed, following each selection
    by file so a changed DISPLAY_NAME does not move it to another agent."""
    _agents = dma.get_display_agents(st.session_state.group_cd)
    if not _agents:
        return
    _old = {a["AGENT"]: a["FILE"] for a in st.session_state.agents}
    _new = {a["FILE"]: a["AGENT"] for a in _agents}
    _idx = next((i for i, a in enumerate(_agents) if a["FILE"] == st.session_state.agent_file), 0)
    for _k in ("default_agent", "display_name", "agent_id", "compare_agent_id"):
        if _k in st.session_state:
            _f = _old.get(st.session_state[_k])
            if _f is not None:
                st.session_state[_k] = _new.get(_f, _agents[_idx]["AGENT"])
    st.session_state.agents = _agents
    st.session_state.agent_list = [a["AGENT"] for a in _agents]
    st.session_state.agent_list_index = _idx


def _agent_maintenance():
    """Edit the agent files through DigiM_AgentMaintenance."""
    import DigiM_AgentMaintenance as dmag

    st.subheader("Agent Maintenance")
    st.caption("Edit the agent files under `user/common/agent/`. Only the part you save is rewritten. "
               "A save is refused when the file changed after you opened it or fails the checks, and the "
               "previous version is kept under `_backup/` first.")

    _msg = st.session_state.pop("_am_msg", None)
    if _msg:
        st.success(_msg[0])
        for _w in _msg[1]:
            st.warning(_w)

    _files = dmag.files()
    # Set before the selectbox exists: a widget's key cannot be changed after it
    # is drawn. Needed after every save, not only for a created agent: a changed
    # DISPLAY_NAME changes the option's label, and the selection would fall back
    # to the first agent with the editor open on the wrong file.
    _goto = st.session_state.pop("_am_goto", None)
    if _goto in _files:
        st.session_state["am_file"] = _goto
    elif st.session_state.get("am_file") not in _files:
        st.session_state["am_file"] = (st.session_state.agent_file
                                       if st.session_state.agent_file in _files else _files[0])
    _file = st.selectbox(f"Agent ({len(_files)})", _files, format_func=dmag.label, key="am_file")
    _text = dmag.read_text(_file)
    try:
        _data = dmag.parse(_text)
    except ValueError as _e:
        _data = None
        st.error(f"Invalid JSON in {_file}: {_e}")

    _base_key, _gen_key = f"_am_base::{_file}", f"_am_gen::{_file}"
    if _base_key not in st.session_state:
        st.session_state[_base_key] = dmag.digest(_text)
    _gen = st.session_state.get(_gen_key, 0)
    _actor = st.session_state.get("user_id", "")

    st.caption(f"Stored in: `{dmag.path(_file)}`"
               + ("  \nThis number band (1X / 2X / 5X / 6X) is part of the distributed repository: "
                  "a change here shows up in git." if dmag.is_distributed(_file) else "")
               + "  \nAfter saving: used from the next turn. A turn already running, and Conversation Settings "
                 "you changed by hand in an open session, are not affected.")

    _c1, _c2 = st.columns([1, 5])
    if _c1.button("Reload", key="am_reload", help="Read the file again and drop unsaved edits"):
        st.session_state[_base_key] = dmag.digest(_text)
        st.session_state[_gen_key] = _gen + 1
        st.rerun()
    if dmag.digest(_text) != st.session_state[_base_key]:
        _c2.warning("This file changed after you opened it (another user, another tab, an editor). "
                    "Press Reload to see the current version; a save now would be refused.")

    # Persona icons live in Notion (or the persona file), where a change is not
    # seen until the caches are dropped; this reads them again and redraws the
    # chat avatars in every open session.
    _ic1, _ic2 = st.columns([1, 5])
    if _ic1.button("Update icons", key="am_icons",
                   help="Read the icons of this agent and its personas again (Notion included) and "
                        "show the new ones in the chat of every open session."):
        with _ic2:
            with st.spinner("Reading icons..."):
                try:
                    st.session_state[f"_am_icons::{_file}"] = dma.refresh_icons(_file)
                except Exception as _e:
                    st.session_state[f"_am_icons::{_file}"] = None
                    st.error(f"Could not read the icons: {_e}")
    _icons = st.session_state.get(f"_am_icons::{_file}")
    if _icons:
        _ic2.caption("Icons now in use. Looked up in this order: the persona's `character_icon`, "
                     "its `character_image`, then `PERSONALITY.ICON`.")
        for _start in range(0, len(_icons), 6):
            _cols = st.columns(6)
            for _col, _row in zip(_cols, _icons[_start:_start + 6]):
                if _row["icon"]:
                    _col.image(_row["icon"], width=64)
                else:
                    _col.markdown("—")
                _col.caption(f"**{_row['label']}**  \n" + (_row["source"] or "no icon set")
                             + ("".join(f"  \n⚠ {_p}" for _p in _row["problems"])))

    def _save(new_text, what):
        try:
            _res = dmag.save(_file, new_text, st.session_state[_base_key], actor=_actor)
        except dmag.Conflict as _e:
            st.error(str(_e))
            return
        except ValueError as _e:
            st.error(f"Not saved: {_e}")
            return
        except Exception as _e:
            st.error(f"Save failed: {_e}")
            return
        st.session_state[_base_key] = _res["digest"]
        st.session_state[_gen_key] = _gen + 1
        st.session_state._am_msg = (
            f"Saved {what}. Previous version: `{_res['backup']}`" if _res["changed"] else "No changes.",
            _res["warnings"])
        st.session_state._am_goto = _file
        _refresh_agent_list()
        st.rerun()

    _mode = st.radio("Edit", ["Section", "Whole file"], horizontal=True, key="am_mode"
                     ) if _data is not None else "Whole file"
    if _mode == "Section":
        _secs = dmag.sections(_text)
        _rest = [k for k in dmag.SECTIONS if k not in _secs]
        _sel = st.selectbox(f"Section ({len(_secs)})", _secs + (["__new__"] if _rest else []),
                            format_func=lambda o: "+ Add section" if o == "__new__" else o,
                            key=f"am_sec::{_file}::{_gen}")
        if _sel == "__new__":
            _key = st.selectbox("Key", _rest, key=f"am_newkey::{_file}::{_gen}")
            _typ = dmag.SECTIONS[_key][0]
            st.caption(dmag.SECTIONS[_key][2])
            _seed = {list: "[]", dict: "{}", int: "0", bool: "true"}.get(_typ, '""')
            _txt = st.text_area("JSON", value=_seed, height=180, key=f"am_newval::{_file}::{_key}::{_gen}")
            if st.button("Add section", key=f"am_add::{_file}::{_gen}", type="primary"):
                try:
                    _new = dmag.add_section(_text, _key, _txt)
                except ValueError as _e:
                    st.error(f"Invalid JSON: {_e}")
                else:
                    _save(_new, _key)
        else:
            st.caption(dmag.SECTIONS.get(_sel, (None, False, "Not a key agents use."))[2])
            _parts = {_json.dumps(list(p), ensure_ascii=False): l for p, l in dmag.parts(_text, _sel)}
            _path = (_sel,)
            if len(_parts) > 1:
                _path = tuple(_json.loads(st.selectbox(
                    f"Part ({len(_parts) - 1})", list(_parts), format_func=lambda o: _parts.get(o, o),
                    key=f"am_part::{_file}::{_sel}::{_gen}")))
            _wid = "::".join(map(str, (_file,) + tuple(_path) + (_gen,)))
            _cur = dmag.get_part(_text, _path)
            # A name or role is easier to edit without the JSON quotes.
            _plain = len(_path) == 1 and isinstance(_data[_sel], str)
            if _plain:
                _cur = _data[_sel]
            if isinstance(_data[_sel], bool):
                _txt = "true" if st.checkbox(_sel, value=_data[_sel], key=f"am_val::{_wid}") else "false"
            else:
                _txt = st.text_area("Text" if _plain else "JSON", value=_cur,
                                    height=min(640, max(100, 22 * (_cur.count("\n") + 3))), key=f"am_val::{_wid}")
            _b1, _b2, _b3 = st.columns([1, 1, 2])
            if _b1.button("Save", key=f"am_save::{_file}::{_gen}", type="primary"):
                try:
                    _new = dmag.set_part(_text, _path, _json.dumps(_txt, ensure_ascii=False) if _plain else _txt)
                except ValueError as _e:
                    st.error(f"Invalid JSON: {_e}")
                else:
                    _save(_new, " / ".join(map(str, _path)))
            if not dmag.SECTIONS.get(_sel, (None, False, ""))[1]:
                _ok = _b3.checkbox("Confirm removal", key=f"am_del_ok::{_file}::{_sel}::{_gen}")
                if _b2.button("Remove section", key=f"am_del::{_file}::{_gen}", disabled=not _ok):
                    _save(dmag.delete_section(_text, _sel), f"removal of {_sel}")
    else:
        _txt = st.text_area("JSON", value=_text, height=640, key=f"am_full::{_file}::{_gen}")
        if st.button("Save file", key=f"am_save_full::{_file}::{_gen}", type="primary"):
            _save(_txt, "the whole file")

    if _data is not None:
        _errs, _warns = dmag.validate(_file, _data)
        if _errs or _warns:
            with st.expander(f"Checks on the saved version ({len(_errs)} error(s), {len(_warns)} warning(s))"):
                for _e in _errs:
                    st.error(_e)
                for _w in _warns:
                    st.warning(_w)

    with st.expander("New agent (copy of this one)"):
        _nf = st.text_input("File name", value="agent_", key=f"am_new_file::{_file}::{_gen}",
                            help="agent_<2 characters><Name>.json. Bands 0X / 3X / 4X / 7X / 8X / 9X / AX / RX "
                                 "are private (not in git).").strip()
        _nd = st.text_input("DISPLAY_NAME", key=f"am_new_disp::{_file}::{_gen}").strip()
        if st.button("Create", key=f"am_create::{_file}::{_gen}"):
            if not _nd:
                st.error("Enter a DISPLAY_NAME.")
            else:
                try:
                    _ws = dmag.create(_nf, _file, _nd, actor=_actor)
                except ValueError as _e:
                    st.error(f"Not created: {_e}")
                except Exception as _e:
                    st.error(f"Create failed: {_e}")
                else:
                    st.session_state._am_msg = (f"Created {_nf} from {_file}.", _ws)
                    st.session_state._am_goto = _nf
                    _refresh_agent_list()
                    st.rerun()
        st.caption("Agents are not renamed or deleted here: saved sessions, practices and other agents refer "
                   "to them by file name. Turn DISPLAY off to hide one.")

    with st.expander("Backups"):
        _bks = [os.path.basename(b) for b in dmag.backups(_file)]
        if not _bks:
            st.caption("No backup yet. One is written before every save from this screen.")
        else:
            _bk = st.selectbox("Version", _bks, key=f"am_bk::{_file}::{_gen}")
            _ok = st.checkbox("Confirm restore (the current version is backed up first)",
                              key=f"am_bk_ok::{_file}::{_gen}")
            if st.button("Restore this version", key=f"am_bk_restore::{_file}::{_gen}", disabled=not _ok):
                try:
                    _old_text = dmag.read_backup(_file, _bk)
                except Exception as _e:
                    st.error(f"Could not read the backup: {_e}")
                else:
                    _save(_old_text, f"a restore from {_bk}")


### User Memory Explorer screen ###
def _user_memory_explorer():
    """User-understanding analytics. Tab 2: deep dive (individual) / Tab 1: cross cohort (group). Each tab includes memory-grounded chat."""
    import DigiM_UserMemoryExplorer as ux
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from math import pi
    import pandas as pd

    _UME_BASE = "user/common/analytics/user_memory_explorer/"

    # session_state keys to save (analysis cache, selections, chat history, report)
    _UME_STATE_KEYS = [
        # Common
        "_ume_report",
        # User understanding (individual)
        "ume_deep_user", "ume_deep_traj_period",
        "_ume_deep_hist",
        # Group understanding
        "ume_cross_users", "ume_cross_pk", "ume_cross_nk",
        "_ume_pcluster", "_ume_ncluster", "_ume_pexp", "_ume_nexp",
        "_ume_cross_gtwin_sys", "_ume_cross_g_hist",
    ]

    def _ume_save_session(label):
        """Save all UME analysis state to a folder."""
        import pickle
        _ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        _folder = os.path.join(_UME_BASE, f"analytics{_ts}")
        os.makedirs(_folder, exist_ok=True)
        _meta = {
            "label": label,
            "timestamp": _ts,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        dmu.save_json_file(_meta, os.path.join(_folder, "meta.json"))
        _state = {}
        for _k in _UME_STATE_KEYS:
            if _k in st.session_state:
                _state[_k] = st.session_state[_k]
        # Per-user twin chat histories — keys carry the user id suffix.
        for _k in list(st.session_state.keys()):
            if str(_k).startswith("_ume_deep_hist__"):
                _state[_k] = st.session_state[_k]
        try:
            with open(os.path.join(_folder, "state.pkl"), "wb") as f:
                pickle.dump(_state, f)
        except Exception as e:
            # If unpicklable objects are mixed in, save only the text-form data
            _safe = {k: v for k, v in _state.items()
                     if isinstance(v, (str, int, float, list, dict, tuple, bool, type(None)))}
            with open(os.path.join(_folder, "state.pkl"), "wb") as f:
                pickle.dump(_safe, f)
        if st.session_state.get("_ume_report"):
            dmu.save_text_file(st.session_state._ume_report,
                               os.path.join(_folder, "report.md"))
        return _folder

    def _ume_load_session(folder_path):
        """Restore from a saved folder into session_state."""
        import pickle
        _meta_path = os.path.join(folder_path, "meta.json")
        if not os.path.exists(_meta_path):
            return None
        _meta = dmu.read_json_file(_meta_path)
        for _k in _UME_STATE_KEYS:
            if _k in st.session_state:
                del st.session_state[_k]
        for _k in list(st.session_state.keys()):
            if str(_k).startswith("_ume_deep_hist__"):
                del st.session_state[_k]
        _pkl_path = os.path.join(folder_path, "state.pkl")
        if os.path.exists(_pkl_path):
            try:
                with open(_pkl_path, "rb") as f:
                    _state = pickle.load(f)
                for _k, _v in _state.items():
                    st.session_state[_k] = _v
            except Exception:
                pass
        return _meta

    # Handle the sidebar's load request
    if st.session_state.get("_ume_load_folder"):
        _lp = st.session_state._ume_load_folder
        st.session_state._ume_load_folder = None
        _lm = _ume_load_session(_lp)
        if _lm:
            st.info(f"Loaded analysis session: {_lm.get('created_at','')} - {_lm.get('label','')}")

    st.subheader("User Memory Explorer")

    _all_users = ux.list_users("")
    if not _all_users:
        st.info("No user-memory records yet. Continue chatting or run Update User Memory.")
        return

    def _radar(labels, values, title, vmax=1.0):
        n = len(labels)
        ang = [i / float(n) * 2 * pi for i in range(n)]
        ang += ang[:1]
        v = list(values) + list(values)[:1]
        fig = plt.figure(figsize=(4.0, 4.0))
        ax = plt.subplot(111, polar=True)
        ax.set_theta_offset(pi / 2)
        ax.set_theta_direction(-1)
        plt.xticks(ang[:-1], labels, fontfamily="IPAexGothic", fontsize=9)
        ax.set_ylim(0, vmax)
        ax.plot(ang, v, linewidth=1.5, color="#1f77b4")
        ax.fill(ang, v, alpha=0.25, color="#1f77b4")
        plt.title(title, fontfamily="IPAexGothic", fontsize=11)
        return fig

    def _radar3(labels, series, title, vmax=1.0):
        """Overlay series=[(name,color,values), ...] on a single radar (for max/mean/min)."""
        n = len(labels)
        ang = [i / float(n) * 2 * pi for i in range(n)]
        ang += ang[:1]
        fig = plt.figure(figsize=(4.2, 4.2))
        ax = plt.subplot(111, polar=True)
        ax.set_theta_offset(pi / 2)
        ax.set_theta_direction(-1)
        plt.xticks(ang[:-1], labels, fontfamily="IPAexGothic", fontsize=9)
        ax.set_ylim(0, vmax)
        for _nm, _cl, _vs in series:
            _vv = list(_vs) + list(_vs)[:1]
            ax.plot(ang, _vv, linewidth=1.4, color=_cl, label=_nm)
            ax.fill(ang, _vv, alpha=0.12, color=_cl)
        ax.legend(loc="upper right", bbox_to_anchor=(1.15, 1.12), fontsize=8,
                  prop={"family": "IPAexGothic"})
        plt.title(title, fontfamily="IPAexGothic", fontsize=11)
        return fig

    def _fig_uri(fig, dpi: int = 110) -> str:
        """Encode a matplotlib Figure as an inline base64 PNG data URI so
        it embeds directly into the exported Markdown report and renders
        in every MD viewer. Closes the figure regardless of outcome.
        Returns "" on failure so callers can skip silently."""
        if fig is None:
            return ""
        try:
            import io as _io
            import base64 as _b64
            import matplotlib.pyplot as _plt
            _buf = _io.BytesIO()
            fig.savefig(_buf, format="png", dpi=dpi, bbox_inches="tight")
            _plt.close(fig)
            _buf.seek(0)
            return "data:image/png;base64," + _b64.b64encode(_buf.getvalue()).decode("ascii")
        except Exception:
            try:
                import matplotlib.pyplot as _plt
                _plt.close(fig)
            except Exception:
                pass
            return ""

    def _um_ask(context_text, key_prefix):
        """Chat with the memory-grounded agent. Saved into a dedicated session."""
        st.markdown("---")
        st.subheader("Chat with the memory-grounded agent")
        if not context_text:
            st.caption("Cannot chat because the target data is empty.")
            return
        with st.expander("Grounding context (the context passed to the agent)"):
            st.text(context_text[:4000])

        _agent_list = st.session_state.agent_list
        _aidx = _agent_list.index(st.session_state.agent_id) if st.session_state.get("agent_id") in _agent_list else 0
        _agent = st.selectbox("Agent:", _agent_list, index=_aidx, key=f"{key_prefix}_agent")
        _q = st.text_area("Question:", placeholder="e.g. Explain this person's / this cohort's interest evolution and background",
                          height=90, key=f"{key_prefix}_q")
        if _q and st.button("Ask", key=f"{key_prefix}_ask"):
            _af = next((a["FILE"] for a in st.session_state.agents if a["AGENT"] == _agent), None)
            if _af:
                _ui = f"{context_text}\n\n[Question]\n{_q}"
                _exec = {
                    "MEMORY_USE": False, "MEMORY_SAVE": True, "SAVE_DIGEST": False,
                    "CONTENTS_SAVE": False, "STREAM_MODE": False, "MAGIC_WORD_USE": False,
                    "META_SEARCH": False, "RAG_QUERY_GENE": False,
                    "WEB_SEARCH": False, "PRIVATE_MODE": True, "THINKING_MODE": False,
                    "USER_MEMORY_LAYERS": [],
                }
                _sid = "UME_" + dms.set_new_session_id()
                _folder = os.path.join(_UME_BASE, f"analytics{datetime.now().strftime('%Y%m%d_%H%M%S')}")
                _sbase = os.path.join(_folder, _sid)
                _tmp = dms.DigiMSession(_sid, "User Memory Explorer", base_path=_sbase)
                _tmp.save_status("LOCKED")
                _exec["_SESSION_BASE_PATH"] = _sbase
                with st.spinner("Running the agent..."):
                    try:
                        _resp = ""
                        for _, _, chunk, _, _oref in dme.DigiMatsuExecute(
                                st.session_state.web_service, st.session_state.web_user,
                                _sid, "User Memory Explorer", _af, "LLM",
                                1, _ui, [], {}, {}, [], "No Template", _exec):
                            if chunk and not str(chunk).startswith("[STATUS]"):
                                _resp += chunk
                        st.session_state.setdefault(f"_{key_prefix}_hist", [])
                        st.session_state[f"_{key_prefix}_hist"].append({
                            "agent": _agent, "query": _q, "response": _resp,
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        })
                    except Exception as e:
                        st.error(f"Execution error: {type(e).__name__}: {e}")
                    finally:
                        _tmp.save_status("UNLOCKED")
        for _h in st.session_state.get(f"_{key_prefix}_hist", []):
            with st.chat_message("user"):
                st.markdown(f"**[{_h['timestamp']}] {_h['agent']}**")
                st.markdown(_h["query"])
            with st.chat_message("assistant"):
                st.markdown(_h["response"])

    def _um_twin_chat(user_id, key_prefix="ume_deep"):
        """Chat with an AI that only has the selected user's memory (= that user's digital twin).

        - Only LLM engines attached to the sidebar-selected agent can be chosen.
        - The sidebar agent's persona / knowledge / system prompt are NOT used.
        - Persona / Nowaday / History are composed via the "user memory context injection" form
          (History is scored and selected by keywords in the question).
        - The LLM replies directly. The AI is named after the selected user.
        """
        import DigiM_UserMemory as _dmum_t
        import DigiM_UserMemoryBuilder as _dmumb_t
        import DigiM_FoundationModel as _dmfm_t

        st.markdown("---")
        st.subheader("Chat with this User Twin")
        st.caption(
            f"Chat with an LLM whose only context is user \"{user_id}\"'s memory (Persona/Nowaday/History). "
            "The sidebar agent settings (personality / knowledge / system prompt) are not used."
        )

        # Resolve the real service_id for the target user
        _bd = ux.load_bundle(user_id, "")
        _svc = ""
        for _r in [_bd.get("persona") or {}] + (_bd.get("nowaday") or []) + (_bd.get("history") or []):
            if _r.get("service_id"):
                _svc = _r["service_id"]
                break

        # LLM engines of the sidebar-selected agent (engine selection only)
        try:
            _adata = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
        except Exception:
            _adata = st.session_state.get("agent_data", {}) or {}
        _eng_list = dma.get_engine_list(_adata, model_type="LLM")
        if not _eng_list:
            st.caption("The selected agent has no LLM engines defined.")
            return
        _eng_default = _adata.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", _eng_list[0])
        _eidx = _eng_list.index(_eng_default) if _eng_default in _eng_list else 0
        _eng_name = st.selectbox("LLM Engine:", _eng_list, index=_eidx, key=f"{key_prefix}_engine")

        _q = st.text_area("Question:", placeholder=f"e.g. Tell me about your recent ({user_id}) interests and what's behind them",
                          height=90, key=f"{key_prefix}_q")
        if _q and st.button("Ask", key=f"{key_prefix}_ask"):
            with st.spinner("Generating response..."):
                try:
                    # Score History against the question and compose context (user-memory injection)
                    _ctx, _used, _meta = _dmumb_t.build_context_text(
                        _svc, user_id, list(_dmum_t.LAYERS), query_text=_q)
                    _sys = (
                        f"あなたは「{user_id}」という人物本人です。"
                        f"以下はあなた（={user_id}）についての記憶情報のみです。"
                        f"この記憶だけに基づき、{user_id}本人になりきって一人称で回答してください。"
                        f"記憶に無いことは推測せず「記憶にない」と述べてください。"
                        f"外部知識やこの記憶以外の情報は使わないでください。\n\n"
                        f"{_ctx or '(no memory information)'}"  # LLM prompt body (kept JP)
                    )
                    _eng = _adata["ENGINE"]["LLM"][_eng_name]
                    _resp = ""
                    for _p, _r, _c in _dmfm_t.call_function_by_name(
                            _eng["FUNC_NAME"], _q, _sys, _eng, [], [], {}, False):
                        if _r:
                            _resp += _r
                    _hist_key = f"_{key_prefix}_hist__{user_id}"
                    st.session_state.setdefault(_hist_key, [])
                    st.session_state[_hist_key].append({
                        "agent": f"{user_id} (User Twin / {_eng_name})",
                        "query": _q, "response": _resp,
                        "context": _ctx or "",
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    })
                except Exception as e:
                    st.error(f"Execution error: {type(e).__name__}: {e}")
        _hist = st.session_state.get(f"_{key_prefix}_hist__{user_id}", [])
        if _hist and _hist[-1].get("context"):
            with st.expander("Context (User Twin)"):
                st.text(_hist[-1]["context"][:4000])
        for _h in _hist:
            with st.chat_message("user"):
                st.markdown(f"**[{_h['timestamp']}] {_h['agent']}**")
                st.markdown(_h["query"])
            with st.chat_message("assistant"):
                st.markdown(_h["response"])

    def _um_group_twin(user_ids, key_prefix="ume_cross"):
        """Chat with a representative AI for the cohort (Group Twin).

        - Generate the system prompt from the target data (Persona + Nowaday) via the LLM; manual edits allowed.
        - Append a stats block: Big5 / basic-emotion means + top-5 secondary emotions.
        - Only LLM engines of the sidebar-selected agent are selectable for chat (plain LLM).
        """
        import DigiM_FoundationModel as _dmfm_g
        st.markdown("---")
        st.subheader("Chat with this Group Twin")
        if not user_ids:
            st.caption("Please select target users.")
            return
        try:
            _adata = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
        except Exception:
            _adata = st.session_state.get("agent_data", {}) or {}
        _el = dma.get_engine_list(_adata, model_type="LLM")
        if not _el:
            st.caption("The selected agent has no LLM engines defined.")
            return
        _ed = _adata.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", _el[0])
        _eng_name = st.selectbox("LLM Engine:", _el,
                                 index=_el.index(_ed) if _ed in _el else 0,
                                 key=f"{key_prefix}_g_engine")
        _eng = _adata["ENGINE"]["LLM"][_eng_name]

        _bk = f"_{key_prefix}_gtwin_sys"
        if st.button("Generate / regenerate system prompt (Persona + Nowaday)", key=f"{key_prefix}_g_gen"):
            with st.spinner("Generating..."):
                st.session_state[_bk] = ux.build_group_twin_prompt(user_ids, "", _eng)
        _base = st.text_area("System prompt (editable)",
                             value=st.session_state.get(_bk, ""), height=170,
                             key=f"{key_prefix}_g_sysbox")

        _b5s = ux.cohort_big5_stats(user_ids, "")
        _es = ux.cohort_basic_emotion_stats(user_ids, "")
        _sec = ux.agg_secondary_emotions(user_ids, "")
        _stat = (
            "\n\n【この集団の統計】\n"
            "・Big5平均: " + "、".join(f"{ux.BIG5_JA.get(t,t)}={_b5s[t]['mean']:.2f}"  # stats block label (kept JP)
                                       for t in ux.BIG5_TRAITS)
            + "\n・基本感情平均: " + "、".join(f"{ux.PLUTCHIK_JA.get(e,e)}={_es[e]['mean']:.2f}"  # stats block label (kept JP)
                                              for e in ux.PLUTCHIK_PRIMARY)
            + "\n・二次感情Top5: " + ("、".join(f"{ux.PLUTCHIK_JA.get(k,k)}({c})"  # stats block label (kept JP)
                                               for k, c in _sec.most_common(5)) or "なし")
        )
        with st.expander("Stats block that will be attached"):
            st.text(_stat)

        _q = st.text_area("Question:", height=90, key=f"{key_prefix}_g_q",
                          placeholder="e.g. Which value does this cohort prioritize most?")
        if _q and st.button("Ask", key=f"{key_prefix}_g_ask"):
            with st.spinner("Generating response..."):
                try:
                    _sys = (_base or "You represent this user cohort.") + _stat
                    _resp = ""
                    for _p, _r, _c in _dmfm_g.call_function_by_name(
                            _eng["FUNC_NAME"], _q, _sys, _eng, [], [], {}, False):
                        if _r:
                            _resp += _r
                    st.session_state.setdefault(f"_{key_prefix}_g_hist", [])
                    st.session_state[f"_{key_prefix}_g_hist"].append({
                        "agent": f"Group Twin ({len(user_ids)} users / {_eng_name})",
                        "query": _q, "response": _resp,
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    })
                except Exception as e:
                    st.error(f"Execution error: {type(e).__name__}: {e}")
        for _h in st.session_state.get(f"_{key_prefix}_g_hist", []):
            with st.chat_message("user"):
                st.markdown(f"**[{_h['timestamp']}] {_h['agent']}**")
                st.markdown(_h["query"])
            with st.chat_message("assistant"):
                st.markdown(_h["response"])

    _tab_edit, _tab_deep, _tab_cross = st.tabs(
        ["My Memory", "User Understanding (Individual)", "User Understanding (Group)"])

    # ===== Tab: User Understanding (Individual) =====
    with _tab_deep:
        _uid = st.selectbox("User:", _all_users, key="ume_deep_user")
        _b = ux.load_bundle(_uid, "")
        _p = _b["persona"] or {}

        st.markdown("#### Persona (long-term profile)")
        if _p:
            if _p.get("role"):
                st.markdown(f"**Role:** {_p.get('role')}")
            if _p.get("summary_text"):
                st.caption(_p.get("summary_text"))
            _b5 = _p.get("big5") or {}
            _appr = []  # (label, score) for radar
            _b5rows = []  # for table (trait/score only)
            for t in ux.BIG5_TRAITS:
                _it = _b5.get(t)
                if not isinstance(_it, dict):
                    continue
                _stt = (_it.get("status") or "").strip().lower()
                if _stt == "deleted":
                    continue
                _sc = float(_it.get("score", 0.5) or 0.5)
                _appr.append((ux.BIG5_JA.get(t, t), _sc))
                _b5rows.append({"Trait": ux.BIG5_JA.get(t, t), "Score": _sc})
            if _appr:
                _c1, _c2 = st.columns([1, 1])
                with _c1:
                    st.pyplot(_radar([l for l, _ in _appr], [v for _, v in _appr],
                                     "Big5 (approved+pending)"))
                with _c2:
                    st.dataframe(pd.DataFrame(_b5rows), hide_index=True)
            else:
                st.caption("Big5 is not yet populated (see the review-needed section below)")

            # 6-attribute visualization (treemap -> data table)
            _PFLD_COLORS = {
                "expertise": "#2E86AB",
                "recurring_interests": "#A23B72",
                "values_principles": "#F18F01",
                "constraints": "#C73E1D",
                "communication_style": "#3CB371",
                "avoid_topics": "#7B68EE",
            }
            _PFLD_JA = {
                "expertise": "Expertise", "recurring_interests": "Interests",
                "values_principles": "Values", "constraints": "Constraints",
                "communication_style": "Tone", "avoid_topics": "Topics to avoid",
            }
            _PSTATUS_COLOR = {
                "approved": "#2E8B57", "pending": "#FFA500", "deleted": "#A0A0A0",
            }
            _has_p_items = any((_p.get(_pf) or []) for _pf in _PFLD_COLORS)
            if _has_p_items:
                st.markdown("**Persona attribute visualization (3 layouts shown together for comparison)**")
                _stat_sel = st.multiselect("Status filter",
                                            ["approved", "pending", "deleted"],
                                            default=["approved", "pending"],
                                            key="ume_deep_pfield_status")
                _stat_norm = {s.lower() for s in _stat_sel}
                _by_pfield = {pf: [] for pf in _PFLD_COLORS}
                for _pf in _PFLD_COLORS:
                    for _it in (_p.get(_pf) or []):
                        if not isinstance(_it, dict):
                            continue
                        _st = (_it.get("status") or "pending").lower()
                        if _st not in _stat_norm:
                            continue
                        _lbl = (_it.get("label") or "").strip()
                        if not _lbl:
                            continue
                        _conf = float(_it.get("confidence") or 0.0)
                        _by_pfield[_pf].append({"label": _lbl, "confidence": _conf, "status": _st})
                _total_items = sum(len(v) for v in _by_pfield.values())

                if _total_items == 0:
                    st.caption("No attributes match the selected status filter")
                else:
                    # ===== Treemap =====
                    st.markdown("##### Treemap (row = category / area = confidence ratio / color = category)")
                    import matplotlib.patches as _mpatches_t
                    import textwrap as _tw_t
                    _field_totals = {pf: sum(x["confidence"] for x in its)
                                     for pf, its in _by_pfield.items() if its}
                    _grand = sum(_field_totals.values())
                    # Larger figure + bigger font for label readability
                    _fig_t, _ax_t = plt.subplots(figsize=(11, 6))
                    _canvas_w, _canvas_h = 100.0, 100.0
                    _MAX_LBL_CHARS = 32  # Max label characters (truncate with ellipsis when exceeded)
                    _LBL_FS = 11         # Label font size
                    _CONF_FS = 9         # confidence font size
                    _cur_y = 0.0
                    for _pf, _its in _by_pfield.items():
                        if not _its:
                            continue
                        _strip_h = _canvas_h * _field_totals[_pf] / max(_grand, 1e-9)
                        _items_sorted = sorted(_its, key=lambda x: x["confidence"], reverse=True)
                        _f_total = max(_field_totals[_pf], 1e-9)
                        _cur_x = 0.0
                        for _x in _items_sorted:
                            _w_r = _canvas_w * _x["confidence"] / _f_total
                            _rect = _mpatches_t.Rectangle(
                                (_cur_x, _cur_y), _w_r, _strip_h,
                                facecolor=_PFLD_COLORS[_pf], edgecolor="white", linewidth=1.5)
                            _ax_t.add_patch(_rect)
                            # Wrap & truncate: derive per-line max chars and max lines from rectangle size
                            if _w_r > 5 and _strip_h > 4:
                                _chars_per_line = max(3, int(_w_r * 0.50))
                                _max_lines = max(1, int(_strip_h / 4.5))
                                _budget = max(1, _chars_per_line * _max_lines - 1)
                                _lbl_t = _x["label"]
                                if len(_lbl_t) > min(_MAX_LBL_CHARS, _budget):
                                    _lbl_t = _lbl_t[:max(1, min(_MAX_LBL_CHARS, _budget))] + "…"
                                _wrapped = _tw_t.fill(_lbl_t, width=_chars_per_line,
                                                      break_long_words=True, break_on_hyphens=False)
                                # Main label (slightly above center) and confidence value (bottom)
                                _ax_t.text(_cur_x + _w_r / 2, _cur_y + _strip_h * 0.42,
                                           _wrapped, ha="center", va="center",
                                           fontsize=_LBL_FS, color="white",
                                           fontfamily="IPAexGothic", linespacing=1.1)
                                _ax_t.text(_cur_x + _w_r / 2, _cur_y + _strip_h * 0.85,
                                           f"({_x['confidence']:.2f})",
                                           ha="center", va="center",
                                           fontsize=_CONF_FS, color="white",
                                           fontfamily="IPAexGothic")
                            _cur_x += _w_r
                        _cur_y += _strip_h
                    _ax_t.set_xlim(0, _canvas_w)
                    _ax_t.set_ylim(_canvas_h, 0)
                    _ax_t.axis("off")
                    plt.tight_layout()
                    st.pyplot(_fig_t)
                    plt.close(_fig_t)
                    # Category color legend (shown below)
                    _tm_legend = " &nbsp;&nbsp; ".join(
                        f"<span style='color:{_c};font-weight:bold;font-size:1.05em'>■ {_PFLD_JA[_k]}</span>"
                        for _k, _c in _PFLD_COLORS.items()
                    )
                    st.markdown(_tm_legend, unsafe_allow_html=True)

                    # ===== Data table =====
                    st.markdown("##### Data table (category = color / confidence = progress bar / sortable & searchable)")
                    _rows_a = []
                    for _pf, _its in _by_pfield.items():
                        for _x in _its:
                            _rows_a.append({
                                "Category": _PFLD_JA[_pf], "Label": _x["label"],
                                "confidence": _x["confidence"], "status": _x["status"],
                            })
                    _df_a = pd.DataFrame(_rows_a)
                    # Color the Category column to match the treemap; color the status column by status
                    _ja_to_color = {_PFLD_JA[_k]: _c for _k, _c in _PFLD_COLORS.items()}
                    def _style_pfld_col(_vals):
                        return [f"color: {_ja_to_color.get(_v, '#000')}; font-weight: bold"
                                for _v in _vals]
                    def _style_status_col(_vals):
                        return [f"color: {_PSTATUS_COLOR.get(str(_v).lower(), '#000')}; font-weight: bold"
                                for _v in _vals]
                    try:
                        _df_show = (_df_a.style
                                    .apply(_style_pfld_col, subset=["Category"])
                                    .apply(_style_status_col, subset=["status"]))
                    except Exception:
                        _df_show = _df_a
                    st.dataframe(
                        _df_show, hide_index=True, use_container_width=True,
                        column_config={
                            "confidence": st.column_config.ProgressColumn(
                                "confidence", min_value=0.0, max_value=1.0, format="%.2f"),
                        },
                    )
        else:
            st.caption("Persona has not been generated yet")

        st.markdown("#### Nowaday (recent trends)")
        if _b["nowaday"]:
            # Select the snapshot (sorted by generated_at descending; first is latest)
            _nws_d = sorted(
                _b["nowaday"],
                key=lambda m: m.get("generated_at") or "",
                reverse=True,
            )
            _nw_opts_d = {f"{m.get('period','')} @ {m.get('generated_at','')}": m for m in _nws_d}
            _osel_d = st.selectbox("Snapshot (period @ generated_at; top is latest)",
                                    list(_nw_opts_d.keys()),
                                    index=0, key="ume_deep_nw_sel")
            _nw = _nw_opts_d[_osel_d]
            st.markdown(f"**Period:** {_nw.get('period','')}")
            if _nw.get("summary_text"):
                st.caption(_nw["summary_text"])
            _be = _nw.get("basic_emotions") or {}
            _vals = [float(_be.get(e, 0) or 0) for e in ux.PLUTCHIK_PRIMARY]
            if any(v > 0 for v in _vals):
                _ec1, _ec2 = st.columns([1, 1])
                with _ec1:
                    st.pyplot(_radar([ux.PLUTCHIK_JA.get(e, e) for e in ux.PLUTCHIK_PRIMARY],
                                     _vals, "Basic emotions (intensity)"))
                with _ec2:
                    st.dataframe(pd.DataFrame(
                        [{"Trait": ux.PLUTCHIK_JA.get(e, e),
                          "Score": round(float(_be.get(e, 0) or 0), 2)}
                         for e in ux.PLUTCHIK_PRIMARY]), hide_index=True)
            if _nw.get("secondary_emotions"):
                st.markdown("**Secondary emotions:** " + ", ".join(
                    ux.PLUTCHIK_JA.get(s, s) for s in _nw["secondary_emotions"]))
            for _lbl, _k in (("Recurring", "recurring_topics"), ("Emerging", "emerging"),
                             ("Declining", "declining"), ("Shifts", "shifts")):
                if _nw.get(_k):
                    st.markdown(f"**{_lbl}:** " + ", ".join(str(x) for x in _nw[_k]))
        else:
            st.caption("Nowaday has not been generated yet")

        st.markdown("#### History emotion trajectory")
        _traj_all = ux.user_emotion_trajectory(_uid, "")
        if _traj_all:
            _def_end = now_time.date()
            _def_start = (now_time - timedelta(days=30)).date()
            _rng = st.date_input(
                "Period (filtered by this user's History dates)",
                value=(_def_start, _def_end), key="ume_deep_traj_period",
            )
            if isinstance(_rng, (list, tuple)) and len(_rng) == 2:
                _s, _e = _rng[0].isoformat(), _rng[1].isoformat()
            elif isinstance(_rng, (list, tuple)) and len(_rng) == 1:
                _s, _e = _rng[0].isoformat(), _def_end.isoformat()
            else:
                _s, _e = _rng.isoformat(), _def_end.isoformat()
            _traj = [(d, t, es) for d, t, es in _traj_all if _s <= d <= _e]
            st.caption(f"Target {_s} - {_e}: {len(_traj)} / total {len(_traj_all)}")
            if _traj:
                _rows = []
                for _d, _t, _emos in _traj:
                    _row = {"date": _d}
                    for _e2 in _emos:
                        _row[ux.PLUTCHIK_JA.get(_e2, _e2)] = _row.get(ux.PLUTCHIK_JA.get(_e2, _e2), 0) + 1
                    _rows.append(_row)
                _df = pd.DataFrame(_rows).fillna(0)
                if not _df.empty and len(_df.columns) > 1:
                    _agg = _df.groupby("date").sum(numeric_only=True)
                    st.area_chart(_agg)
                with st.expander(f"Per-session emotion log ({len(_traj)} sessions)"):
                    st.dataframe(pd.DataFrame(
                        [{"date": d, "topic": t, "emotions": "、".join(ux.PLUTCHIK_JA.get(e, e) for e in es)}
                         for d, t, es in reversed(_traj)], ), hide_index=True)
            else:
                st.caption("No History entries in the specified period")
        else:
            st.caption("History has not been generated yet")

        _rev = ux.persona_review_items(_uid, "")
        if _rev["big5"] or _rev["lists"]:
            with st.expander("Review-needed (pending) items"):
                if _rev["big5"]:
                    st.markdown("**Big5:** " + ", ".join(
                        f"{ux.BIG5_JA.get(t,t)}(score={s},conf={c})" for t, s, c in _rev["big5"]))
                for _f, _items in _rev["lists"].items():
                    st.markdown(f"**{_f}:** " + ", ".join(_items))

        # ============ Agent relationship / communication analysis ============
        st.markdown("---")
        st.markdown("### Relationship with Agent")
        _ua_ag = st.selectbox(
            "Conversation partner agent",
            st.session_state.agent_list,
            index=(st.session_state.agent_list.index(st.session_state.agent_id)
                   if st.session_state.get("agent_id") in st.session_state.agent_list else 0),
            key="ume_deep_ua_agent",
        )
        _ua_af = next((a["FILE"] for a in st.session_state.agents if a["AGENT"] == _ua_ag), None)
        if _ua_af:
            import glob as _glob_ua
            import json as _json_ua
            import json as _json
            import re as _re
            from collections import Counter as _Cnt_ua
            from datetime import datetime as _dt_ua, date as _date_ua, timedelta as _td_ua

            _FAR_FUTURE_UA = _date_ua(2099, 12, 31)
            _today_ua = _dt_ua.now().date()
            try:
                _default_from_ua = _date_ua(_today_ua.year - 1, _today_ua.month, _today_ua.day)
            except ValueError:
                _default_from_ua = _date_ua(_today_ua.year - 1, 2, 28)

            _pcol1, _pcol2 = st.columns(2)
            _ua_period_from = _pcol1.date_input(
                "Period From:", value=_default_from_ua,
                min_value=_date_ua(2000, 1, 1), max_value=_FAR_FUTURE_UA,
                key="ume_deep_ua_period_from")
            _ua_period_to = _pcol2.date_input(
                "Period To:", value=_today_ua,
                min_value=_date_ua(2000, 1, 1), max_value=_FAR_FUTURE_UA,
                key="ume_deep_ua_period_to")
            st.caption("* Specify the period and press \"Run analysis\" to filter the panels from activity to Knowledge references with that period.")

            def _ua_scan(uid, af, p_from, p_to):
                _pf_s = p_from.isoformat()
                _pt_s = p_to.isoformat()
                _result = []
                for _sf in sorted(_glob_ua.glob("user/session2*"), reverse=True):
                    _p = os.path.join(_sf, "chat_memory.json")
                    if not os.path.exists(_p):
                        continue
                    try:
                        _d = _json_ua.load(open(_p, encoding="utf-8"))
                    except Exception:
                        continue
                    # Seq 1 is gone once old turns are pruned; any turn's SETTING carries user_info.
                    _seq1_st = next((_d[_k].get("SETTING") or {} for _k in sorted((_k for _k in _d if str(_k).isdigit()), key=int)
                                     if isinstance(_d[_k], dict) and (_d[_k].get("SETTING") or {}).get("user_info")), {})
                    if (_seq1_st.get("user_info") or {}).get("USER_ID") != uid:
                        continue
                    _sid = os.path.basename(_sf).replace("session", "")
                    for _sk, _sv in _d.items():
                        if not isinstance(_sv, dict):
                            continue
                        for _bk, _bv in _sv.items():
                            if _bk == "SETTING" or not isinstance(_bv, dict):
                                continue
                            _st_ = _bv.get("setting") or {}
                            if _st_.get("agent_file") != af:
                                continue
                            _q = ((_bv.get("prompt") or {}).get("query") or {}).get("input", "") or ""
                            _r = dmu.answer_body(((_bv.get("response") or {}).get("text", "")) or "")
                            _ts = ((_bv.get("response") or {}).get("timestamp", "")
                                   or (_bv.get("prompt") or {}).get("timestamp", ""))
                            _tsd = _ts[:10] if _ts else ""
                            if _tsd and not (_pf_s <= _tsd <= _pt_s):
                                continue
                            _kref = ((_bv.get("response") or {}).get("reference") or {}).get("knowledge_rag", []) or []
                            _result.append({
                                "session_id": _sid,
                                "session_name": _st_.get("session_name", ""),
                                "seq": _sk, "sub_seq": _bk,
                                "query": _q, "response": _r, "timestamp": _ts,
                                "knowledge_rag": _kref,
                            })
                return _result

            _run_btn = st.button("Run analysis", key="ume_deep_ua_run", type="primary",
                                  help="Aggregate the dialog history and render each panel")
            _cache_key = f"_ume_deep_ua_cache_{_uid}_{_ua_af}"
            if _run_btn:
                with st.spinner("Scanning dialog history..."):
                    _scan_result = _ua_scan(_uid, _ua_af, _ua_period_from, _ua_period_to)
                _chunk_refs_tmp = {}
                for _s in _scan_result:
                    for _kref in (_s.get("knowledge_rag") or []):
                        try:
                            _rd = dmu.parse_log_template(_kref)
                        except Exception:
                            continue
                        _bk = _rd.get("DB") or _rd.get("bucket")
                        _rid = str(_rd.get("ID") or _rd.get("id") or "")
                        if not (_bk and _rid):
                            continue
                        _chunk_refs_tmp.setdefault((_bk, _rid), []).append({
                            "sQ": float(_rd.get("similarity_Q") or 0.0),
                            "sA": float(_rd.get("similarity_A") or 0.0),
                            "ts": _s.get("timestamp", ""),
                        })
                _chunk_meta_tmp = {}
                _all_chunks_by_bn = {}
                _col_to_rag_name_ua = {}
                _agent_data_ua = {}
                try:
                    _agent_data_ua = dmu.read_json_file(_ua_af, agent_folder_path) or {}
                except Exception:
                    _agent_data_ua = {}
                for _kn_entry in _agent_data_ua.get("KNOWLEDGE", []):
                    _rn_v = _kn_entry.get("RAG_NAME")
                    if not _rn_v:
                        continue
                    for _dt_entry in _kn_entry.get("DATA", []):
                        _dn = _dt_entry.get("DATA_NAME", "")
                        if _dn:
                            _col_to_rag_name_ua[_dn] = _rn_v
                _bns_to_fetch = sorted(set(list(_col_to_rag_name_ua.keys()) + [b for b, _ in _chunk_refs_tmp.keys()]))
                if _bns_to_fetch:
                    with st.spinner("Fetching RAG metadata..."):
                        for _bn in _bns_to_fetch:
                            try:
                                _rows = dmc.get_rag_collection_data(_bn)
                                _all_chunks_by_bn[_bn] = _rows
                                for _row in _rows:
                                    _rid2 = str(_row.get("id") or "")
                                    _chunk_meta_tmp[(_bn, _rid2)] = _row
                            except Exception:
                                pass
                st.session_state[_cache_key] = {
                    "seqs": _scan_result,
                    "chunk_refs": _chunk_refs_tmp,
                    "chunk_meta": _chunk_meta_tmp,
                    "all_chunks_by_bn": _all_chunks_by_bn,
                    "col_to_rag_name": _col_to_rag_name_ua,
                    "period_from": _ua_period_from, "period_to": _ua_period_to,
                }
            _cached = st.session_state.get(_cache_key)
            if _cached is None:
                st.caption("Pick an agent and period, then press \"Run analysis\" to display results.")
            elif not _cached.get("seqs"):
                st.info(f"No dialog history between \"{_uid}\" and \"{_ua_ag}\" (period: {_ua_period_from} - {_ua_period_to})")
            else:
                _ua_seqs = _cached["seqs"]
                _chunk_refs = _cached["chunk_refs"]
                _chunk_meta = _cached["chunk_meta"]
                _all_chunks_by_bn = _cached.get("all_chunks_by_bn", {})
                _col_to_rag_name_ua = _cached.get("col_to_rag_name", {})
                _cached_pf = _cached.get("period_from")
                _cached_pt = _cached.get("period_to")
                _hist_by_sid = {h.get("session_id"): h for h in (_b.get("history") or [])}
                _sess_ids = sorted(set(s["session_id"] for s in _ua_seqs))
                from datetime import datetime as _dt_a, timedelta as _td_a
                from collections import Counter as _Cnt_a

                st.caption(f"Target period: **{_cached_pf} - {_cached_pt}** / sessions: {len(_sess_ids)} / turns: {len(_ua_seqs)}")

                # ===== 1. Basic summary =====
                st.markdown("#### Summary")
                _kc = st.columns(5)
                _kc[0].metric("Sessions", len(_sess_ids))
                _kc[1].metric("Turns", len(_ua_seqs))
                _total_chars = sum(len(s["query"]) + len(s["response"]) for s in _ua_seqs)
                _kc[2].metric("Total chars", f"{_total_chars:,}")
                _avg_turns_per = round(len(_ua_seqs) / max(len(_sess_ids), 1), 1)
                _kc[3].metric("Avg turns/session", _avg_turns_per)
                _last_ts = max((s["timestamp"] for s in _ua_seqs if s["timestamp"]), default="")
                _kc[4].metric("Last contact", _last_ts[:10] if _last_ts else "-")

                # ===== 2. Activity trend =====
                st.markdown("#### Activity trend")
                _gran = st.selectbox("Granularity", ["月", "週", "日"], index=0, key="ume_deep_ua_actgran")  # values are JP because the bucket logic matches on them

                def _gkey(_ts, _g):
                    if not _ts:
                        return "Unset"
                    if _g == "月":  # "Month"
                        return _ts[:7]
                    if _g == "日":  # "Day"
                        return _ts[:10]
                    try:
                        _tt = pd.Timestamp(_ts[:10])
                        _ws = (_tt - pd.Timedelta(days=int(_tt.weekday()))).date()
                        return f"{_ws.year}-{_ws.month}-{_ws.day}+w"
                    except Exception:
                        return _ts[:7]
                _by_g_s = _Cnt_a(); _by_g_t = _Cnt_a()
                _sess_first_g = {}
                for s in _ua_seqs:
                    _k = _gkey(s["timestamp"], _gran)
                    _by_g_t[_k] += 1
                    if s["session_id"] not in _sess_first_g:
                        _sess_first_g[s["session_id"]] = _k
                for _sid_x, _k in _sess_first_g.items():
                    _by_g_s[_k] += 1
                _keys = sorted(set(_by_g_s.keys()) | set(_by_g_t.keys()))
                if _keys:
                    _fig_act, _ax_act = plt.subplots(figsize=(10, 3.6))
                    _ax_act.bar(_keys, [_by_g_s[k] for k in _keys],
                                color="#4A90D9", alpha=0.75, label="Sessions")
                    _ax2 = _ax_act.twinx()
                    _ax2.plot(_keys, [_by_g_t[k] for k in _keys],
                              color="#E74C3C", marker="o", label="Turns")
                    _ax_act.set_ylabel("Sessions", color="#4A90D9")
                    _ax2.set_ylabel("Turns", color="#E74C3C")
                    _ax_act.set_xticks(range(len(_keys)))
                    _ax_act.set_xticklabels(_keys, rotation=45, ha="right", fontsize=9)
                    _ax_act.grid(True, alpha=0.3)
                    plt.tight_layout()
                    st.pyplot(_fig_act); plt.close(_fig_act)
                else:
                    st.caption("No data in the target period")

                # ===== 3. Conversation pattern (KMeans on Q chars x R chars + LLM explanation) =====
                st.markdown("#### Conversation pattern")
                _qlens_all = [len(s["query"]) for s in _ua_seqs]
                _rlens_all = [len(s["response"]) for s in _ua_seqs]
                _qmin_a, _qmax_a = (min(_qlens_all), max(_qlens_all)) if _qlens_all else (0, 0)
                _rmin_a, _rmax_a = (min(_rlens_all), max(_rlens_all)) if _rlens_all else (0, 0)
                _avg_q = sum(_qlens_all) / max(len(_qlens_all), 1)
                _avg_r = sum(_rlens_all) / max(len(_rlens_all), 1)
                _kpc = st.columns(3)
                _kpc[0].metric("Avg query chars", int(_avg_q))
                _kpc[1].metric("Avg response chars", int(_avg_r))
                _kpc[2].metric("Response/query ratio", f"{(_avg_r / max(_avg_q, 1)):.1f}x")

                _fq1, _fq2 = st.columns(2)
                if _qmax_a > _qmin_a:
                    _qr = _fq1.slider("Query-char range", min_value=int(_qmin_a), max_value=int(_qmax_a),
                                      value=(int(_qmin_a), int(_qmax_a)), key="ume_deep_ua_qrange")
                else:
                    _qr = (int(_qmin_a), int(_qmax_a)); _fq1.caption(f"Query chars: {int(_qmin_a)} (single value)")
                if _rmax_a > _rmin_a:
                    _rr = _fq2.slider("Response-char range", min_value=int(_rmin_a), max_value=int(_rmax_a),
                                      value=(int(_rmin_a), int(_rmax_a)), key="ume_deep_ua_rrange")
                else:
                    _rr = (int(_rmin_a), int(_rmax_a)); _fq2.caption(f"Response chars: {int(_rmin_a)} (single value)")
                _filt_qr = [s for s in _ua_seqs
                            if _qr[0] <= len(s["query"]) <= _qr[1] and _rr[0] <= len(s["response"]) <= _rr[1]]

                _kc1, _kc2 = st.columns([1, 3])
                _kk = _kc1.number_input("Number of clusters (k)", min_value=2, max_value=8, value=3,
                                         step=1, key="ume_deep_ua_kmeans_k")
                _run_cl = _kc2.button("Run clustering (KMeans)", key="ume_deep_ua_kmeans_run")
                _cl_cache_key = f"_ume_deep_ua_kmeans_{_uid}_{_ua_af}"
                if _run_cl:
                    if len(_filt_qr) < int(_kk):
                        st.warning(f"Not enough data ({len(_filt_qr)} rows) for k={_kk}")
                    else:
                        try:
                            from sklearn.cluster import KMeans as _KM_qr
                            _Xqr = [[len(s["query"]), len(s["response"])] for s in _filt_qr]
                            _km_qr = _KM_qr(n_clusters=int(_kk), random_state=0, n_init=10).fit(_Xqr)
                            _labels_qr = _km_qr.labels_.tolist()
                            _items_cl = []
                            for s, _lb in zip(_filt_qr, _labels_qr):
                                _items_cl.append({**s, "Cluster": int(_lb)})
                            st.session_state[_cl_cache_key] = {
                                "items": _items_cl, "k": int(_kk),
                                "centers": _km_qr.cluster_centers_.tolist(),
                            }
                            st.session_state[f"{_cl_cache_key}_names"] = None
                        except Exception as _e:
                            st.warning(f"KMeans error: {_e}")

                _clc_qr = st.session_state.get(_cl_cache_key)
                _names_qr = st.session_state.get(f"{_cl_cache_key}_names") or {}
                _fig_qa, _ax_qa = plt.subplots(figsize=(9, 4.4))
                from matplotlib.lines import Line2D as _L2D_qr
                if _clc_qr and (_clc_qr.get("items") or []):
                    _items_show = [it for it in (_clc_qr.get("items") or [])
                                   if _qr[0] <= len(it["query"]) <= _qr[1]
                                   and _rr[0] <= len(it["response"]) <= _rr[1]]
                    _cmap_qr_lbl = sorted(set(it["Cluster"] for it in _items_show))
                    _tab_qr = plt.cm.get_cmap("tab10", max(len(_cmap_qr_lbl), 1))
                    _c2col = {cl: _tab_qr(i) for i, cl in enumerate(_cmap_qr_lbl)}
                    for it in _items_show:
                        _ax_qa.scatter(len(it["query"]), len(it["response"]),
                                       color=_c2col.get(it["Cluster"], "gray"),
                                       alpha=0.7, s=55, edgecolors="white", linewidths=0.6)
                    _lh_qr = [_L2D_qr([0], [0], linestyle="", label="[Cluster]")]
                    for cl in _cmap_qr_lbl:
                        _nm = _names_qr.get(str(int(cl))) or _names_qr.get(int(cl))
                        _lab_qr = f"C{int(cl)}: {str(_nm)[:14]}" if _nm else f"Cluster {int(cl)}"
                        _lh_qr.append(_L2D_qr([0], [0], marker="o", linestyle="",
                                              color=_c2col[cl], markersize=8, label=_lab_qr))
                    _ax_qa.legend(handles=_lh_qr, loc="upper left", bbox_to_anchor=(1.02, 1), fontsize=8)
                    _ax_qa.set_title(f"Per-seq query x response chars (KMeans k={_clc_qr.get('k')})")
                else:
                    _u_m = sorted(set(s["timestamp"][:7] for s in _filt_qr if s["timestamp"]))
                    _m_idx = {m: i for i, m in enumerate(_u_m)}
                    _cmap_qa = plt.cm.get_cmap("viridis", max(len(_u_m), 1))
                    for s in _filt_qr:
                        _col_q = _cmap_qa(_m_idx.get(s["timestamp"][:7], 0)) if s["timestamp"] else "gray"
                        _ax_qa.scatter(len(s["query"]), len(s["response"]),
                                       color=_col_q, alpha=0.65, s=50, edgecolors="white", linewidths=0.6)
                    _ax_qa.set_title("Per-seq query x response chars (color = month)")
                _ax_qa.set_xlabel("Query chars (per seq)"); _ax_qa.set_ylabel("Response chars (per seq)")
                _ax_qa.grid(True, alpha=0.3)
                plt.tight_layout()
                st.pyplot(_fig_qa); plt.close(_fig_qa)

                if _clc_qr and _clc_qr.get("items"):
                    def _cl_qa_ctx():
                        _cc = st.session_state.get(_cl_cache_key)
                        if not _cc:
                            return ""
                        _txt = ("KMeans clustering result on (per-seq) query x response chars.\n"
                                f"k={_cc.get('k')}\n")
                        _by_cl = {}
                        for it in (_cc.get("items") or []):
                            _by_cl.setdefault(int(it["Cluster"]), []).append(it)
                        for _cl in sorted(_by_cl.keys()):
                            _xs = _by_cl[_cl]
                            _qq = [len(s["query"]) for s in _xs]
                            _rr2 = [len(s["response"]) for s in _xs]
                            _txt += (f"\n[Cluster {int(_cl)}] ({len(_xs)} rows) "
                                     f"query chars avg={sum(_qq)/len(_qq):.0f} (min={min(_qq)}, max={max(_qq)}), "
                                     f"response chars avg={sum(_rr2)/len(_rr2):.0f} (min={min(_rr2)}, max={max(_rr2)})\n")
                            for s in _xs[:3]:
                                _txt += f"  - Q: {s['query'][:80]} / R: {s['response'][:80]}\n"
                        _txt += "\nNote each cluster's characteristics (interaction nature) succinctly from the user-agent relationship perspective."
                        return _txt

                    def _cl_qa_post(resp):
                        _m = _re.search(r"```json\s*(\{.*?\})\s*```", resp, _re.DOTALL) or _re.search(r"(\{[^{}]*\})", resp, _re.DOTALL)
                        if _m:
                            try:
                                _raw = _json.loads(_m.group(1))
                                st.session_state[f"{_cl_cache_key}_names"] = {str(k): str(v)[:14] for k, v in _raw.items()}
                            except Exception:
                                pass
                        return _re.sub(r"```json\s*\{.*?\}\s*```\s*", "", resp, count=1, flags=_re.DOTALL).strip()
                    _explanation_block("_ume_deep_ua_qa_expl", "Cluster Analyst UME", "agent_23DataAnalyst.json",
                                       _cl_qa_ctx, "Conversation cluster", "ume_deep_ua_qa", postprocess=_cl_qa_post)

                # ===== 4. Emotional tone =====
                st.markdown("#### Emotional tone")
                st.caption("Source: User Memory **history** table (history.emotions: emotion tags estimated by the LLM per session). Basic emotions are normalized by max to a radar; secondary emotions are the top-N by occurrence.")
                _emo_c = _Cnt_a()
                for sid in _sess_ids:
                    _h = _hist_by_sid.get(sid)
                    if _h:
                        for _e in (_h.get("emotions") or []):
                            _emo_c[_e] += 1
                if _emo_c:
                    _basic_vals = [_emo_c.get(e, 0) for e in ux.PLUTCHIK_PRIMARY]
                    _mx = max(_basic_vals) if max(_basic_vals) > 0 else 1
                    _bvals_n = [v / _mx for v in _basic_vals]
                    _ec1, _ec2 = st.columns([1, 1])
                    with _ec1:
                        st.pyplot(_radar([ux.PLUTCHIK_JA.get(e, e) for e in ux.PLUTCHIK_PRIMARY],
                                          _bvals_n, "Basic emotion occurrence ratio (normalized)"))
                    with _ec2:
                        _sec_pairs = [(_e, _emo_c[_e]) for _e in _emo_c if _e in ux.PLUTCHIK_SECONDARY]
                        _sec_pairs.sort(key=lambda x: x[1], reverse=True)
                        if _sec_pairs:
                            st.markdown("**Top secondary emotions**")
                            st.dataframe(
                                pd.DataFrame([{"Emotion": ux.PLUTCHIK_JA.get(e, e), "Count": c}
                                              for e, c in _sec_pairs[:10]]),
                                hide_index=True, use_container_width=True)
                        else:
                            st.caption("No secondary-emotion data")
                else:
                    st.caption("No emotion data")

                # ===== 5. Compatibility score =====
                st.markdown("#### Compatibility score")
                st.caption("Source: chat_memory.json (query chars / response chars / RAG references / timestamps) + User Memory **history** table (axis_tags.interests). Continuity = dialog span (months) / 12, Frequency = turns / active months / 20, Focus = top interest tag ratio * 2, Richness = avg response chars / 500, Engagement = avg query chars / 200, Knowledge use = avg RAG references / 5. All clipped to 0..1.")
                _all_ts = sorted([s["timestamp"] for s in _ua_seqs if s["timestamp"]])
                _span_months = 0
                if len(_all_ts) >= 2:
                    try:
                        _t0 = _dt_a.fromisoformat(_all_ts[0][:10])
                        _t1 = _dt_a.fromisoformat(_all_ts[-1][:10])
                        _span_months = max(0, (_t1.year - _t0.year) * 12 + (_t1.month - _t0.month))
                    except Exception:
                        _span_months = 0
                _continuity = min(_span_months / 12.0, 1.0)
                _active_months = len(set(s["timestamp"][:7] for s in _ua_seqs if s["timestamp"])) or 1
                _frequency = min((len(_ua_seqs) / _active_months) / 20.0, 1.0)
                _ax_int_c = _Cnt_a()
                for sid in _sess_ids:
                    _h = _hist_by_sid.get(sid)
                    if _h:
                        for _x in ((_h.get("axis_tags") or {}).get("interests") or []):
                            _ax_int_c[_x] += 1
                _top_share = 0.0
                _all_int_n = sum(_ax_int_c.values())
                if _all_int_n > 0 and _ax_int_c:
                    _top_share = _ax_int_c.most_common(1)[0][1] / _all_int_n
                _focus = min(_top_share * 2.0, 1.0)
                _richness = min(_avg_r / 500.0, 1.0)
                _engagement = min(_avg_q / 200.0, 1.0)
                _kn_per_turn = sum(len(s["knowledge_rag"]) for s in _ua_seqs) / max(len(_ua_seqs), 1)
                _knowledge_use = min(_kn_per_turn / 5.0, 1.0)
                _comp_labels = ["Continuity", "Frequency", "Focus", "Richness", "Engagement", "Knowledge use"]
                _comp_vals = [_continuity, _frequency, _focus, _richness, _engagement, _knowledge_use]
                _crc1, _crc2 = st.columns([1, 1])
                with _crc1:
                    st.pyplot(_radar(_comp_labels, _comp_vals, "Compatibility score", vmax=1.0))
                with _crc2:
                    st.dataframe(
                        pd.DataFrame([{"Axis": _l, "Score (0-1)": round(_v, 2)}
                                      for _l, _v in zip(_comp_labels, _comp_vals)]),
                        hide_index=True, use_container_width=True)
                    _verdict = []
                    _verdict.append("Long-term" if _continuity >= 0.5 else ("Ongoing" if _continuity >= 0.2 else "Short-term"))
                    _verdict.append("High-frequency" if _frequency >= 0.5 else ("Medium-frequency" if _frequency >= 0.2 else "Low-frequency"))
                    _verdict.append("Focused" if _focus >= 0.5 else "Multi-theme")
                    _verdict.append("Verbose-response" if _richness >= 0.5 else "Concise-response")
                    _verdict.append("High-knowledge-use" if _knowledge_use >= 0.5 else ("Medium-knowledge-use" if _knowledge_use >= 0.2 else "Low-knowledge-use"))
                    st.markdown(f"**Relationship label:** {' / '.join(_verdict)}")

                # ===== 6. Theme overlap =====
                st.markdown("#### Theme overlap")
                st.caption("Source: User Memory **history** table (history.axis_tags: interests / values / constraints). Aggregated only over conversations with this agent.")
                _ax_c = {"interests": _Cnt_a(), "values": _Cnt_a(), "constraints": _Cnt_a()}
                for sid in _sess_ids:
                    _h = _hist_by_sid.get(sid)
                    if _h:
                        _at = _h.get("axis_tags") or {}
                        for _ck in _ax_c:
                            for _x in (_at.get(_ck) or []):
                                _ax_c[_ck][_x] += 1
                _tc1, _tc2, _tc3 = st.columns(3)
                for _ic, (_jl, _ck, _co) in enumerate([
                    ("Interests", "interests", _tc1),
                    ("Values", "values", _tc2),
                    ("Constraints", "constraints", _tc3),
                ]):
                    with _co:
                        st.markdown(f"**{_jl}**")
                        _items = _ax_c[_ck].most_common(10)
                        if _items:
                            st.dataframe(pd.DataFrame(_items, columns=["Item", "Count"]),
                                         hide_index=True, use_container_width=True)
                        else:
                            st.caption("—")

                # ===== 7. Knowledge references (scatter + list, KE-Overall style) =====
                st.markdown("#### Knowledge references (scatter + list)")
                st.caption("Source: chat_memory.json `response.reference.knowledge_rag` + RAG collection metadata (including vector_data_value_text). The scatter plots **all RAG data as of the period's end (<= Period To)**; within that, only **chunks referenced in the period** are shown in category colors (others in light gray). Dot Size has the same 3 modes as Knowledge Explorer Overall.")

                if not _all_chunks_by_bn:
                    st.caption("No RAG-reference history in the target period")
                else:
                    import io as _io_kn
                    import numpy as _np_k
                    _cat_color_map_kn = {}
                    try:
                        _cmj = dmms.load("category_map") or dmu.read_json_file("sample_category_map.json", mst_folder_path)
                        _cat_color_map_kn = (_cmj or {}).get("CategoryColor", {})
                    except Exception:
                        _cat_color_map_kn = {}

                    _kc_l, _kc_r = st.columns([1, 1])
                    _kn_dim = _kc_l.radio("Dimension Reduction:", ["PCA", "t-SNE"], index=0, horizontal=True, key="ume_deep_ua_kn_dim")
                    _kn_size_mode = _kc_r.radio("Dot Size:", ["Uniform", "Newer=Larger", "Highlight Period"], index=0, horizontal=True, key="ume_deep_ua_kn_size")
                    _kn_exclude_private = st.checkbox("Exclude Private Data", value=True, key="ume_deep_ua_kn_excl_priv")
                    _kn_hl_from = None
                    _kn_hl_to = None
                    if _kn_size_mode == "Highlight Period":
                        _h1k, _h2k = st.columns(2)
                        _kn_hl_from = _h1k.date_input("Highlight Period From:", value=_cached_pf,
                                                      min_value=_date_ua(2000, 1, 1), max_value=_FAR_FUTURE_UA,
                                                      key="ume_deep_ua_kn_hl_from")
                        _kn_hl_to = _h2k.date_input("Highlight Period To:", value=_cached_pt,
                                                    min_value=_date_ua(2000, 1, 1), max_value=_FAR_FUTURE_UA,
                                                    key="ume_deep_ua_kn_hl_to")
                    _kn_tsne_perp = 30
                    if _kn_dim == "t-SNE":
                        _kn_tsne_perp = int(st.number_input("Perplexity:", value=30, step=1, min_value=2,
                                                            key="ume_deep_ua_kn_tsne_perp"))

                    def _norm_date(_s):
                        try:
                            return pd.to_datetime(str(_s)).date()
                        except Exception:
                            return None

                    def _png_kn(_fig):
                        _buf = _io_kn.BytesIO()
                        _fig.savefig(_buf, format="png", dpi=140, bbox_inches="tight")
                        plt.close(_fig)
                        return _buf.getvalue()

                    def _build_scatter(_rows_with_bn, _title):
                        """_rows_with_bn: list of dicts with '__bn__' key per row. Plots all chunks <=period_to,
                        colors only those referenced in period, others lightgray.
                        Returns (png_bytes, df_for_table)."""
                        if not _rows_with_bn:
                            return None, pd.DataFrame()
                        _kept = []
                        for _r in _rows_with_bn:
                            if _kn_exclude_private:
                                _pv = _r.get("private")
                                if _pv is True or str(_pv).lower() == "true":
                                    continue
                            _cd = _r.get("create_date")
                            _d = _norm_date(_cd)
                            if _d is not None and _d > _cached_pt:
                                continue
                            _v = _r.get("vector_data_value_text")
                            if not _v:
                                continue
                            _kept.append(_r)
                        if not _kept:
                            return None, pd.DataFrame()
                        _df_in = pd.DataFrame(_kept)
                        try:
                            _df_red, _info = dmva.reduce_dimensions(
                                _df_in, method=_kn_dim,
                                params={"perplexity": _kn_tsne_perp} if _kn_dim == "t-SNE" else {})
                        except Exception as _e:
                            return None, pd.DataFrame()
                        _x = _df_red["X1"].values
                        _y = _df_red["X2"].values
                        _ids = _df_red["id"].astype(str).tolist()
                        _bns = [_r.get("__bn__", "") for _r in _kept]
                        _rags = [_r.get("__rag_name__", "") for _r in _kept]
                        _cats = (_df_red["category"].fillna("Unset").astype(str).tolist()
                                 if "category" in _df_red.columns else ["Unset"] * len(_ids))
                        _titles = (_df_red["title"].fillna("").astype(str).tolist()
                                   if "title" in _df_red.columns else _ids)
                        _cdates = (_df_red["create_date"].fillna("").astype(str).tolist()
                                   if "create_date" in _df_red.columns else [""] * len(_ids))
                        _is_ref = [((_bns[_i], _ids[_i]) in _chunk_refs) for _i in range(len(_ids))]
                        _cats_in_period = sorted(set(_cats[_i] for _i in range(len(_ids)) if _is_ref[_i]))
                        _tab_c = plt.cm.get_cmap("tab10", max(len(_cats_in_period), 1))
                        _cat2col = {}
                        for _i, _c in enumerate(_cats_in_period):
                            _cat2col[_c] = _cat_color_map_kn.get(_c) or _tab_c(_i)
                        _sizes = [50] * len(_ids)
                        if _kn_size_mode == "Newer=Larger":
                            _ds = pd.to_datetime(_cdates, errors="coerce")
                            if _ds.notna().any():
                                _mn = _ds.min().timestamp(); _mx = _ds.max().timestamp()
                                _rg = _mx - _mn if _mx > _mn else 1
                                _sizes = [10 + 190 * ((_dx.timestamp() - _mn) / _rg) if pd.notna(_dx) else 10 for _dx in _ds]
                        elif _kn_size_mode == "Highlight Period" and _kn_hl_from is not None and _kn_hl_to is not None:
                            _hf = _kn_hl_from.isoformat(); _ht = _kn_hl_to.isoformat()
                            _sizes = []
                            for _i_ in range(len(_ids)):
                                _hit = False
                                if _is_ref[_i_]:
                                    for _r2 in (_chunk_refs.get((_bns[_i_], _ids[_i_])) or []):
                                        _tsd = (_r2.get("ts") or "")[:10]
                                        if _tsd and _hf <= _tsd <= _ht:
                                            _hit = True; break
                                _sizes.append(220 if _hit else 25)
                        _fig, _ax = plt.subplots(figsize=(9, 6))
                        _gray = (0.55, 0.55, 0.55, 0.6)
                        _gx = []; _gy = []; _gs = []
                        for _i_ in range(len(_ids)):
                            if not _is_ref[_i_]:
                                _gx.append(_x[_i_]); _gy.append(_y[_i_]); _gs.append(_sizes[_i_])
                        if _gx:
                            _ax.scatter(_gx, _gy, color=_gray, s=_gs, edgecolors="white", linewidths=0.4)
                        for _c in _cats_in_period:
                            _xs = []; _ys = []; _ss = []
                            for _i_ in range(len(_ids)):
                                if _is_ref[_i_] and _cats[_i_] == _c:
                                    _xs.append(_x[_i_]); _ys.append(_y[_i_]); _ss.append(_sizes[_i_])
                            if _xs:
                                _ax.scatter(_xs, _ys, color=_cat2col[_c], s=_ss, alpha=0.85,
                                            edgecolors="white", linewidths=0.6)
                        from matplotlib.lines import Line2D as _L2D_kn
                        _lh = []
                        _lh.append(_L2D_kn([0], [0], marker="o", linestyle="",
                                            markerfacecolor=_gray, markeredgecolor="white",
                                            markersize=8, label="Not referenced in period"))
                        for _c in _cats_in_period:
                            _lh.append(_L2D_kn([0], [0], marker="o", linestyle="",
                                                color=_cat2col[_c], markersize=8, label=_c))
                        if _lh:
                            _ax.legend(handles=_lh, loc="upper left", bbox_to_anchor=(1.02, 1), fontsize=8)
                        _ax.set_title(f"{_kn_dim} | {_title} (chunks≤{_cached_pt}, n={len(_ids)})\n{_info}")
                        _ax.grid(True, alpha=0.3)
                        _ax.set_xlabel("X1"); _ax.set_ylabel("X2")
                        _png = _png_kn(_fig)
                        _rows_out = []
                        for _i_ in range(len(_ids)):
                            _refs2 = _chunk_refs.get((_bns[_i_], _ids[_i_])) or []
                            _sQs = [r["sQ"] for r in _refs2]
                            _arr = _np_k.array([r["sQ"] - r["sA"] for r in _refs2]) if _refs2 else _np_k.array([])
                            _rows_out.append({
                                "RAG_NAME": _rags[_i_],
                                "Bucket": _bns[_i_],
                                "ID": _ids[_i_],
                                "Title": _titles[_i_],
                                "Category": _cats[_i_],
                                "CreateDate": _cdates[_i_],
                                "X1": round(float(_x[_i_]), 3),
                                "X2": round(float(_y[_i_]), 3),
                                "Ref count": len(_refs2),
                                "Ref in period": "Y" if _is_ref[_i_] else "",
                                "Avg similarity_Q": round(float(sum(_sQs) / len(_sQs)), 3) if _sQs else None,
                                "Knowledge utility (sum)": round(float(_arr.sum()), 3) if _refs2 else None,
                                "Knowledge utility (avg)": round(float(_arr.mean()), 3) if _refs2 else None,
                                "Knowledge utility (median)": round(float(_np_k.median(_arr)), 3) if _refs2 else None,
                                "Knowledge utility (max)": round(float(_arr.max()), 3) if _refs2 else None,
                                "Knowledge utility (min)": round(float(_arr.min()), 3) if _refs2 else None,
                                "Knowledge utility (var)": round(float(_arr.var()), 3) if _refs2 else None,
                            })
                        return _png, pd.DataFrame(_rows_out)

                    _total_rows = []
                    _rows_by_rag = {}
                    for _bn, _rs in _all_chunks_by_bn.items():
                        _rn = _col_to_rag_name_ua.get(_bn, _bn)
                        for _r in (_rs or []):
                            _r2 = dict(_r)
                            _r2["__bn__"] = _bn
                            _r2["__rag_name__"] = _rn
                            _r2["id"] = str(_r.get("id") or "")
                            _total_rows.append(_r2)
                            _rows_by_rag.setdefault(_rn, []).append(_r2)
                    if _total_rows:
                        st.markdown("**Total**")
                        try:
                            _png_t, _df_t = _build_scatter(_total_rows, _title="Total")
                        except Exception as _e:
                            _png_t, _df_t = None, pd.DataFrame()
                            st.warning(f"Error drawing Total: {_e}")
                        if _png_t is not None:
                            st.image(_png_t)
                        if not _df_t.empty:
                            st.dataframe(
                                _df_t.sort_values(["Ref in period", "Ref count"], ascending=[False, False]),
                                hide_index=True, use_container_width=True, height=320)

                    st.markdown("**Per RAG_NAME (2 columns)**")
                    try:
                        _agent_data_disp = dmu.read_json_file(_ua_af, agent_folder_path) or {}
                    except Exception:
                        _agent_data_disp = {}
                    _rag_order = [_kn.get("RAG_NAME") for _kn in _agent_data_disp.get("KNOWLEDGE", []) if _kn.get("RAG_NAME")]
                    _rag_keys = [_r for _r in _rag_order if _r in _rows_by_rag] + \
                                sorted([_r for _r in _rows_by_rag.keys() if _r not in _rag_order])
                    _rag_panels = []
                    for _rn in _rag_keys:
                        try:
                            _png_b, _df_b = _build_scatter(_rows_by_rag[_rn], _title=f"RAG_NAME: {_rn}")
                        except Exception as _e:
                            _png_b, _df_b = None, pd.DataFrame()
                            st.warning(f"Error drawing {_rn}: {_e}")
                        if _png_b is not None:
                            _rag_panels.append((_rn, _png_b, _df_b))
                    for _i in range(0, len(_rag_panels), 2):
                        _row = _rag_panels[_i:_i + 2]
                        _cols = st.columns(len(_row))
                        for _j, (_rn, _pb, _df_b) in enumerate(_row):
                            _cols[_j].image(_pb, caption=f"RAG_NAME: {_rn}")
                    for _rn, _pb, _df_b in _rag_panels:
                        if not _df_b.empty:
                            with st.expander(f"Data list: {_rn}", expanded=False):
                                st.dataframe(
                                    _df_b.sort_values(["Ref in period", "Ref count"], ascending=[False, False]),
                                    hide_index=True, use_container_width=True, height=320)

        _um_twin_chat(_uid, "ume_deep")

    # ===== Tab: Group understanding =====
    with _tab_cross:
        import DigiM_VAnalytics as _dmva_g
        st.markdown("#### Select target users")
        _cohort = st.multiselect("Target users", _all_users,
                                  default=list(_all_users), key="ume_cross_users")
        st.caption(f"{len(_cohort)} selected")
        if not _cohort:
            st.info("Please select at least one target user.")
        else:
            _b5L = [ux.BIG5_JA.get(t, t) for t in ux.BIG5_TRAITS]
            _emL = [ux.PLUTCHIK_JA.get(e, e) for e in ux.PLUTCHIK_PRIMARY]

            # ---------- Persona ----------
            st.markdown("### Persona")
            _b5s = ux.cohort_big5_stats(_cohort, "")
            _pc1, _pc2 = st.columns([1, 1])
            with _pc1:
                st.pyplot(_radar3(_b5L, [
                    ("Max", "#d62728", [_b5s[t]["max"] for t in ux.BIG5_TRAITS]),
                    ("Mean", "#1f77b4", [_b5s[t]["mean"] for t in ux.BIG5_TRAITS]),
                    ("Min", "#2ca02c", [_b5s[t]["min"] for t in ux.BIG5_TRAITS]),
                ], "Big5 (max / mean / min)"))
            with _pc2:
                st.dataframe(pd.DataFrame([
                    {"Trait": ux.BIG5_JA.get(t, t), "Max": _b5s[t]["max"],
                     "Mean": _b5s[t]["mean"], "Min": _b5s[t]["min"]}
                    for t in ux.BIG5_TRAITS]), hide_index=True)

            _ptext = "\n".join(ux.persona_text(u, "") for u in _cohort)
            _pf = ux.word_freq(_ptext)
            if _pf:
                _wcf = _dmva_g.make_wordcloud_figure(_pf, title="Persona", width=560, height=300)
                if _wcf is not None:
                    st.pyplot(_wcf)

            _pkmax = max(2, len(_cohort))
            _pk = st.number_input("Persona cluster count", 2, _pkmax,
                                  min(3, _pkmax), key="ume_cross_pk")
            if st.button("Run Persona clustering", key="ume_cross_pcl"):
                st.session_state["_ume_pcluster"] = ux.cluster_users(
                    [(u, ux.persona_text(u, "")) for u in _cohort], int(_pk), "")
                st.session_state["_ume_pexp"] = None
            _pcl = st.session_state.get("_ume_pcluster")
            if _pcl:
                if _pcl.get("error"):
                    st.warning(_pcl["error"])
                else:
                    st.caption(_pcl["info"])
                    st.dataframe(_pcl["df"], hide_index=True)
                    if st.button("Explain clusters (Persona)", key="ume_cross_pexp_btn"):
                        with st.spinner("Generating explanation..."):
                            st.session_state["_ume_pexp"] = ux.explain_clusters(_pcl["summary"])
                    if st.session_state.get("_ume_pexp"):
                        st.markdown(st.session_state["_ume_pexp"])

            # ---------- Nowaday ----------
            st.markdown("### Nowaday")
            _es = ux.cohort_basic_emotion_stats(_cohort, "")
            _nc1, _nc2 = st.columns([1, 1])
            with _nc1:
                st.pyplot(_radar3(_emL, [
                    ("Max", "#d62728", [_es[e]["max"] for e in ux.PLUTCHIK_PRIMARY]),
                    ("Mean", "#1f77b4", [_es[e]["mean"] for e in ux.PLUTCHIK_PRIMARY]),
                    ("Min", "#2ca02c", [_es[e]["min"] for e in ux.PLUTCHIK_PRIMARY]),
                ], "Basic emotions (max / mean / min)"))
            with _nc2:
                st.dataframe(pd.DataFrame([
                    {"Emotion": ux.PLUTCHIK_JA.get(e, e), "Max": _es[e]["max"],
                     "Mean": _es[e]["mean"], "Min": _es[e]["min"]}
                    for e in ux.PLUTCHIK_PRIMARY]), hide_index=True)

            _sec = ux.agg_secondary_emotions(_cohort, "")
            if _sec:
                st.markdown("**Secondary-emotion ranking (total count)**")
                st.dataframe(pd.DataFrame([
                    {"Secondary emotion": ux.PLUTCHIK_JA.get(k, k), "Count": c}
                    for k, c in _sec.most_common()]), hide_index=True)

            _nfc = ux.nowaday_field_corpus(_cohort, "")
            st.markdown("**Nowaday word cloud**")
            _wcc = st.columns(2)
            for _i, (_fk, _fl) in enumerate(
                    [("summary", "Summary"), ("recurring", "Recurring"),
                     ("emerging", "Emerging"), ("declining", "Declining"), ("shifts", "Shifts")]):
                _fr = ux.word_freq(_nfc.get(_fk, ""))
                if _fr:
                    _wf = _dmva_g.make_wordcloud_figure(_fr, title=_fl, width=360, height=220)
                    if _wf is not None:
                        _wcc[_i % 2].pyplot(_wf)
                else:
                    _wcc[_i % 2].caption(f"{_fl}: no data")

            _nkmax = max(2, len(_cohort))
            _nk = st.number_input("Nowaday cluster count", 2, _nkmax,
                                  min(3, _nkmax), key="ume_cross_nk")
            if st.button("Run Nowaday clustering", key="ume_cross_ncl"):
                st.session_state["_ume_ncluster"] = ux.cluster_users(
                    [(u, ux.nowaday_text(u, "")) for u in _cohort], int(_nk), "")
                st.session_state["_ume_nexp"] = None
            _ncl = st.session_state.get("_ume_ncluster")
            if _ncl:
                if _ncl.get("error"):
                    st.warning(_ncl["error"])
                else:
                    st.caption(_ncl["info"])
                    st.dataframe(_ncl["df"], hide_index=True)
                    if st.button("Explain clusters (Nowaday)", key="ume_cross_nexp_btn"):
                        with st.spinner("Generating explanation..."):
                            st.session_state["_ume_nexp"] = ux.explain_clusters(_ncl["summary"])
                    if st.session_state.get("_ume_nexp"):
                        st.markdown(st.session_state["_ume_nexp"])

            # ---------- History emotion trajectory (total) ----------
            st.markdown("### History emotion trajectory (total)")
            _ht = ux.cohort_history_emotion_totals(_cohort, "")
            if _ht:
                st.bar_chart(pd.Series(
                    {ux.PLUTCHIK_JA.get(k, k): v for k, v in _ht.items()}, name="Count"))
                st.caption(f"Total across all History entries for the {len(_cohort)} selected users: "
                           + "、".join(f"{ux.PLUTCHIK_JA.get(k,k)}={v}"
                                       for k, v in list(_ht.items())[:8]))
            else:
                st.caption("History has not been generated yet")

            # ---------- Chat with this Group Twin ----------
            _um_group_twin(_cohort, "ume_cross")

    # ===== Tab: My Memory (view/edit own memory only) =====
    with _tab_edit:
        import DigiM_UserMemory as _dmum_e
        _me = st.session_state.get("user_id", "")
        st.caption(f"Target: **{_me}** (you can edit only your own user memory)")
        if not _me:
            st.info("Could not identify the logged-in user.")
        else:
            _mb = ux.load_bundle(_me, "")
            _emo_all = list(ux.PLUTCHIK_PRIMARY) + list(ux.PLUTCHIK_SECONDARY)
            _stat_opts = ["approved", "pending", "deleted"]

            # ---- Persona ----
            with st.expander("Edit Persona (long-term)", expanded=True):
                _pr = _mb["persona"] or {}
                if not _pr:
                    st.caption("Persona has not been generated yet")
                else:
                    _role = st.text_input("Role", value=_pr.get("role", ""), key="ume_e_role")
                    # Regenerate the Persona Summary draft (not persisted until the save button is pressed)
                    _pcg1, _pcg2 = st.columns([1, 4])
                    if _pcg1.button("Regenerate Summary draft", key="ume_e_regen_persona"):
                        import DigiM_GeneUserMemory as _gum
                        with st.spinner("Regenerating Persona summary..."):
                            try:
                                _draft = _gum.merge_persona(_pr.get("service_id", ""), _me, save=False)
                                if _draft and _draft.get("summary_text"):
                                    st.session_state["ume_e_summary"] = _draft["summary_text"]
                                    st.session_state.sidebar_message = "Regenerated Persona summary draft (apply via \"Save Persona\")"
                                    st.rerun()
                                else:
                                    st.warning("Could not regenerate (a Nowaday profile is required)")
                            except Exception as e:
                                st.error(f"Regeneration error: {type(e).__name__}: {e}")
                    _pcg2.caption("* Generating a draft does NOT save it; press \"Save Persona\" below.")
                    _summary = st.text_area("Summary text", value=_pr.get("summary_text", ""),
                                            height=120, key="ume_e_summary")
                    _flds = {
                        "expertise": "Expertise", "recurring_interests": "Interests",
                        "values_principles": "Values", "constraints": "Constraints",
                        "communication_style": "Tone / explanation preference", "avoid_topics": "Topics to avoid",
                    }
                    for _f, _jl in _flds.items():
                        _items = _pr.get(_f) or []
                        if not _items:
                            continue
                        st.markdown(f"**{_jl}**")
                        for _i, _it in enumerate(_items):
                            if not isinstance(_it, dict):
                                continue
                            _cc1, _cc2, _cc3 = st.columns([6, 2, 1])
                            _cc1.text_input(f"l_{_f}_{_i}", value=_it.get("label", ""),
                                            key=f"ume_e_lbl_{_f}_{_i}", label_visibility="collapsed")
                            _cs = (_it.get("status") or "pending").lower()
                            _cs = _cs if _cs in _stat_opts else "pending"
                            _cc2.selectbox(f"s_{_f}_{_i}", _stat_opts,
                                           index=_stat_opts.index(_cs),
                                           key=f"ume_e_st_{_f}_{_i}", label_visibility="collapsed")
                            _cc3.markdown(
                                f"<div style='padding-top:.4em;color:#888;font-size:.8em'>conf {float(_it.get('confidence') or 0):.2f}</div>",
                                unsafe_allow_html=True)
                    # Big5
                    _b5 = _pr.get("big5") or {}
                    if _b5:
                        st.markdown("**Big5**")
                        for _t in ux.BIG5_TRAITS:
                            _bi = _b5.get(_t) or {}
                            _bc1, _bc2, _bc3 = st.columns([3, 3, 2])
                            _bc1.markdown(f"{ux.BIG5_JA.get(_t,_t)}")
                            _bc2.number_input(f"score_{_t}", min_value=0.0, max_value=1.0,
                                              value=float(_bi.get("score", 0.5) or 0.5), step=0.05,
                                              key=f"ume_e_b5sc_{_t}", label_visibility="collapsed")
                            _bs = (_bi.get("status") or "pending").lower()
                            _bs = _bs if _bs in _stat_opts else "pending"
                            _bc3.selectbox(f"b5st_{_t}", _stat_opts,
                                           index=_stat_opts.index(_bs),
                                           key=f"ume_e_b5st_{_t}", label_visibility="collapsed")
                    if st.button("Save Persona", key="ume_e_save_persona"):
                        _upd = dict(_pr)
                        _upd["role"] = st.session_state.get("ume_e_role", _upd.get("role", ""))
                        _upd["summary_text"] = st.session_state.get("ume_e_summary", _upd.get("summary_text", ""))
                        for _f in _flds:
                            _items = _pr.get(_f) or []
                            _ni = []
                            for _i, _it in enumerate(_items):
                                if not isinstance(_it, dict):
                                    continue
                                _ni.append({
                                    "label": st.session_state.get(f"ume_e_lbl_{_f}_{_i}", _it.get("label", "")),
                                    "confidence": float(_it.get("confidence") or 0.0),
                                    "status": st.session_state.get(f"ume_e_st_{_f}_{_i}", _it.get("status") or "pending"),
                                    "evidence": _it.get("evidence") or [],
                                })
                            _upd[_f] = _ni
                        if _b5:
                            _nb5 = dict(_b5)
                            for _t in ux.BIG5_TRAITS:
                                _src = dict(_b5.get(_t) or {})
                                _src["score"] = float(st.session_state.get(f"ume_e_b5sc_{_t}", _src.get("score", 0.5)))
                                _src["status"] = st.session_state.get(f"ume_e_b5st_{_t}", _src.get("status") or "pending")
                                _src.setdefault("confidence", 0.0)
                                _nb5[_t] = _src
                            _upd["big5"] = _nb5
                        _upd["last_reviewed"] = _dmum_e.now_ts()
                        _dmum_e.upsert("persona", _upd)
                        st.session_state.sidebar_message = "Saved Persona"
                        st.rerun()

            # ---- Nowaday ----
            with st.expander("Edit Nowaday (recent trends)"):
                # Generate a new snapshot (with a period; appended as new, never overwrites existing snapshots)
                st.markdown("**Generate a new snapshot**")
                _ngc1, _ngc2, _ngc3 = st.columns([1.5, 1.5, 1])
                _pmode = _ngc1.selectbox("Period mode",
                                          ["YYYY-MM", "since_YYYY-MM-DD", "rolling_<N>d", "all"],
                                          key="ume_e_nw_pmode")
                _period_val = "all"
                if _pmode == "YYYY-MM":
                    _ym = _ngc2.text_input("YYYY-MM", value=datetime.now().strftime("%Y-%m"), key="ume_e_nw_ym")
                    _period_val = (_ym or "").strip() or datetime.now().strftime("%Y-%m")
                elif _pmode == "since_YYYY-MM-DD":
                    _sd = _ngc2.date_input("Since", value=(datetime.now() - timedelta(days=30)).date(), key="ume_e_nw_sd")
                    _period_val = f"since_{_sd.isoformat()}"
                elif _pmode == "rolling_<N>d":
                    _nd = _ngc2.number_input("N days", min_value=1, max_value=365, value=30, step=1, key="ume_e_nw_nd")
                    _period_val = f"rolling_{int(_nd)}d"
                if _ngc3.button("Generate new snapshot", key="ume_e_nw_gen"):
                    import DigiM_GeneUserMemory as _gum_nw
                    _svc_for_nw = ((_mb.get("nowaday") or [{}])[0].get("service_id", "") if _mb.get("nowaday") else "")
                    with st.spinner(f"Generating Nowaday ({_period_val})..."):
                        try:
                            _new = _gum_nw.build_nowaday_profile(_svc_for_nw, _me, _period_val)
                            if _new:
                                st.session_state.sidebar_message = f"Generated Nowaday snapshot ({_period_val})"
                                st.rerun()
                            else:
                                st.warning("No History entries in the period")
                        except Exception as e:
                            st.error(f"Generation error: {type(e).__name__}: {e}")
                st.markdown("---")
                _nws = sorted(
                    _mb["nowaday"],
                    key=lambda m: m.get("generated_at") or "",
                    reverse=True,
                )
                if not _nws:
                    st.caption("Nowaday has not been generated yet")
                else:
                    # _nws is sorted by generated_at descending; uniquely identified by period @ generation time
                    _nw_opts = {
                        f"{m.get('period','')} @ {m.get('generated_at','')}": m for m in _nws
                    }
                    _osel = st.selectbox("Snapshot (period @ generated_at; top is latest)",
                                         list(_nw_opts.keys()), key="ume_e_nw_period")
                    _nw = _nw_opts[_osel]
                    _psel = _nw.get("period", "")
                    _k = "".join(ch for ch in str(_nw.get("id", _osel)) if ch.isalnum() or ch == "_")
                    _nw_sum = st.text_area("Summary text", value=_nw.get("summary_text", ""),
                                           height=110, key=f"ume_e_nw_sum_{_k}")
                    _listflds = {"recurring_topics": "Recurring topics", "emerging": "Emerging interests",
                                 "declining": "Declining topics", "shifts": "Shifts"}
                    for _lf, _lj in _listflds.items():
                        st.text_area(f"{_lj} (one per line)",
                                     value="\n".join(str(x) for x in (_nw.get(_lf) or [])),
                                     height=80, key=f"ume_e_nw_{_lf}_{_k}")
                    st.markdown("**Basic emotions (intensity 0-1)**")
                    _be = _nw.get("basic_emotions") or {}
                    _bcols = st.columns(4)
                    for _ei, _e in enumerate(ux.PLUTCHIK_PRIMARY):
                        _bcols[_ei % 4].number_input(
                            f"{ux.PLUTCHIK_JA.get(_e,_e)}", min_value=0.0, max_value=1.0,
                            value=float(_be.get(_e, 0) or 0), step=0.05,
                            key=f"ume_e_nw_be_{_e}_{_k}")
                    _sec_cur = [s for s in (_nw.get("secondary_emotions") or []) if s in ux.PLUTCHIK_SECONDARY]
                    st.multiselect("Secondary emotions", list(ux.PLUTCHIK_SECONDARY), default=_sec_cur,
                                   format_func=lambda s: ux.PLUTCHIK_JA.get(s, s),
                                   key=f"ume_e_nw_sec_{_k}")
                    if st.button("Save Nowaday", key=f"ume_e_save_nw_{_k}"):
                        _u = dict(_nw)
                        _u["summary_text"] = st.session_state.get(f"ume_e_nw_sum_{_k}", _u.get("summary_text", ""))
                        for _lf in _listflds:
                            _txt = st.session_state.get(f"ume_e_nw_{_lf}_{_k}", "")
                            _u[_lf] = [ln.strip() for ln in _txt.split("\n") if ln.strip()]
                        _u["basic_emotions"] = {
                            _e: float(st.session_state.get(f"ume_e_nw_be_{_e}_{_k}", 0) or 0)
                            for _e in ux.PLUTCHIK_PRIMARY}
                        _u["secondary_emotions"] = list(st.session_state.get(f"ume_e_nw_sec_{_k}", []))
                        _dmum_e.upsert("nowaday", _u)
                        st.session_state.sidebar_message = f"Saved Nowaday ({_psel})"
                        st.rerun()

            # ---- History ----
            with st.expander("Edit History (session summary)"):
                _hs = _mb["history"]
                if not _hs:
                    st.caption("History has not been generated yet")
                else:
                    _hopts = {
                        f"{str(h.get('create_date') or '')[:16]} | {str(h.get('topic') or '')[:30]} | {h.get('session_id','')}": h
                        for h in _hs}
                    _hsel = st.selectbox("Session", list(_hopts.keys()), key="ume_e_h_sel")
                    _h = _hopts[_hsel]
                    _hk = _h.get("session_id", "x")
                    st.text_input("Topic", value=_h.get("topic", ""), key=f"ume_e_h_topic_{_hk}")
                    st.text_area("Excerpt", value=_h.get("excerpt", ""), height=110,
                                 key=f"ume_e_h_exc_{_hk}")
                    _hemo = [e for e in (_h.get("emotions") or []) if e in _emo_all]
                    st.multiselect("Emotions (Plutchik)", _emo_all, default=_hemo,
                                   format_func=lambda s: ux.PLUTCHIK_JA.get(s, s),
                                   key=f"ume_e_h_emo_{_hk}")
                    st.number_input("confidence", min_value=0.0, max_value=1.0,
                                    value=float(_h.get("confidence") or 0.0), step=0.05,
                                    key=f"ume_e_h_conf_{_hk}")
                    st.checkbox("Active -- uncheck to exclude from lists/context",
                                value=((_h.get("active") or "Y") == "Y"),
                                key=f"ume_e_h_act_{_hk}")
                    if st.button("Save History", key=f"ume_e_save_h_{_hk}"):
                        _u = dict(_h)
                        _u["topic"] = st.session_state.get(f"ume_e_h_topic_{_hk}", _u.get("topic", ""))
                        _u["excerpt"] = st.session_state.get(f"ume_e_h_exc_{_hk}", _u.get("excerpt", ""))
                        _u["emotions"] = list(st.session_state.get(f"ume_e_h_emo_{_hk}", []))
                        _u["confidence"] = float(st.session_state.get(f"ume_e_h_conf_{_hk}", 0.0))
                        _u["active"] = "Y" if st.session_state.get(f"ume_e_h_act_{_hk}", True) else "N"
                        _dmum_e.upsert("history", _u)
                        st.session_state.sidebar_message = "Saved History"
                        st.rerun()

    # =========================================================
    # Export Report
    # =========================================================
    st.markdown("---")
    st.subheader("Export Report")
    if st.button("Generate Report", key="ume_gen_report"):
        _now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _r = [f"# User Memory Explorer {_now}", ""]

        # ---- User understanding (individual) ----
        _ud = st.session_state.get("ume_deep_user")
        if _ud:
            _r.append("## User understanding (individual)")
            _r.append(f"- **Target user:** {_ud}")
            _bd = ux.load_bundle(_ud, "")
            _pp = _bd.get("persona") or {}
            if _pp:
                _r.append(f"- **Role:** {_pp.get('role','') or '-'}")
                if _pp.get("summary_text"):
                    _r.append(f"- **Summary:** {_pp.get('summary_text')}")
                _b5 = _pp.get("big5") or {}
                _b5lines = []
                _b5_radar_pairs = []
                for _t in ux.BIG5_TRAITS:
                    _it = _b5.get(_t) or {}
                    if isinstance(_it, dict) and (_it.get("status") or "").lower() != "deleted":
                        _score = float(_it.get('score', 0.5) or 0.5)
                        _b5lines.append(f"{ux.BIG5_JA.get(_t,_t)}={_score:.2f}({_it.get('status','')})")
                        _b5_radar_pairs.append((ux.BIG5_JA.get(_t, _t), _score))
                if _b5lines:
                    _r.append("- **Big5:** " + ", ".join(_b5lines))
                # Embed the same Big5 radar chart shown on-screen
                if len(_b5_radar_pairs) >= 3:
                    try:
                        _b5_uri = _fig_uri(_radar(
                            [l for l, _ in _b5_radar_pairs],
                            [v for _, v in _b5_radar_pairs],
                            "Big5 (approved+pending)"))
                        if _b5_uri:
                            _r.append("")
                            _r.append(f"![Big5 radar]({_b5_uri})")
                    except Exception:
                        pass
                # Persona 6-attribute treemap — mirrors the on-screen chart
                # when at least one item exists across the 6 fields.
                try:
                    _pfld_colors = {
                        "expertise": "#2E86AB", "recurring_interests": "#A23B72",
                        "values_principles": "#F18F01", "constraints": "#C73E1D",
                        "communication_style": "#3CB371", "avoid_topics": "#7B68EE",
                    }
                    _pfld_ja = {
                        "expertise": "Expertise", "recurring_interests": "Interests",
                        "values_principles": "Values", "constraints": "Constraints",
                        "communication_style": "Tone", "avoid_topics": "Topics to avoid",
                    }
                    _stat_norm = {s.lower() for s in
                                    (st.session_state.get("ume_deep_pfield_status")
                                       or ["approved", "pending"])}
                    _by_pfield = {pf: [] for pf in _pfld_colors}
                    for _pf in _pfld_colors:
                        for _it in (_pp.get(_pf) or []):
                            if not isinstance(_it, dict):
                                continue
                            _stx_ = (_it.get("status") or "pending").lower()
                            if _stx_ not in _stat_norm:
                                continue
                            _lbl_ = (_it.get("label") or "").strip()
                            if not _lbl_:
                                continue
                            _by_pfield[_pf].append({
                                "label": _lbl_,
                                "confidence": float(_it.get("confidence") or 0.0),
                                "status": _stx_,
                            })
                    if sum(len(v) for v in _by_pfield.values()) > 0:
                        import matplotlib
                        matplotlib.use("Agg")
                        import matplotlib.pyplot as _plt_pt
                        import matplotlib.patches as _mpp
                        import textwrap as _twp
                        _ftot = {pf: sum(x["confidence"] for x in its)
                                    for pf, its in _by_pfield.items() if its}
                        _grand = sum(_ftot.values())
                        if _grand > 0:
                            _fig_pt, _ax_pt = _plt_pt.subplots(figsize=(11, 6))
                            _cw, _ch = 100.0, 100.0
                            _cur_y = 0.0
                            for _pf, _its in _by_pfield.items():
                                if not _its:
                                    continue
                                _strip_h = _ch * _ftot[_pf] / _grand
                                _items_sorted = sorted(_its, key=lambda x: x["confidence"], reverse=True)
                                _ft = max(_ftot[_pf], 1e-9)
                                _cur_x = 0.0
                                for _x in _items_sorted:
                                    _wr = _cw * _x["confidence"] / _ft
                                    _rect = _mpp.Rectangle(
                                        (_cur_x, _cur_y), _wr, _strip_h,
                                        facecolor=_pfld_colors[_pf],
                                        edgecolor="white", linewidth=1.5)
                                    _ax_pt.add_patch(_rect)
                                    if _wr > 5 and _strip_h > 4:
                                        _cpl = max(3, int(_wr * 0.50))
                                        _mln = max(1, int(_strip_h / 4.5))
                                        _bud = max(1, _cpl * _mln - 1)
                                        _lb = _x["label"]
                                        if len(_lb) > min(32, _bud):
                                            _lb = _lb[:max(1, min(32, _bud))] + "…"
                                        _wrp = _twp.fill(_lb, width=_cpl,
                                                          break_long_words=True, break_on_hyphens=False)
                                        _ax_pt.text(_cur_x + _wr / 2, _cur_y + _strip_h * 0.42,
                                                     _wrp, ha="center", va="center", fontsize=11,
                                                     color="white", fontfamily="IPAexGothic", linespacing=1.1)
                                        _ax_pt.text(_cur_x + _wr / 2, _cur_y + _strip_h * 0.85,
                                                     f"({_x['confidence']:.2f})", ha="center",
                                                     va="center", fontsize=9, color="white",
                                                     fontfamily="IPAexGothic")
                                    _cur_x += _wr
                                _cur_y += _strip_h
                            _ax_pt.set_xlim(0, _cw)
                            _ax_pt.set_ylim(_ch, 0)
                            _ax_pt.axis("off")
                            _plt_pt.tight_layout()
                            _pt_uri = _fig_uri(_fig_pt)
                            if _pt_uri:
                                _r.append("")
                                _r.append("#### Persona attributes (treemap)")
                                _r.append(f"![Persona attribute treemap]({_pt_uri})")
                                _r.append("")
                                _r.append("_Legend: " + " · ".join(
                                    f"■ {_pfld_ja[_k]}" for _k in _pfld_colors) + "_")
                except Exception:
                    pass
            if _bd["nowaday"]:
                _nw = _bd["nowaday"][0]
                _r.append("")
                _r.append(f"### Nowaday (latest: period={_nw.get('period','')}, generated_at={_nw.get('generated_at','')})")
                if _nw.get("summary_text"):
                    _r.append(_nw["summary_text"])
                _be = _nw.get("basic_emotions") or {}
                _r.append("- **Basic emotions:** " + ", ".join(
                    f"{ux.PLUTCHIK_JA.get(e,e)}={float(_be.get(e,0) or 0):.2f}" for e in ux.PLUTCHIK_PRIMARY))
                # Embed the same emotion radar shown on-screen
                _be_vals = [float(_be.get(e, 0) or 0) for e in ux.PLUTCHIK_PRIMARY]
                if any(v > 0 for v in _be_vals):
                    try:
                        _be_uri = _fig_uri(_radar(
                            [ux.PLUTCHIK_JA.get(e, e) for e in ux.PLUTCHIK_PRIMARY],
                            _be_vals, "Basic emotions (intensity)"))
                        if _be_uri:
                            _r.append("")
                            _r.append(f"![Basic emotions radar]({_be_uri})")
                    except Exception:
                        pass
                if _nw.get("secondary_emotions"):
                    _r.append("- **Secondary emotions:** " + ", ".join(
                        ux.PLUTCHIK_JA.get(s,s) for s in _nw["secondary_emotions"]))
                for _lbl, _k in (("Recurring","recurring_topics"),("Emerging","emerging"),
                                 ("Declining","declining"),("Shifts","shifts")):
                    if _nw.get(_k):
                        _r.append(f"- **{_lbl}:** " + ", ".join(str(x) for x in _nw[_k]))
            _traj_all = ux.user_emotion_trajectory(_ud, "")
            if _traj_all:
                _rng = st.session_state.get("ume_deep_traj_period")
                _s = _e = ""
                if isinstance(_rng, (list, tuple)) and len(_rng) == 2:
                    _s, _e = _rng[0].isoformat(), _rng[1].isoformat()
                    _tj = [t for t in _traj_all if _s <= t[0] <= _e]
                else:
                    _tj = _traj_all
                from collections import Counter as _C
                _ct = _C()
                for _d, _t, _es in _tj:
                    for _x in _es:
                        _ct[ux.PLUTCHIK_JA.get(_x, _x)] += 1
                _r.append("")
                _r.append(f"### History emotion trajectory ({_s or 'all'} - {_e or 'now'}, {len(_tj)} / total {len(_traj_all)})")
                if _ct:
                    _r.append("- **Aggregate:** " + ", ".join(f"{k}={v}" for k, v in _ct.most_common()))
                # Embed the same daily area chart shown on-screen
                if _tj:
                    try:
                        _rows_tr = []
                        for _d, _t, _emos in _tj:
                            _row = {"date": _d}
                            for _e2 in _emos:
                                _jp = ux.PLUTCHIK_JA.get(_e2, _e2)
                                _row[_jp] = _row.get(_jp, 0) + 1
                            _rows_tr.append(_row)
                        _df_tr = pd.DataFrame(_rows_tr).fillna(0)
                        if not _df_tr.empty and len(_df_tr.columns) > 1:
                            import matplotlib
                            matplotlib.use("Agg")
                            import matplotlib.pyplot as _plt_tr
                            _agg_tr = _df_tr.groupby("date").sum(numeric_only=True).sort_index()
                            _fig_tr, _ax_tr = _plt_tr.subplots(figsize=(10, 3.5))
                            _agg_tr.plot.area(ax=_ax_tr, alpha=0.70, linewidth=0.6)
                            _ax_tr.set_xlabel("")
                            _ax_tr.set_ylabel("counts")
                            _ax_tr.grid(True, alpha=0.3)
                            _ax_tr.legend(loc="upper left", bbox_to_anchor=(1.02, 1),
                                            fontsize=8, prop={"family": "IPAexGothic"})
                            _plt_tr.setp(_ax_tr.get_xticklabels(), rotation=45,
                                          ha="right", fontsize=8)
                            _plt_tr.tight_layout()
                            _tr_uri = _fig_uri(_fig_tr)
                            if _tr_uri:
                                _r.append("")
                                _r.append(f"![History emotion trajectory]({_tr_uri})")
                    except Exception:
                        pass
            _dh = st.session_state.get(f"_ume_deep_hist__{_ud}") or []
            if _dh:
                _r.append("")
                _r.append("### Chat with this User Twin")
                for _h in _dh:
                    _r.append(f"- **[{_h.get('timestamp','')}] {_h.get('agent','')}**")
                    _r.append(f"  - Q: {_h.get('query','')}")
                    _r.append(f"  - A: {_h.get('response','')}")

            # Relationship with Agent — emitted only when a "Run analysis" cache
            # exists for (current user, currently-picked agent in the panel).
            _ua_ag_x = st.session_state.get("ume_deep_ua_agent")
            _ua_af_x = None
            if _ua_ag_x:
                _ua_af_x = next(
                    (a["FILE"] for a in st.session_state.agents
                     if a["AGENT"] == _ua_ag_x),
                    None,
                )
            _ua_cache = st.session_state.get(
                f"_ume_deep_ua_cache_{_ud}_{_ua_af_x}"
            ) if _ua_af_x else None
            if _ua_cache and _ua_cache.get("seqs"):
                from collections import Counter as _C_ua
                from datetime import datetime as _dt_ua_ex
                _r.append("")
                _r.append(f"### Relationship with Agent — {_ua_ag_x}")
                _seqs_x = _ua_cache["seqs"]
                _pf_x = _ua_cache.get("period_from")
                _pt_x = _ua_cache.get("period_to")
                _r.append(f"- **Agent:** {_ua_ag_x}")
                _r.append(f"- **Period:** {_pf_x} - {_pt_x}")
                _sess_x = sorted(set(s["session_id"] for s in _seqs_x))
                _r.append(f"- **Sessions:** {len(_sess_x)}")
                _r.append(f"- **Turns:** {len(_seqs_x)}")
                _tot_chars = sum(len(s["query"]) + len(s["response"]) for s in _seqs_x)
                _r.append(f"- **Total chars:** {_tot_chars:,}")
                _avg_t = round(len(_seqs_x) / max(len(_sess_x), 1), 1)
                _r.append(f"- **Avg turns/session:** {_avg_t}")
                _last_ts_x = max((s["timestamp"] for s in _seqs_x if s["timestamp"]), default="")
                if _last_ts_x:
                    _r.append(f"- **Last contact:** {_last_ts_x[:10]}")

                # --- Compatibility score (recomputed from cache, mirrors UI) ---
                _all_ts_x = sorted([s["timestamp"] for s in _seqs_x if s["timestamp"]])
                _span_m = 0
                if len(_all_ts_x) >= 2:
                    try:
                        _t0_x = _dt_ua_ex.fromisoformat(_all_ts_x[0][:10])
                        _t1_x = _dt_ua_ex.fromisoformat(_all_ts_x[-1][:10])
                        _span_m = max(0, (_t1_x.year - _t0_x.year) * 12
                                      + (_t1_x.month - _t0_x.month))
                    except Exception:
                        _span_m = 0
                _continuity = min(_span_m / 12.0, 1.0)
                _active_m = len(set(s["timestamp"][:7]
                                    for s in _seqs_x if s["timestamp"])) or 1
                _frequency = min((len(_seqs_x) / _active_m) / 20.0, 1.0)
                _hist_by_sid_x = {h.get("session_id"): h
                                   for h in (_bd.get("history") or [])}
                _ax_int_x = _C_ua()
                for _sx in _sess_x:
                    _hx = _hist_by_sid_x.get(_sx)
                    if _hx:
                        for _ix in ((_hx.get("axis_tags") or {}).get("interests") or []):
                            _ax_int_x[_ix] += 1
                _all_in_x = sum(_ax_int_x.values())
                _top_share_x = (_ax_int_x.most_common(1)[0][1] / _all_in_x)                     if (_all_in_x and _ax_int_x) else 0.0
                _focus_x = min(_top_share_x * 2.0, 1.0)
                _avgq_x = sum(len(s["query"]) for s in _seqs_x) / max(len(_seqs_x), 1)
                _avgr_x = sum(len(s["response"]) for s in _seqs_x) / max(len(_seqs_x), 1)
                _richness_x = min(_avgr_x / 500.0, 1.0)
                _engagement_x = min(_avgq_x / 200.0, 1.0)
                _kn_pt_x = sum(len(s.get("knowledge_rag", []) or [])
                               for s in _seqs_x) / max(len(_seqs_x), 1)
                _knowuse_x = min(_kn_pt_x / 5.0, 1.0)
                _r.append("")
                _r.append("#### Compatibility score")
                _r.append("| Axis | Score (0-1) |")
                _r.append("|---|---|")
                _comp_pairs = [
                    ("Continuity", _continuity), ("Frequency", _frequency),
                    ("Focus", _focus_x), ("Richness", _richness_x),
                    ("Engagement", _engagement_x), ("Knowledge use", _knowuse_x),
                ]
                for _lbl_x, _v_x in _comp_pairs:
                    _r.append(f"| {_lbl_x} | {_v_x:.2f} |")
                # Embed the same Compatibility radar shown on-screen
                try:
                    _comp_uri = _fig_uri(_radar(
                        [l for l, _ in _comp_pairs],
                        [v for _, v in _comp_pairs],
                        "Compatibility score", vmax=1.0))
                    if _comp_uri:
                        _r.append("")
                        _r.append(f"![Compatibility radar]({_comp_uri})")
                except Exception:
                    pass
                # Activity trend chart — mirrors the on-screen bar+line panel,
                # honoring the granularity currently selected in the UI.
                try:
                    from collections import Counter as _C_act
                    _gran_r = st.session_state.get("ume_deep_ua_actgran", "月")
                    def _gk(_ts, _g):
                        if not _ts: return "Unset"
                        if _g == "月": return _ts[:7]
                        if _g == "日": return _ts[:10]
                        try:
                            _tt = pd.Timestamp(_ts[:10])
                            _ws = (_tt - pd.Timedelta(days=int(_tt.weekday()))).date()
                            return f"{_ws.year}-{_ws.month}-{_ws.day}+w"
                        except Exception:
                            return _ts[:7]
                    _by_s = _C_act(); _by_t = _C_act(); _first = {}
                    for s in _seqs_x:
                        _kk = _gk(s["timestamp"], _gran_r)
                        _by_t[_kk] += 1
                        if s["session_id"] not in _first:
                            _first[s["session_id"]] = _kk
                    for _sid_z, _kk in _first.items():
                        _by_s[_kk] += 1
                    _keys_r = sorted(set(_by_s.keys()) | set(_by_t.keys()))
                    if _keys_r:
                        import matplotlib
                        matplotlib.use("Agg")
                        import matplotlib.pyplot as _plt_at
                        _fig_at, _ax_at = _plt_at.subplots(figsize=(10, 3.6))
                        _ax_at.bar(_keys_r, [_by_s[k] for k in _keys_r],
                                    color="#4A90D9", alpha=0.75, label="Sessions")
                        _ax2 = _ax_at.twinx()
                        _ax2.plot(_keys_r, [_by_t[k] for k in _keys_r],
                                    color="#E74C3C", marker="o", label="Turns")
                        _ax_at.set_ylabel("Sessions", color="#4A90D9")
                        _ax2.set_ylabel("Turns", color="#E74C3C")
                        _ax_at.set_xticks(range(len(_keys_r)))
                        _ax_at.set_xticklabels(_keys_r, rotation=45, ha="right", fontsize=9)
                        _ax_at.grid(True, alpha=0.3)
                        _plt_at.tight_layout()
                        _at_uri = _fig_uri(_fig_at)
                        if _at_uri:
                            _r.append("")
                            _r.append(f"#### Activity trend ({_gran_r})")
                            _r.append(f"![Activity trend]({_at_uri})")
                except Exception:
                    pass
                _verdict_x = []
                _verdict_x.append("Long-term" if _continuity >= 0.5
                                  else ("Ongoing" if _continuity >= 0.2 else "Short-term"))
                _verdict_x.append("High-frequency" if _frequency >= 0.5
                                  else ("Medium-frequency" if _frequency >= 0.2 else "Low-frequency"))
                _verdict_x.append("Focused" if _focus_x >= 0.5 else "Multi-theme")
                _verdict_x.append("Verbose-response" if _richness_x >= 0.5 else "Concise-response")
                _verdict_x.append("High-knowledge-use" if _knowuse_x >= 0.5
                                  else ("Medium-knowledge-use" if _knowuse_x >= 0.2 else "Low-knowledge-use"))
                _r.append(f"- **Relationship label:** {' / '.join(_verdict_x)}")

                # --- Theme overlap (top 10 per axis from history.axis_tags) ---
                _ax_c_x = {"interests": _C_ua(), "values": _C_ua(), "constraints": _C_ua()}
                for _sx in _sess_x:
                    _hx = _hist_by_sid_x.get(_sx)
                    if _hx:
                        _atx = _hx.get("axis_tags") or {}
                        for _ck_x in _ax_c_x:
                            for _ix in (_atx.get(_ck_x) or []):
                                _ax_c_x[_ck_x][_ix] += 1
                if any(_ax_c_x[_k].most_common(1) for _k in _ax_c_x):
                    _r.append("")
                    _r.append("#### Theme overlap (top 10)")
                    for _lbl_x, _ck_x in [
                        ("Interests", "interests"),
                        ("Values", "values"),
                        ("Constraints", "constraints"),
                    ]:
                        _items_x = _ax_c_x[_ck_x].most_common(10)
                        if _items_x:
                            _r.append(
                                f"- **{_lbl_x}:** "
                                + ", ".join(f"{k}({c})" for k, c in _items_x)
                            )

                # --- KMeans conversation clusters (if Run clustering was hit) ---
                _cl_key_x = f"_ume_deep_ua_kmeans_{_ud}_{_ua_af_x}"
                _clc_x = st.session_state.get(_cl_key_x)
                if _clc_x and _clc_x.get("items"):
                    _names_x = st.session_state.get(f"{_cl_key_x}_names") or {}
                    _by_cl_x = _C_ua()
                    for _it in _clc_x["items"]:
                        _by_cl_x[_it.get("Cluster")] += 1
                    _r.append("")
                    _r.append("#### Conversation pattern (KMeans)")
                    _r.append(f"- **k:** {_clc_x.get('k')}")
                    for _cl_x, _n_x in sorted(_by_cl_x.items()):
                        _label_x = _names_x.get(str(_cl_x), f"Cluster {_cl_x}")
                        _r.append(f"  - {_label_x}: {_n_x} turns")
            _r.append("")

        _r.append(f"\n---\nGenerated: {_now}")
        _report_text = "\n".join(_r)
        st.session_state._ume_report = _report_text
        try:
            _label = _ud or ""
            _saved = _ume_save_session(_label or "session")
            st.success(f"Generated report and saved the session: {_saved}")
        except Exception as e:
            st.success("Report generated")
            st.warning(f"Failed to save the session: {e}")

    if st.session_state.get("_ume_report"):
        _rname = f"UserMemoryExplorer_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        st.download_button("Download (.md)", data=st.session_state._ume_report.encode("utf-8"),
                           file_name=f"{_rname}.md", mime="text/markdown", key="ume_dl_md")


### Performance Explorer screen ###
# Categorical order, sequential ramp and the dark steps are one validated
# set: the order is what keeps neighbouring series apart for colour-blind
# readers, so add to the end and do not reorder.
_PE_SERIES_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
_PE_SERIES_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"]
_PE_SEQ = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
_PE_SHAPES = ["circle", "square", "triangle-up", "diamond", "cross",
              "triangle-down", "triangle-right", "triangle-left", "wedge", "arrow"]
# Up to MAX_CLUSTERS colours: the series palette and two more.
_PE_CLUSTER_LIGHT = _PE_SERIES_LIGHT + ["#8a6d3b", "#0f9fb0"]
_PE_CLUSTER_DARK = _PE_SERIES_DARK + ["#b08d57", "#2bb8c9"]
_PE_STATE_KEYS = ("_pe_memo", "_pe_cluster", "_pe_scores", "_pe_topic_expl_history", "_pe_topic_expl_sel",
                  "_pe_div_expl_history", "_pe_div_expl_sel", "_pe_cluster_names", "_pe_dialog", "_pe_opened",
                  "pe_tl_sel")


def _pe_dark():
    return st.get_option("theme.base") == "dark"


def _pe_surface():
    return st.get_option("theme.backgroundColor") or ("#0e1117" if _pe_dark() else "#ffffff")


def _pe_gray():
    return "#6b6b68" if _pe_dark() else "#b9b8b2"


def _pe_series_color(dmpe, values, present, title):
    """Colour encoding with one fixed colour per value, in the order given, and gray for the folded rest."""
    pal = _PE_SERIES_DARK if _pe_dark() else _PE_SERIES_LIGHT
    values = list(values)[:len(pal)]
    dom, rng = values, pal[:len(values)]
    if dmpe.OTHER in present:
        dom, rng = dom + [dmpe.OTHER], rng + [_pe_gray()]
    import altair as alt
    return alt.Color("series:N", title=title, scale=alt.Scale(domain=dom, range=rng))


def _pe_memo(key, fn, store="_pe_memo"):
    # Every tab body runs on every rerun, so anything derived from the scope
    # is computed once and kept until the next "Run analysis".
    _m = st.session_state.setdefault(store, {})
    if key not in _m:
        _m[key] = fn()
    return _m[key]


def _pe_answer_panel(dmpe, sc, turn_ids, tag, top_n, stop, akeys=None, store="_pe_memo"):
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    def _build():
        _terms, _freq = dmpe.response_terms(sc, turn_ids, top_n, stop, akeys=akeys)
        return _terms, dmpe.wordcloud_png(_freq)
    _terms, _png = _pe_memo(("answers", tag, top_n, stop), _build, store)
    if _terms.empty or _png is None:
        st.caption("No text answers for this selection.")
        return
    _c1, _c2 = st.columns([1, 1])
    _c1.image(_png, width="stretch")
    _c2.dataframe(
        _terms, hide_index=True,
        column_config={
            "keyword": st.column_config.TextColumn("Answer keyword"),
            "answers": st.column_config.NumberColumn("Answers", help="Answers that contain the keyword."),
            "share": st.column_config.NumberColumn("Share %", help="Share of the answers in this selection."),
            "lift": st.column_config.NumberColumn("Lift", help="Share here divided by the share across all answers in scope. Above 1 = more typical of this selection."),
            "score": st.column_config.NumberColumn("Score", help="Answers weighted by how rare the keyword is across all answers. The ranking and the word cloud use this."),
        })


def _pe_named(names, code):
    # C1 plus the name the Diversity explanation gave it, as Knowledge Explorer does.
    _n = (names or {}).get(code)
    return f"{code} {_n}" if _n else code


def _pe_selected_row(event):
    try:
        _rows = event.selection.rows
    except Exception:
        return None
    return _rows[0] if _rows else None


def _pe_heatmap(alt, hm, tz, height=250):
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    if hm is None or hm.empty:
        st.caption("No turns in this selection.")
        return
    _days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    _seq = list(reversed(_PE_SEQ)) if _pe_dark() else _PE_SEQ
    # The number sits on the cell colour, which is dark at the top of the scale
    # in light mode and at the bottom in dark mode.
    _hm = hm.assign(light_text=(hm["turns"] > hm["turns"].max() / 2) != _pe_dark())
    _base = alt.Chart(_hm).encode(
        x=alt.X("hour:O", title=f"Hour of day ({tz})", scale=alt.Scale(domain=list(range(24))),
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("day:O", title=None, sort=_days, scale=alt.Scale(domain=_days)))
    _rect = _base.mark_rect(stroke=_pe_surface(), strokeWidth=2).encode(
        color=alt.Color("turns:Q", title="Turns", scale=alt.Scale(range=_seq)),
        tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("hour:O", title="Hour"),
                 alt.Tooltip("turns:Q", title="Turns")])
    _txt = _base.mark_text(fontSize=10).encode(
        text="turns:Q", color=alt.condition("datum.light_text", alt.value("#ffffff"), alt.value("#1f1f1f")))
    st.altair_chart((_rect + _txt).properties(height=height), use_container_width=True)


def _pe_kmap_chart(alt, mp, ranking, top_n, height=300, title=None):
    """Every knowledge of the collections on the Knowledge Utility map, the
    referenced ones coloured and sized by their references."""
    _pal = _PE_SERIES_DARK if _pe_dark() else _PE_SERIES_LIGHT
    _md = mp.merge(ranking[["db_name", "chunk_id", "ref_count", "rank", "top"]], on=["db_name", "chunk_id"], how="left")
    _dom = [f"Top {int(top_n)}", "Referenced", "Not referenced"]
    _md["state"] = np.where(_md["top"].fillna(False).astype(bool), _dom[0],
                            np.where(_md["ref_count"].notna(), _dom[1], _dom[2]))
    _md["ref_count"] = _md["ref_count"].fillna(0)
    _md["title"] = _md["title"].str.slice(0, 60)
    _pts = alt.Chart(_md).mark_circle(stroke=_pe_surface(), strokeWidth=1).encode(
        x=alt.X("x:Q", axis=None), y=alt.Y("y:Q", axis=None),
        color=alt.Color("state:N", title=None, sort=_dom, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=_dom, range=[_pal[0], "#86b6ef", _pe_gray()])),
        size=alt.Size("ref_count:Q", legend=None, scale=alt.Scale(range=[45, 420])),
        order=alt.Order("ref_count:Q"),
        tooltip=[alt.Tooltip("title:N", title="Knowledge"), alt.Tooltip("db_name:N", title="DB"),
                 alt.Tooltip("state:N", title="State"), alt.Tooltip("ref_count:Q", title="References")])
    _lbl = alt.Chart(_md[_md["state"] == _dom[0]]).mark_text(dx=10, dy=-10, fontSize=11).encode(
        x="x:Q", y="y:Q", text="rank:Q")
    _out = (_pts + _lbl).properties(height=height)
    return _out.properties(title=title) if title else _out


def _pe_kmap_category_chart(alt, dmpe, mp, ranking, height=300, title=None):
    """The same map coloured by category group, as the per-turn Knowledge
    Utility category scatter: the category master folds categories into
    groups and gives each group its colour; the rest is Other in gray."""
    _cat, _col = dmpe.category_colors()
    _md = mp.merge(ranking[["db_name", "chunk_id", "ref_count"]], on=["db_name", "chunk_id"], how="left")
    _md["ref_count"] = _md["ref_count"].fillna(0)
    _md["group"] = [(_cat.get(c, "Other") if c else "Other") for c in _md.get("category", pd.Series([""] * len(_md)))]
    _md.loc[~_md["group"].isin(set(_col)), "group"] = "Other"
    _md["title"] = _md["title"].str.slice(0, 60)
    _dom = list(_col) + ["Other"]
    _rng = list(_col.values()) + [_pe_gray()]
    _out = alt.Chart(_md).mark_circle(size=55, opacity=0.75, stroke=_pe_surface(), strokeWidth=0.5).encode(
        x=alt.X("x:Q", axis=None), y=alt.Y("y:Q", axis=None),
        color=alt.Color("group:N", title=None, sort=_dom, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=_dom, range=_rng)),
        tooltip=[alt.Tooltip("title:N", title="Knowledge"), alt.Tooltip("category:N", title="Category"),
                 alt.Tooltip("group:N", title="Group"), alt.Tooltip("db_name:N", title="DB"),
                 alt.Tooltip("ref_count:Q", title="References")]).properties(height=height)
    return _out.properties(title=title) if title else _out


def _pe_graph_svg(dmpe, ranking, max_edges=60):
    import DigiM_GraphUtility as _dgu
    _g = dmpe.graph_from_refs(ranking, max_edges)
    if not _g["edges"]:
        return ""
    _hi = {e["source"] for e in _g["edges"] if e["top"]} | {e["target"] for e in _g["edges"] if e["top"]}
    return _dgu.render_graph_neutral_svg(_g, width=880, height=520, color_by_type=False, label_top_hubs=30,
                                         highlight_node_ids=_hi, show_legend=False, interactive=False)


def _pe_ku_sections(dmpe, sc, akeys, tag, top_n=20, store="_pe_memo"):
    """Knowledge Utility per Knowledge / Book, as Analytics Results - Knowledge
    Utility shows it for one turn: the most referenced knowledge, where it
    sits (graph, map or page tree), and the cumulative Q / A behind its utility."""
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    import altair as alt
    _secs = _pe_memo(("ku", tag, top_n), lambda: dmpe.ku_sections(sc, akeys, top_n), store)
    if not _secs:
        st.caption("No knowledge was referenced in this selection.")
        return
    _pal = _PE_SERIES_DARK if _pe_dark() else _PE_SERIES_LIGHT
    for _x in _secs:
        _rag, _retr = _x["rag_name"], _x["retriever"]
        st.markdown(f"##### {_rag} — {' · '.join(v for v in (_x['origin'], _retr) if v)}")
        st.caption(f"{_x['references']:,} references to {_x['distinct']:,} knowledge. The top {int(top_n)} by references:")
        _top = _x["top"]
        st.dataframe(
            _top[["rank", "title", "db_name", "ref_count", "answers", "q_sum", "a_sum", "utility_sum"]], hide_index=True,
            column_config={
                "rank": st.column_config.NumberColumn("#", width="small"),
                "title": st.column_config.TextColumn("Knowledge", width="large"),
                "db_name": st.column_config.TextColumn("DB"),
                "ref_count": st.column_config.NumberColumn("References"),
                "answers": st.column_config.NumberColumn("Answers"),
                "q_sum": st.column_config.NumberColumn("Σ Q", format="%.3f", help="Sum of the normalised distance to the question. Empty for graph references, which have none."),
                "a_sum": st.column_config.NumberColumn("Σ A", format="%.3f", help="Sum of the normalised distance to the answer."),
                "utility_sum": st.column_config.NumberColumn("Cumulative utility", format="%.3f", help="Σ Q − Σ A. Above 0 the answers moved toward the knowledge."),
            })
        if _retr == "Graph":
            _svg = _pe_memo(("ku_graph", tag, _rag, top_n), lambda: _pe_graph_svg(dmpe, _x["ranking"]), store)
            if _svg:
                st.markdown(_svg, unsafe_allow_html=True)
                st.caption("The most referenced edges (up to 60), labelled with their references. "
                           "Nodes of the top edges are ringed in blue.")
            else:
                st.caption("No edges to draw.")
        elif _retr == "PageIndex":
            _pages = {"PageIndex": {str(c): {"ref_count": int(n)} for c, n in
                                    zip(_x["ranking"]["chunk_id"], _x["ranking"]["ref_count"])}}
            _png = _pe_memo(("ku_pages", tag, _rag),
                            lambda: _render_ape_pageindex_tree(_x["definition"], _rag, _pages, return_png=True, draw=False)
                            if _x.get("definition") else None, store)
            if _png:
                st.image(_png)
            else:
                st.caption("The table of contents of this knowledge base could not be read.")
        else:
            _pm = bool(sc.get("private_mode"))
            _mp = _pe_memo(("ku_map", _rag, _pm), lambda: dmpe.knowledge_map(_x["collections"], private_mode=_pm)
                           if _x["collections"] else None, store)
            if _mp is None:
                st.caption("No map for this knowledge base: its collections are not configured on the agent any more.")
            else:
                # Side by side at one size, as the per-turn Knowledge Utility shows them.
                _mc = st.columns(2)
                _mc[0].altair_chart(_pe_kmap_chart(alt, _mp, _x["ranking"], top_n, height=360, title="Referenced"),
                                    use_container_width=True)
                _mc[1].altair_chart(_pe_kmap_category_chart(alt, dmpe, _mp, _x["ranking"], height=360, title="Category"),
                                    use_container_width=True)
        _bars = pd.concat([_top, _x["extra"]]).dropna(subset=["q_sum", "a_sum"])
        if _bars.empty:
            continue
        _bars = _bars.assign(label=[f"{r}. {str(t)[:26]}" for r, t in zip(_bars["rank"], _bars["title"])])
        _long = pd.concat([
            _bars[["label", "title", "utility_sum"]].assign(measure="Q (question)", value=_bars["q_sum"]),
            _bars[["label", "title", "utility_sum"]].assign(measure="A (answer)", value=_bars["a_sum"])])
        st.markdown("**Knowledge Utility (cumulative)**")
        st.altair_chart(
            alt.Chart(_long).mark_bar(cornerRadiusEnd=3).encode(
                y=alt.Y("label:N", title=None, sort=list(_bars["label"]), axis=alt.Axis(labelLimit=240)),
                yOffset=alt.YOffset("measure:N", sort=["Q (question)", "A (answer)"]),
                x=alt.X("value:Q", title="Cumulative normalised distance"),
                color=alt.Color("measure:N", title=None, sort=["Q (question)", "A (answer)"],
                                scale=alt.Scale(domain=["Q (question)", "A (answer)"], range=_pal[:2]),
                                legend=alt.Legend(orient="top")),
                tooltip=[alt.Tooltip("title:N", title="Knowledge"), alt.Tooltip("measure:N", title="Measure"),
                         alt.Tooltip("value:Q", title="Cumulative", format=".3f"),
                         alt.Tooltip("utility_sum:Q", title="Cumulative utility", format=".3f")],
            ).properties(height=max(160, 30 * len(_bars) + 60)), use_container_width=True)
        _n_extra = len(_x["extra"].dropna(subset=["q_sum"]))
        st.caption(f"In the order of the table, then {_n_extra} knowledge that are in the top {int(top_n)} by cumulative utility "
                   "but not by references, by cumulative utility. Q is the distance to the question and A the distance to the answer, "
                   "each scaled by the answer's largest one (Norm(All)); utility = Q − A." if _n_extra else
                   "In the order of the table. Q is the distance to the question and A the distance to the answer, each scaled by "
                   "the answer's largest one (Norm(All)); utility = Q − A.")


def _pe_example_body(dmpe, sc, ex, tag, note=""):
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    if not ex:
        st.info("No example in this selection.")
        return
    st.markdown(f"**{ex['user_id']}** · {ex['ts']:%Y-%m-%d %H:%M}"
                + (f" · {ex['session_name']}" if ex.get("session_name") else ""))
    if note:
        st.caption(note)
    st.markdown("**User input**")
    # Shown as code so that markup in an input or an answer is not rendered.
    st.code(ex["input"][:4000] + ("…" if len(ex["input"]) > 4000 else ""), language=None, wrap_lines=True)
    for _a in ex["answers"]:
        _txt = _a["text"] or "(no text)"
        st.markdown(f"**Answer** — {_a['agent']} / {_a['model']}")
        st.code(_txt[:8000] + ("…" if len(_txt) > 8000 else ""), language=None, wrap_lines=True)
    st.markdown("#### Knowledge Utility")
    _pe_ku_sections(dmpe, sc, {_a["akey"] for _a in ex["answers"]}, tag)


@st.dialog("Example", width="large")
def _pe_example_dialog(title, note, example, tag):
    import DigiM_PerformanceExplorer as dmpe
    st.markdown(f"### {title}")
    _pe_example_body(dmpe, st.session_state.get("_pe_scope"), example, tag, note)


@st.dialog("Knowledge Reference", width="large")
def _pe_knowledge_dialog(title, akeys, tag):
    import DigiM_PerformanceExplorer as dmpe
    st.markdown(f"### {title}")
    st.caption(f"Over the {len(akeys):,} answers to these inputs.")
    _pe_ku_sections(dmpe, st.session_state.get("_pe_scope"), akeys, tag)


def _pe_busy_slot():
    """A fixed place for spinners and progress bars.

    They exist only on the run that follows a click. Left loose, they shift
    every element after them by a few places for that one run, and the browser
    rebuilds anything whose place changed: a tab strip goes back to its first
    tab, an expander closes. Inside a container the places below never move.
    """
    return st.container()


def _pe_archive_notice(dmpe, kp):
    """Say when the archive is behind the mirror, and offer to copy it now.

    Rows a backup has not copied yet are simply absent from every figure,
    which looks like missing data rather than a pending copy.
    """
    _slot = st.container()
    if "_pe_lag" not in st.session_state:
        st.session_state._pe_lag = dmpe.archive_lag()
    _lag = st.session_state._pe_lag
    if not _lag:
        return
    _parts = []
    for _k, _txt in (("answers", "{:,} answers"), ("steps", "{:,} support-agent and skill records"),
                     ("vectors", "the vectors of {:,} answers"), ("changed", "corrected inputs of {:,} answers")):
        if _lag.get(_k):
            _parts.append(_txt.format(_lag[_k]))
    with _slot:
        _c1, _c2 = st.columns([4, 1])
        _c1.warning("The analytics archive is behind: " + ", ".join(_parts) + " are not copied yet, so they are missing below.")
        if _c2.button("Copy to the archive now", key=f"{kp}_archive",
                      help="Copies the analytics tables to their archive, as History Retention > Backup Now does. Nothing is deleted."):
            with st.spinner("Copying to the archive..."):
                try:
                    _msg = dmpe.refresh_archive()
                    st.success(f"Archive updated: {_msg}. Press \"Run analysis\" again.")
                    for _k in ("_pe_lag", "_pe_options", "_pe_ready"):
                        st.session_state.pop(_k, None)
                except Exception as e:
                    st.error(f"Archive copy error: {e}")


_PE_SAVE_BASE = "user/common/analytics/performance_explorer/"
# What a saved analysis restores for each view: the conditions on the screen
# and the results the view keeps in session_state.
_PE_SAVE_WIDGETS = {
    "User": ("pe_from_d", "pe_from_t", "pe_to_d", "pe_to_t", "pe_axis", "pe_groups", "pe_users", "pe_agents",
             "pe_top_n", "pe_stop", "pe_kw_n", "pe_k", "pe_unit", "pe_max_units", "pe_private"),
    "Summary": ("pea_from_d", "pea_from_t", "pea_to_d", "pea_to_t", "pea_agents", "pea_top_n", "pea_stop",
                "pea_private"),
    "Knowledge map": ("ape_agent", "ape_from", "ape_to", "ape_private"),
}
_PE_SAVE_STATE = {
    "User": ("_pe_scope", "_pe_memo", "_pe_cluster", "_pe_scores", "_pe_cluster_names", "_pe_theme_now",
             "_pe_topic_expl_history", "_pe_topic_expl_sel", "_pe_div_expl_history", "_pe_div_expl_sel", "_pe_opened"),
    "Summary": ("_pea_scope", "_pea_memo", "_pea_reask"),
    "Knowledge map": (),
}


def _pe_wkey(key):
    # Streamlit warns when a widget that has a default also gets its value
    # through session_state. A loaded analysis therefore draws every widget it
    # restores as a new one (new key), with the saved value as its default.
    _g = st.session_state.get("_pe_gen", 0)
    return f"{key}~{_g}" if _g else key


def _pe_wval(key, default):
    return (st.session_state.get("_pe_restored") or {}).get(key, default)


def _pe_widx(key, options):
    _v = _pe_wval(key, None)
    return options.index(_v) if _v in options else 0


def _pe_wsel(key, options):
    return [v for v in (_pe_wval(key, None) or []) if v in options]


def _pe_private_note(sc):
    """What Private Mode left out of a loaded scope, for the results header."""
    if sc.get("private_mode") is None:
        # Saved before the setting existed: its references were never filtered.
        return " Private chunks are included (saved before the Private Mode setting)."
    if not sc["private_mode"]:
        return " Private Mode is off: private chunks are included."
    _x = sc.get("private_excluded") or {}
    _n = (f" Private Mode left out {_x.get('refs', 0):,} references to {_x.get('chunks', 0):,} private chunks."
          if _x.get("refs") else " Private Mode is on (no private chunk was referenced).")
    if _x.get("unknown_collections"):
        _n += (" Could not check (collection no longer there): "
               + ", ".join(_x["unknown_collections"][:5]) + ("…" if len(_x["unknown_collections"]) > 5 else "") + ".")
    return _n


def _pe_km_cache_key():
    return (f"_ape_cache_{st.session_state.get(_pe_wkey('ape_agent'))}_"
            f"{st.session_state.get(_pe_wkey('ape_from'))}_{st.session_state.get(_pe_wkey('ape_to'))}")


def _pe_save_label(view):
    if view == "Knowledge map":
        return (f"{st.session_state.get(_pe_wkey('ape_agent'), '')} "
                f"{st.session_state.get(_pe_wkey('ape_from'), '')}-{st.session_state.get(_pe_wkey('ape_to'), '')}")
    _sc = st.session_state.get("_pe_scope" if view == "User" else "_pea_scope") or {}
    if not _sc.get("period"):
        return view
    _pf, _pt = _sc["period"]
    return f"{view} {_pf:%Y-%m-%d}-{(_pt - timedelta(minutes=1)):%Y-%m-%d}"


def _pe_save_analysis(view, html):
    """Save one view as an analysis session, as Knowledge Explorer and the
    User Memory Explorer do: meta.json, state.pkl and the HTML report."""
    import pickle
    _ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    _folder = os.path.join(_PE_SAVE_BASE, f"analytics{_ts}")
    os.makedirs(_folder, exist_ok=True)
    _state = {}
    for _k in _PE_SAVE_STATE[view]:
        if _k in st.session_state:
            _v = st.session_state[_k]
            if isinstance(_v, dict) and "_answer_terms_by_stop" in _v:
                # A per-run cache of the answer terms; rebuilt on demand.
                _v = {k: v for k, v in _v.items() if k != "_answer_terms_by_stop"}
            _state[_k] = _v
    if view == "Knowledge map":
        _ck = _pe_km_cache_key()
        _state["_ape_cache"] = (_ck, st.session_state.get(_ck))
    _widgets = {k: st.session_state[_pe_wkey(k)] for k in _PE_SAVE_WIDGETS[view] if _pe_wkey(k) in st.session_state}
    _payload = {"view": view, "state": _state, "widgets": _widgets}
    try:
        _blob = pickle.dumps(_payload)
    except Exception:
        # Keep what can be kept rather than losing the whole analysis.
        _ok = {}
        for _k, _v in _state.items():
            try:
                pickle.dumps(_v)
                _ok[_k] = _v
            except Exception:
                pass
        _blob = pickle.dumps({**_payload, "state": _ok})
    with open(os.path.join(_folder, "state.pkl"), "wb") as f:
        f.write(_blob)
    with open(os.path.join(_folder, "report.html"), "wb") as f:
        f.write(html)
    dmu.save_json_file({"view": view, "label": _pe_save_label(view), "timestamp": _ts,
                        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                       os.path.join(_folder, "meta.json"))
    return _folder


def _pe_load_analysis(folder):
    import pickle
    _meta_p = os.path.join(folder, "meta.json")
    if not os.path.exists(_meta_p):
        return None
    _meta = dmu.read_json_file(_meta_p)
    with open(os.path.join(folder, "state.pkl"), "rb") as f:
        _payload = pickle.load(f)
    _view = _payload.get("view") or _meta.get("view", "User")
    for _k in _PE_SAVE_STATE.get(_view, ()) + (("_pe_dialog", "_pe_theme_seed") if _view == "User" else ()):
        st.session_state.pop(_k, None)
    for _k, _v in (_payload.get("state") or {}).items():
        if _k == "_ape_cache":
            _ck, _turns = _v
            st.session_state[_ck] = _turns
        else:
            st.session_state[_k] = _v
    if "_pe_theme_now" in (_payload.get("state") or {}):
        st.session_state._pe_theme_seed = _payload["state"]["_pe_theme_now"]
        st.session_state._pe_theme_seed_src = "loaded"
    _w = dict(_payload.get("widgets") or {})
    _w["pe_section"] = "User" if _view == "User" else "Agent"
    if _view != "User":
        _w["pe_agent_view"] = _view
    st.session_state._pe_restored = _w
    st.session_state._pe_gen = st.session_state.get("_pe_gen", 0) + 1
    _html_p = os.path.join(folder, "report.html")
    st.session_state._pe_html = ({"view": _view, "data": open(_html_p, "rb").read(), "name": dmper.file_name(_view),
                                  "at": _meta.get("created_at", "")} if os.path.exists(_html_p) else None)
    return _meta


def _pe_html_request(view):
    st.session_state._pe_html_req = view


def _performance_explorer():
    st.subheader("Performance Explorer")
    # A load asked for from the sidebar, applied before any widget is drawn.
    _loaded = None
    _lp = st.session_state.pop("_pe_load_folder", None)
    if _lp:
        try:
            _loaded = _pe_load_analysis(_lp)
        except Exception as e:
            st.session_state.sidebar_message = f"Could not load the saved analytics: {e}"
    _sec = st.radio("Section:", ["User", "Agent"], index=_pe_widx("pe_section", ["User", "Agent"]), horizontal=True,
                    key=_pe_wkey("pe_section"), label_visibility="collapsed")
    _view = "User" if _sec == "User" else st.radio(
        "Agent view:", ["Summary", "Knowledge map"], index=_pe_widx("pe_agent_view", ["Summary", "Knowledge map"]),
        horizontal=True, key=_pe_wkey("pe_agent_view"), label_visibility="collapsed")
    # Filled after the view has drawn: the export is made from this very run.
    # A fixed container, so the buttons never shift the tabs below them.
    _dl = st.container()
    # Recording runs only on the rerun the button asked for; every other
    # rerun draws through streamlit directly.
    _rec = dmper.start() if st.session_state.pop("_pe_html_req", None) == _view else None
    try:
        if _view == "User":
            _pe_user_section()
        elif _view == "Summary":
            _pe_agent_section()
        else:
            _agent_performance_explorer()
    finally:
        dmper.stop()
    _saved = None
    if _rec is not None:
        if _rec.armed:
            _html = dmper.render_html(_rec, f"Performance Explorer — {_view}")
            st.session_state._pe_html = {
                "view": _view, "data": _html, "name": dmper.file_name(_view), "at": datetime.now().strftime("%H:%M:%S")}
            try:
                _saved = _pe_save_analysis(_view, _html)
            except Exception as e:
                st.session_state.sidebar_message = f"Could not save the analytics: {e}"
            if _saved:
                # The sidebar was drawn before the save; draw again so the
                # new analysis is listed there right away.
                st.session_state._pe_saved_msg = (f"Saved to {_saved} ({len(_html) / 1e6:.1f} MB). "
                                                  "Save again after changing the view.")
                st.rerun()
        else:
            st.session_state._pe_html = None
            st.session_state.sidebar_message = "Nothing to save yet: run the analysis first."
    _h = st.session_state.get("_pe_html")
    _h = _h if _h and _h["view"] == _view else None
    with _dl:
        _c = st.columns([1, 1, 4])
        _c[0].button("Save Analytics", key="pe_html_build", on_click=_pe_html_request, args=(_view,),
                     help="Saves this view, its results and conditions, as an analysis session listed in the sidebar, "
                          "and prepares everything it shows, every tab included, as one HTML file for Download HTML.")
        _c[1].download_button("Download HTML", data=_h["data"] if _h else b"", file_name=_h["name"] if _h else "report.html",
                              mime="text/html", key="pe_html_dl", disabled=_h is None, on_click="ignore")
        _msg = st.session_state.pop("_pe_saved_msg", None)
        if _loaded:
            _c[2].caption(f"Loaded the analytics saved at {_loaded.get('created_at', '')}: {_loaded.get('label', '')}.")
        elif _msg:
            _c[2].caption(_msg)
        elif _h:
            _c[2].caption(f"Saved at {_h['at']} ({len(_h['data']) / 1e6:.1f} MB). Save again after changing the view.")


def _pe_user_section():
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    import altair as alt
    import DigiM_PerformanceExplorer as dmpe
    alt.data_transformers.disable_max_rows()

    if "_pe_ready" not in st.session_state:
        st.session_state._pe_ready = dmpe.available()
    _ok, _why = st.session_state._pe_ready
    if not _ok:
        st.info(f"{_why} The User section reads the PostgreSQL analytics archive (digim_*_archive) only.")
        if st.button("Retry", key="pe_retry"):
            del st.session_state["_pe_ready"]
            st.rerun()
        return
    _pe_archive_notice(dmpe, "pe")
    if "_pe_options" not in st.session_state:
        st.session_state._pe_options = dmpe.filter_options()
    _opt = st.session_state._pe_options
    _tz = str(dmpe.display_tz())

    # --- Conditions ------------------------------------------------------
    _last = _opt["last"] or datetime.now()
    _c = st.columns(4)
    _d_from = _c[0].date_input("From:", value=_pe_wval("pe_from_d", (_last - timedelta(days=30)).date()), key=_pe_wkey("pe_from_d"))
    _t_from = _c[1].time_input("From (time):", value=_pe_wval("pe_from_t", dt_time(0, 0)), step=60, key=_pe_wkey("pe_from_t"))
    _d_to = _c[2].date_input("To:", value=_pe_wval("pe_to_d", _last.date()), key=_pe_wkey("pe_to_d"))
    _t_to = _c[3].time_input("To (time):", value=_pe_wval("pe_to_t", dt_time(23, 59)), step=60, key=_pe_wkey("pe_to_t"))
    _a = st.columns([1, 2, 2, 2])
    _axis = _a[0].radio("Analyze by:", ["Group", "User"], index=_pe_widx("pe_axis", ["Group", "User"]), horizontal=True, key=_pe_wkey("pe_axis"))
    _groups = _a[1].multiselect("Groups:", _opt["groups"], default=_pe_wsel("pe_groups", _opt["groups"]), key=_pe_wkey("pe_groups"), placeholder="All groups")
    _users = _a[2].multiselect("Users:", _opt["users"], default=_pe_wsel("pe_users", _opt["users"]), key=_pe_wkey("pe_users"), placeholder="All users")
    _agents = _a[3].multiselect("Agents:", _opt["agents"], default=_pe_wsel("pe_agents", _opt["agents"]), key=_pe_wkey("pe_agents"), placeholder="All agents")
    _span = (f" Backed-up history covers {_opt['first']:%Y-%m-%d %H:%M} – {_opt['last']:%Y-%m-%d %H:%M}."
             if _opt["first"] and _opt["last"] else "")
    st.caption(f"Times are in {_tz}.{_span} A user who belongs to several groups counts in each of them.")
    _private = st.checkbox("Private Mode", value=_pe_wval("pe_private", True), key=_pe_wkey("pe_private"),
                           help="Same as the chat's Private Mode: leave out the knowledge chunks flagged private (vector Knowledge / Book). Graph and PageIndex have no private flag and stay.")

    _clicked = st.button("Run analysis", key="pe_run", type="primary")
    _busy = _pe_busy_slot()
    if _clicked:
        _p_from = datetime.combine(_d_from, _t_from)
        _p_to = datetime.combine(_d_to, _t_to) + timedelta(minutes=1)
        if _p_to <= _p_from:
            _busy.warning("\"To\" must be later than \"From\".")
        else:
            with _busy:
                with st.spinner("Loading turns..."):
                    _new = dmpe.load_scope(_p_from, _p_to, _axis, _users, _groups, _agents)
                if len(_new["turns"]):
                    _bar = st.progress(0.0, text="Extracting keywords...")
                    dmpe.tokenize_scope(_new, on_progress=lambda i, n: _bar.progress(
                        min(i / max(n, 1), 1.0), text=f"Extracting keywords... {i}/{n}"))
                    _bar.empty()
                    with st.spinner("Loading references..."):
                        dmpe.load_refs(_new, private_mode=_private)
            st.session_state._pe_scope = _new
            for _k in _PE_STATE_KEYS:
                st.session_state.pop(_k, None)

    _sc = st.session_state.get("_pe_scope")
    if _sc is None:
        st.caption("Set the period and filters, then press \"Run analysis\".")
        return
    if not len(_sc["turns"]):
        st.info("No turns match these conditions.")
        return

    _pf, _pt = _sc["period"]
    _flt = _sc["filters"]
    _axis_name = _sc["axis"]
    _desc = [f"{_pf:%Y-%m-%d %H:%M} – {(_pt - timedelta(minutes=1)):%Y-%m-%d %H:%M}", f"by {_axis_name.lower()}"]
    for _lbl, _vals in (("groups", _flt["groups"]), ("users", _flt["users"]), ("agents", _flt["agents"])):
        if _vals:
            _desc.append(f"{_lbl}: {', '.join(_vals)}")
    _lo = _sc.get("left_out") or {}
    _left = []
    if _lo.get("job_turns"):
        _left.append(f"{_lo['job_turns']:,} turns started by scheduled jobs")
    if _lo.get("system_turns"):
        _left.append(f"{_lo['system_turns']:,} turns of system services")
    _note = f" Left out as not typed by a user: {' and '.join(_left)}." if _left else ""
    if _lo.get("skill_blocks"):
        _note += f" Text a skill injected (web search results) was removed from {_lo['skill_blocks']:,} inputs."
    _note += _pe_private_note(_sc)
    dmper.arm("Performance Explorer — User", f"Times are in {_tz}.")
    st.caption("Showing: " + " / ".join(_desc) + "." + _note)

    _sm = _pe_memo(("summary",), lambda: dmpe.usage_summary(_sc))
    _kc = st.columns(5)
    _kc[0].metric("Turns", f"{_sm['turns']:,}")
    _kc[1].metric("Sessions", f"{_sm['sessions']:,}")
    _kc[2].metric("Users", f"{_sm['users']:,}")
    _kc[3].metric("Answers", f"{_sm['answers']:,}")
    _kc[4].metric("References", f"{_sm['references']:,}")

    _s = st.columns([1, 3])
    _top_n = int(_s[0].number_input("Top N (keywords):", min_value=3, max_value=50, value=_pe_wval("pe_top_n", 10), key=_pe_wkey("pe_top_n"),
                                    help="How many input and answer keywords each table lists. Knowledge is always shown as the top 20."))
    _stop = dmpe.parse_stop_words(_s[1].text_input(
        "Exclude words (comma separated):", value=_pe_wval("pe_stop", ""), key=_pe_wkey("pe_stop"),
        help="Words to leave out of every keyword ranking and word cloud, on top of the built-in list of filler words."))

    _keep = _pe_memo(("axis_values",), lambda: dmpe.axis_values(_sc))

    _tab_use, _tab_topic, _tab_div, _tab_ach = st.tabs(
        ["1. Usage", "2. Interests / Topics", "3. Diversity / Homogeneity", "4. Achievement"])
    # Everything per group (or user) is drawn for the overall scope first, then
    # for each of the busiest axis values.
    _subsets = [("All", None)] + [(_v, _pe_memo(("axis_turns", _v), lambda _v=_v: dmpe.axis_turns(_sc, _v)))
                                  for _v in _keep]
    _n_axis = _pe_memo(("axis_n",), lambda: int(dmpe.axis_frame(_sc)["axis_value"].nunique()))
    _more = (f"The {len(_keep)} busiest of {_n_axis} {_axis_name.lower()}s are shown one by one."
             if _n_axis > len(_keep) else "")

    # =================================================================
    # 1. Usage
    # =================================================================
    with _tab_use:
        st.markdown("#### When people use it")
        for _lbl, _tt in _subsets:
            st.markdown(f"**{_lbl}**")
            _pe_heatmap(alt, _pe_memo(("heatmap", _lbl), lambda _tt=_tt: dmpe.usage_heatmap(_sc, _tt)), _tz,
                        250 if _tt is None else 220)
        if _more:
            st.caption(_more)

        st.markdown(f"#### Turns per {_sc['bucket']}")
        _tl, _tl_labels = _pe_memo(("stack",), lambda: dmpe.usage_stack(_sc, _keep))
        _series = [v for v in list(_keep) + [dmpe.OTHER] if v in set(_tl["series"])]
        _shown = st.multiselect(f"{_axis_name}s shown:", _series, default=_series, key="pe_tl_sel")
        _tlf = _tl[_tl["series"].isin(_shown)]
        st.altair_chart(
            alt.Chart(_tlf).mark_bar().encode(
                x=alt.X("label:O", title=None, sort=_tl_labels, scale=alt.Scale(domain=_tl_labels),
                        axis=alt.Axis(labelAngle=-45 if len(_tl_labels) > 12 else 0)),
                y=alt.Y("sum(turns):Q", title="Turns", stack="zero"),
                color=_pe_series_color(dmpe, _keep, set(_tl["series"]), _axis_name),
                order=alt.Order("series:N"),
                tooltip=[alt.Tooltip("series:N", title=_axis_name), alt.Tooltip("label:N", title="Period"),
                         alt.Tooltip("sum(turns):Q", title="Turns")],
            ).properties(height=300), use_container_width=True)
        if _axis_name == "Group":
            st.caption("A user in several groups counts in each of them, so a bar can be taller than the turns of its period.")

        st.markdown(f"#### By {_axis_name.lower()}")
        st.dataframe(
            _pe_memo(("by_axis",), lambda: dmpe.usage_by_axis(_sc)), hide_index=True,
            column_config={
                "axis_value": st.column_config.TextColumn(_axis_name),
                "turns": st.column_config.NumberColumn("Turns"),
                "sessions": st.column_config.NumberColumn("Sessions"),
                "users": st.column_config.NumberColumn("Users"),
                "active_days": st.column_config.NumberColumn("Active days"),
                "avg_input_chars": st.column_config.NumberColumn("Avg input chars", format="%d"),
                "answers": st.column_config.NumberColumn("Answers", format="%d"),
                "avg_answer_chars": st.column_config.NumberColumn("Avg answer chars", format="%d"),
                "avg_answer_sec": st.column_config.NumberColumn("Avg sec to answer", format="%.1f", help="From the input being sent to the answer being finished, retrieval included."),
                "response_tokens": st.column_config.NumberColumn("Response tokens", format="%d"),
                "references": st.column_config.NumberColumn("References", format="%d",
                                                            help="As counted when the turn ran."),
            })
        if _axis_name == "Group":
            st.caption("The Total row counts every turn once; the rows above it add up to more when a user belongs to several groups.")

    # =================================================================
    # 2. Interests / Topics
    # =================================================================
    with _tab_topic:
        _n_kw = int(st.number_input("Keywords shown:", min_value=5, max_value=200, value=_pe_wval("pe_kw_n", 30), key=_pe_wkey("pe_kw_n")))
        _tp_busy = _pe_busy_slot()

        def _topic_table(_tt):
            _r = dmpe.keyword_ranking(_sc, _n_kw, _stop, _tt)
            if _r.empty:
                return _r
            _r = _r.copy()
            _r["answer_keywords"] = [dmpe.answer_keyword_cell(_sc, dmpe.turns_with_keyword(_sc, _k, _tt), _stop, _top_n)
                                     for _k in _r["keyword"]]
            return _r
        _tkey = lambda _lbl: ("topic", _lbl, _n_kw, _stop, _top_n)
        _todo = [(_lbl, _tt) for _lbl, _tt in _subsets if _tkey(_lbl) not in st.session_state.get("_pe_memo", {})]
        if _todo:
            with _tp_busy, st.spinner("Ranking keywords and the answers they got..."):
                for _lbl, _tt in _todo:
                    _pe_memo(_tkey(_lbl), lambda _tt=_tt: _topic_table(_tt))
        _rk = _pe_memo(_tkey("All"), lambda: _topic_table(None))
        if _rk.empty:
            st.info("No keywords were found in the user inputs.")
        else:
            st.markdown("#### What users ask about")
            for _i, (_lbl, _tt) in enumerate(_subsets):
                _t = _pe_memo(_tkey(_lbl), lambda _tt=_tt: _topic_table(_tt))
                st.markdown(f"##### {_lbl}")
                if _t.empty:
                    st.caption("No keywords in this selection.")
                    continue
                _ev = st.dataframe(
                    _t, hide_index=True, on_select="rerun", selection_mode="single-row", key=f"pe_tp_tbl_{_i}",
                    column_config={
                        "rank": st.column_config.NumberColumn("#", width="small"),
                        "keyword": st.column_config.TextColumn("Keyword"),
                        "turns": st.column_config.NumberColumn("Turns", help="User inputs that contain the keyword."),
                        "share": st.column_config.NumberColumn("Share %", help="Share of the turns of this selection."),
                        "users": st.column_config.NumberColumn("Users"),
                        "peak": st.column_config.TextColumn(f"Peak {_sc['bucket']}", help="The period with the most turns, and how many."),
                        "first": st.column_config.TextColumn("First"),
                        "last": st.column_config.TextColumn("Last"),
                        "trend": st.column_config.BarChartColumn(f"Turns per {_sc['bucket']}", y_min=0),
                        "answer_keywords": st.column_config.TextColumn(
                            f"Agent answer keywords (top {_top_n})", width="large",
                            help="Keywords of the answers to the inputs with this keyword: answers that contain it and their share. "
                                 "Ranked by how characteristic they are of these answers, so words every answer uses do not crowd the top."),
                    })
                _row = _pe_selected_row(_ev)
                _bc = st.columns([1, 5])
                if _bc[0].button("Example", key=f"pe_tp_ex_{_i}", disabled=_row is None):
                    _kw = _t.iloc[_row]["keyword"]
                    _ex = _pe_memo(("kw_example", _lbl, _kw, _stop, _top_n),
                                   lambda: dmpe.keyword_example(_sc, _kw, _tt, _stop, _top_n))
                    st.session_state._pe_dialog = {
                        "kind": "example", "title": f"{_lbl} · {_kw}", "example": _ex, "tag": f"kwx:{_lbl}:{_kw}",
                        "note": (f"From the peak {_sc['bucket']} ({_ex['peak']}): the input whose answers carry the most of the keyword's "
                                 f"top answer keywords ({', '.join(_ex['matched']) or 'none'}).") if _ex else ""}
                _bc[1].caption("Select a row, then press Example for one input from its peak period and the answers it got."
                               if _row is None else f"Selected: {_t.iloc[_row]['keyword']}")
                _wc = _pe_memo(("in_wc", _lbl, _stop), lambda _tt=_tt: dmpe.wordcloud_png(dmpe.input_term_freq(_sc, _tt, _stop)))
                if _wc is not None:
                    st.image(_wc, caption=f"User input keywords — {_lbl}", width=600)
            if _more:
                st.caption(_more)
            st.markdown("---")
            _explanation_block("_pe_topic_expl", "Topic Analyst PE", "agent_23DataAnalyst.json",
                               lambda: dmpe.topic_context(_sc, _rk, _stop, 10, _top_n), "Topics", "pe_tp")

    # =================================================================
    # 3. Diversity / Homogeneity
    # =================================================================
    with _tab_div:
        st.caption("The clusters are made from the user inputs: the vector each turn kept of what the user typed. "
                   "The answers are not clustered; the tables show what the answers to each cluster of inputs were about.")
        _miss = _pe_memo(("missing_vectors",), lambda: dmpe.missing_vectors(_sc))
        _no_in = _pe_memo(("missing_inputs",), lambda: int((~_sc["turns"]["has_qvec"]).sum()))
        _dc = st.columns([1, 1, 3])
        _k = int(_dc[0].number_input("Clusters:", min_value=2, max_value=dmpe.MAX_CLUSTERS, value=_pe_wval("pe_k", 6), key=_pe_wkey("pe_k")))
        _dc[1].markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
        _cl_clicked = _dc[1].button("Run clustering", key="pe_cl_run")
        _div_busy = _pe_busy_slot()
        if _cl_clicked:
            with _div_busy, st.spinner("Clustering user inputs..."):
                if "qvec" not in _sc:
                    dmpe.load_vectors(_sc)
                _cl = dmpe.cluster_inputs(_sc, _k)
                if _cl is None:
                    st.session_state._pe_cluster = None
                else:
                    _smry = dmpe.cluster_summary(_sc, _cl, _stop)
                    st.session_state._pe_cluster = {
                        "cl": _cl, "summary": _smry, "diversity": dmpe.diversity_by_axis(_sc, _cl),
                        "matrix": dmpe.cluster_axis_matrix(_sc, _cl), "run": datetime.now().strftime("%H%M%S")}
                for _sk in ("_pe_div_expl_history", "_pe_div_expl_sel", "_pe_cluster_names"):
                    st.session_state.pop(_sk, None)
        # A turn keeps the vectors it computed while it ran, and the backup
        # carries them here. What is still missing was never embedded: turns
        # from before those vectors were kept.
        if _no_in:
            _dc[2].caption(f"{_no_in:,} of {len(_sc['turns']):,} inputs were never embedded (they ran before the turn kept its "
                           "vectors), so they are left out of the clustering.")
        elif len(_miss):
            _dc[2].caption(f"All inputs have vectors. {len(_miss):,} answers were never embedded.")
        if len(_miss):
            if _dc[2].button(f"Embed these {len(_miss):,} rows once (embedding API)", key="pe_vec_run",
                             help="Embeds the inputs and answers that have no vector and stores them in digim_dialogs_archive. Needed once for old turns only: new turns bring their vectors with them."):
                with _div_busy:
                    _vbar = st.progress(0.0, text="Embedding...")
                    try:
                        _vr = dmpe.vectorize_missing(
                            list(_miss.itertuples(index=False, name=None)),
                            on_progress=lambda i, n: _vbar.progress(min(i / max(n, 1), 1.0), text=f"Embedding... {i}/{n}"))
                        _vbar.empty()
                        st.success(f"Embedded {_vr['done']:,} rows ({_vr['failed']:,} failed). Press \"Run analysis\" to pick them up.")
                    except Exception as e:
                        _vbar.empty()
                        st.error(f"Embedding error: {e}")

        _cs = st.session_state.get("_pe_cluster")
        if "_pe_cluster" not in st.session_state:
            st.caption("Choose the number of clusters and press \"Run clustering\".")
        elif _cs is None:
            st.info("Not enough vectorized inputs to cluster.")
        else:
            _cl, _smry, _run = _cs["cl"], _cs["summary"], _cs["run"]
            _cnames = st.session_state.get("_pe_cluster_names") or {}
            _codes = [f"C{i}" for i in range(1, _cl["k"] + 1)]
            _clabels = [_pe_named(_cnames, c) for c in _codes]
            _cpal = (_PE_CLUSTER_DARK if _pe_dark() else _PE_CLUSTER_LIGHT)[:len(_codes)]

            def _scatter_data():
                _x = _sc["turns"].merge(_cl["frame"], on="turn")
                _x["code"] = "C" + _x["cluster"].astype(str)
                _x["when"] = _x["ts"].dt.strftime("%Y-%m-%d %H:%M")
                _x["input"] = _x["user_input"].str.replace(r"\s+", " ", regex=True).str.slice(0, 140)
                return _x[["turn", "x", "y", "code", "user_id", "when", "input"]]
            _sd = _pe_memo(("scatter", _run), _scatter_data)
            _sd = _sd.assign(cname=_sd["code"].map(dict(zip(_codes, _clabels))))
            # One frame for every chart, so a group's inputs sit where they sit overall.
            _xd = [float(_sd["x"].min()), float(_sd["x"].max())]
            _yd = [float(_sd["y"].min()), float(_sd["y"].max())]
            for _i, (_lbl, _tt) in enumerate(_subsets):
                _d = _sd if _tt is None else _sd[_sd["turn"].isin(_tt)]
                st.markdown(f"#### {_lbl}: user inputs by cluster")
                if _d.empty:
                    st.caption("No vectorized inputs in this selection.")
                    continue
                _pick = alt.selection_point(fields=["cname"], bind="legend")
                st.altair_chart(
                    alt.Chart(_d).mark_circle(size=60, stroke=_pe_surface(), strokeWidth=0.5).encode(
                        x=alt.X("x:Q", axis=None, scale=alt.Scale(domain=_xd)),
                        y=alt.Y("y:Q", axis=None, scale=alt.Scale(domain=_yd)),
                        color=alt.Color("cname:N", title="Cluster", scale=alt.Scale(domain=_clabels, range=_cpal)),
                        opacity=alt.condition(_pick, alt.value(0.8), alt.value(0.08)),
                        tooltip=[alt.Tooltip("cname:N", title="Cluster"), alt.Tooltip("user_id:N", title="User"),
                                 alt.Tooltip("when:N", title="When"), alt.Tooltip("input:N", title="Input")],
                    ).add_params(_pick).properties(height=420 if _tt is None else 340).interactive(),
                    use_container_width=True)
                _tb = _pe_memo(("cl_table", _run, _lbl, _stop, _top_n), lambda _tt=_tt: dmpe.cluster_table(_sc, _cl, _tt, _stop, _top_n))
                _ev = st.dataframe(
                    _tb.assign(cluster=_tb["cluster"].map(lambda c: _pe_named(_cnames, c))).drop(columns=["name"]),
                    hide_index=True, on_select="rerun", selection_mode="single-row", key=f"pe_cl_tbl_{_i}",
                    column_config={
                        "cluster": st.column_config.TextColumn("Cluster"),
                        "silhouette": st.column_config.NumberColumn("Separation", format="%.3f", help="Mean silhouette coefficient of its inputs. Near 1 = well apart from the other clusters, near 0 or below = on the border with another."),
                        "inputs": st.column_config.NumberColumn("Inputs"),
                        "share": st.column_config.NumberColumn("Share %"),
                        "radius": st.column_config.NumberColumn("Size (max radius)", format="%.3f", help="Distance from the centre of the cluster to its farthest input."),
                        "wcss": st.column_config.NumberColumn("Density (WCSS)", format="%.3f", help="Within-cluster sum of squares: the squared distances of its inputs to the centre, added up. Smaller for the same number of inputs = tighter."),
                        "input_keywords": st.column_config.TextColumn(f"Input keywords (top {_top_n})", width="large", help="Inputs that contain the keyword and their share. Ranked by how characteristic they are of the cluster."),
                        "answer_keywords": st.column_config.TextColumn(f"Agent answer keywords (top {_top_n})", width="large", help="Answers to those inputs that contain the keyword and their share."),
                    })
                _row = _pe_selected_row(_ev)
                _code = _tb.iloc[_row]["cluster"] if _row is not None else None
                _bc = st.columns([1, 1, 4])
                if _bc[0].button("Knowledge Reference", key=f"pe_cl_kr_{_i}", disabled=_code is None):
                    _cno = int(_code[1:])
                    _ct = set(_cl["frame"].loc[_cl["frame"]["cluster"] == _cno, "turn"])
                    if _tt is not None:
                        _ct &= set(_tt)
                    st.session_state._pe_dialog = {
                        "kind": "knowledge", "title": f"{_lbl} · {_pe_named(_cnames, _code)}",
                        "akeys": dmpe.turn_akeys(_sc, _ct), "tag": f"clk:{_run}:{_lbl}:{_cno}"}
                if _bc[1].button("Example", key=f"pe_cl_ex_{_i}", disabled=_code is None):
                    _cno = int(_code[1:])
                    _reps = dmpe.representative_inputs(_sc, _cl, _cno, None if _tt is None else _lbl, 1)
                    st.session_state._pe_dialog = {
                        "kind": "example", "title": f"{_lbl} · {_pe_named(_cnames, _code)}",
                        "example": _reps[0] if _reps else None, "tag": f"clx:{_run}:{_lbl}:{_cno}",
                        "note": "The input closest to the centre of the cluster, and the answers it got."}
                _bc[2].caption("Select a row, then press Knowledge Reference or Example." if _code is None
                               else f"Selected: {_pe_named(_cnames, _code)}")
            if _more:
                st.caption(_more)
            st.caption("Separation, size and density are measured in the space the clustering worked in; for a group, "
                       "over that group's inputs against the overall clusters. Click a cluster in a legend to isolate it; scroll to zoom.")

            with st.expander(f"Diversity by {_axis_name.lower()}"):
                st.dataframe(
                    _cs["diversity"], hide_index=True,
                    column_config={
                        "axis_value": st.column_config.TextColumn(_axis_name),
                        "turns": st.column_config.NumberColumn("Turns"),
                        "clusters_used": st.column_config.NumberColumn("Clusters used"),
                        "evenness": st.column_config.NumberColumn("Evenness", format="%.3f", help="How evenly the inputs spread over the clusters. 1 = evenly over all clusters (diverse), 0 = all in one cluster (homogeneous)."),
                        "top_cluster": st.column_config.TextColumn("Largest cluster"),
                        "spread": st.column_config.NumberColumn("Input spread", format="%.3f", help="Mean cosine distance between the inputs. Larger = more varied inputs."),
                        "distance_from_all": st.column_config.NumberColumn("Distance from all", format="%.3f", help="How far the cluster mix is from the overall mix (Jensen-Shannon divergence, 0 to 1)."),
                    })
                st.caption("A small number of turns makes a group look more homogeneous than it is; read evenness and spread together with Turns.")
                _mx = _cs["matrix"].copy()
                _mx["share"] = (100.0 * _mx["turns"] / _mx.groupby("axis_value")["turns"].transform("sum")).round(1)
                _mx["cname"] = _mx["cluster"].map(dict(zip(_codes, _clabels)))
                st.altair_chart(
                    alt.Chart(_mx).mark_rect(stroke=_pe_surface(), strokeWidth=2).encode(
                        x=alt.X("cname:O", title="Cluster", scale=alt.Scale(domain=_clabels), axis=alt.Axis(labelAngle=0)),
                        y=alt.Y("axis_value:O", title=None),
                        color=alt.Color("share:Q", title="Share %", scale=alt.Scale(range=list(reversed(_PE_SEQ)) if _pe_dark() else _PE_SEQ, domain=[0, 100])),
                        tooltip=[alt.Tooltip("axis_value:N", title=_axis_name), alt.Tooltip("cname:N", title="Cluster"),
                                 alt.Tooltip("turns:Q", title="Turns"), alt.Tooltip("share:Q", title="Share %")],
                    ).properties(height=max(120, 34 * _mx["axis_value"].nunique() + 50)), use_container_width=True)

            st.markdown("---")

            def _div_post(resp):
                # The explanation opens with the cluster names, as Knowledge
                # Explorer's does; they label the legends and the tables.
                import re as _re_pe
                import json as _json_pe
                _m = _re_pe.search(r"```json\s*(\{.*?\})\s*```", resp, _re_pe.DOTALL)
                if not _m:
                    return resp
                try:
                    _raw = _json_pe.loads(_m.group(1))
                    _nm = {}
                    for _ck, _cv in _raw.items():
                        _ck = str(_ck).strip().upper()
                        _nm[_ck if _ck.startswith("C") else f"C{_ck}"] = str(_cv).strip()[:12]
                    st.session_state._pe_cluster_names = _nm
                    st.session_state._pe_names_new = True
                except Exception:
                    pass
                return _re_pe.sub(r"```json\s*\{.*?\}\s*```\s*", "", resp, count=1, flags=_re_pe.DOTALL).strip()
            _explanation_block("_pe_div_expl", "Diversity Analyst PE", "agent_23DataAnalyst.json",
                               lambda: dmpe.diversity_context(_sc, _cl, _smry, _cs["diversity"], _stop, 5),
                               "Diversity", "pe_dv", postprocess=_div_post)
            if st.session_state.pop("_pe_names_new", False):
                st.rerun()

    # =================================================================
    # 4. Achievement
    # =================================================================
    with _tab_ach:
        st.markdown("#### Themes")
        # The seed is kept for the browser session, so a change to the themes in
        # setting.yaml would otherwise not show until the next login. Themes
        # brought back by a saved analysis are kept as they are.
        _dt = dmpe.default_themes() or [("", "")]
        if ("_pe_theme_seed" not in st.session_state
                or st.session_state.get("_pe_theme_seed_src") not in (_dt, "loaded")):
            st.session_state._pe_theme_seed = pd.DataFrame(
                [{"Theme": _n, "What counts as achieving it": _c} for _n, _c in _dt])
            st.session_state._pe_theme_seed_src = _dt
            st.session_state.pop(_pe_wkey("pe_themes"), None)
        _themes_df = st.data_editor(
            st.session_state._pe_theme_seed, num_rows="dynamic", hide_index=True, key=_pe_wkey("pe_themes"),
            column_config={
                "Theme": st.column_config.TextColumn("Theme", width="medium", help="A short name, used as the label."),
                "What counts as achieving it": st.column_config.TextColumn("What counts as achieving it", width="large", help="The task and the criteria the user inputs are scored against."),
            })
        st.session_state._pe_theme_now = _themes_df
        _themes = []
        for _i, _row in enumerate(_themes_df.to_dict("records"), 1):
            _n, _t = (("" if pd.isna(_v) else str(_v).strip()) for _v in
                      (_row.get("Theme"), _row.get("What counts as achieving it")))
            if _n or _t:
                _themes.append((_n or f"Theme {_i}", _t or _n))
        # The table cuts long criteria off; the full text is what gets scored.
        if _themes:
            st.markdown("\n".join(f"- **{_n}** — {_t}" if _t != _n else f"- **{_n}**" for _n, _t in _themes))

        _ac = st.columns([1, 1, 2])
        _unit = _ac[0].radio("Score per:", ["Session", "Input"], index=_pe_widx("pe_unit", ["Session", "Input"]), horizontal=True, key=_pe_wkey("pe_unit"),
                             help="Session: the user's inputs of one session in the period, taken together. Input: every input on its own (more LLM calls).")
        _max_units = int(_ac[1].number_input("Max scored per theme:", min_value=1, max_value=5000, value=_pe_wval("pe_max_units", 50), key=_pe_wkey("pe_max_units"),
                                             help="When there are more, the ones closest to the theme (by vector) are scored and the rest are left unscored."))
        _units = _pe_memo(("units", _unit), lambda: dmpe.achievement_units(_sc, _unit))
        _ac[2].caption(f"{len(_units):,} {_unit.lower()}s in scope. Each theme scores up to {min(len(_units), _max_units):,} of them, "
                       "5 per LLM call. Scores are stored, so the same theme, text and model is never scored twice.")
        _saf, _sag, _seng, _spers = _agent_engine_selectors("Scoring", "pe_sc")

        _score_clicked = st.button("Score", key="pe_score_run", type="primary", disabled=not (_themes and len(_units)))
        _ach_busy = _pe_busy_slot()
        if _score_clicked:
            _use_af = _saf or "agent_23DataAnalyst.json"
            try:
                _agent = _agent_with_engine(_use_af, _seng, _spers)
                _instr = _agent.set_prompt_template("Achievement Scorer PE")

                def _call(prompt):
                    _out = ""
                    for _, _ch, _ in _agent.generate_response("LLM", prompt, [], stream_mode=False):
                        if _ch:
                            _out += _ch
                    return _out
                _model_tag = f"{_use_af}|{_seng or 'default'}"
                _res = dict(st.session_state.get("_pe_scores") or {})
                for _name, _text in _themes:
                    _cand = _units
                    if len(_units) > _max_units:
                        if "qvec" not in _sc:
                            with _ach_busy, st.spinner("Loading vectors..."):
                                dmpe.load_vectors(_sc)
                        _tv = None
                        try:
                            _tv = dmpe.embed_query(_text)
                        except Exception as e:
                            st.warning(f"The theme could not be embedded ({e}); scoring the first {_max_units} instead of the closest.")
                        _cand = dmpe.rank_units_for_theme(_sc, _units, _tv).head(_max_units)
                    _sbar = _ach_busy.progress(0.0, text=f"Scoring \"{_name}\"...")
                    _scored = dmpe.score_units(
                        _text, _cand, _call, _model_tag, _instr, unit_kind=_unit,
                        on_progress=lambda i, n: _sbar.progress(min(i / max(n, 1), 1.0), text=f"Scoring \"{_name}\"... {i}/{n}"))
                    _sbar.empty()
                    _res[_name] = {"scored": _scored, "text": _text, "unit": _unit, "candidates": len(_cand),
                                   "total": len(_units), "model": _model_tag, "run": datetime.now().strftime("%H%M%S")}
                st.session_state._pe_scores = _res
            except Exception as e:
                st.error(f"Scoring error: {e}")

        _scores = st.session_state.get("_pe_scores") or {}
        if _scores:
            st.markdown("---")
            _tsel = st.selectbox("Theme:", list(_scores.keys()), key="pe_theme_sel")
            _r = _scores[_tsel]
            _scd = _r["scored"]
            st.caption(f"{_r['text'][:200]} — scored {len(_scd):,} of {_r['total']:,} {_r['unit'].lower()}s "
                       f"({int(_scd['cached'].sum()) if len(_scd) else 0:,} from stored scores) with {_r['model']}.")
            if _scd.empty:
                st.info("Nothing was scored. The model's reply could not be read as scores; try another engine.")
            else:
                _tag = f"{_tsel}:{_r['run']}"
                _bc = _pe_memo(("bands", _tag), lambda: dmpe.band_counts(_scd))
                _b1, _b2 = st.columns([1, 1])
                _b1.markdown("**Score bands**")
                _bars = alt.Chart(_bc).mark_bar(size=22, cornerRadiusEnd=4, color=(_PE_SERIES_DARK if _pe_dark() else _PE_SERIES_LIGHT)[0]).encode(
                    y=alt.Y("band:O", title="Score", sort=list(_bc["band"])), x=alt.X("units:Q", title=f"{_r['unit']}s"),
                    tooltip=[alt.Tooltip("band:N", title="Score"), alt.Tooltip("units:Q", title=f"{_r['unit']}s")])
                _b1.altair_chart((_bars + _bars.mark_text(align="left", dx=4).encode(text="units:Q")).properties(height=200),
                                 use_container_width=True)
                _b2.markdown(f"**Ranking by {_axis_name.lower()}**")
                _b2.dataframe(
                    _pe_memo(("ach_rank", _tag), lambda: dmpe.achievement_ranking(_scd)), hide_index=True,
                    column_config={
                        "rank": st.column_config.NumberColumn("#", width="small"),
                        "axis_value": st.column_config.TextColumn(_axis_name),
                        "units": st.column_config.NumberColumn(f"{_r['unit']}s scored"),
                        "best": st.column_config.ProgressColumn("Best", min_value=0, max_value=100, format="%d"),
                        "average": st.column_config.NumberColumn("Average", format="%.1f"),
                        "users": st.column_config.NumberColumn("Users"),
                    })
                st.markdown(f"**{_r['unit']}s by score**")
                st.dataframe(
                    _scd[["score", "band", "user_id", "label", "ts", "reason"]], hide_index=True,
                    column_config={
                        "score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d"),
                        "band": st.column_config.TextColumn("Band", width="small"),
                        "user_id": st.column_config.TextColumn("User"),
                        "label": st.column_config.TextColumn("Session"),
                        "ts": st.column_config.DatetimeColumn("Started", format="YYYY-MM-DD HH:mm"),
                        "reason": st.column_config.TextColumn("Why", width="large"),
                    })
                _bands = [b for b in _bc["band"] if int(_bc.loc[_bc["band"] == b, "units"].iloc[0]) > 0]
                _bsel = st.selectbox("Score band:", _bands, key="pe_band_sel")
                _b_turns = _pe_memo(("band_turns", _tag, _bsel),
                                    lambda: {t for ts in _scd.loc[_scd["band"] == _bsel, "turns"] for t in ts})
                st.markdown(f"#### Score {_bsel}: how the agent answered ({len(_b_turns):,} turns)")
                _pe_answer_panel(dmpe, _sc, _b_turns, f"band:{_tag}:{_bsel}", _top_n, _stop)
                st.markdown(f"#### Score {_bsel}: Knowledge Utility per Knowledge / Book")
                _pe_ku_sections(dmpe, _sc, dmpe.turn_akeys(_sc, _b_turns), f"band:{_tag}:{_bsel}")

    # A dialog is not part of the page, so the report would leave out what was
    # looked at in one. When the analysis is saved, every dialog opened since
    # it ran is written after the tabs, each folded.
    _opened = st.session_state.get("_pe_opened") or []
    if _opened and dmper.active() is not None:
        st.markdown("### Examples and Knowledge References opened")
        st.caption("What the dialogs showed during this analysis, in the order they were opened.")
        for _o in _opened:
            with st.expander(f"{'Example' if _o['kind'] == 'example' else 'Knowledge Reference'}: {_o['title']}", _fold=True):
                if _o["kind"] == "example":
                    _pe_example_body(dmpe, _sc, _o.get("example"), _o["tag"], _o.get("note", ""))
                else:
                    st.caption(f"Over the {len(_o['akeys']):,} answers to these inputs.")
                    _pe_ku_sections(dmpe, _sc, _o["akeys"], _o["tag"])

    # Opened after every tab, so a dialog never moves what is drawn above it
    # (a tab strip whose place changes goes back to its first tab).
    _dlg = st.session_state.pop("_pe_dialog", None)
    if _dlg and all(_o["tag"] != _dlg["tag"] for _o in _opened):
        st.session_state._pe_opened = _opened + [_dlg]
    if _dlg and _dlg["kind"] == "example":
        _pe_example_dialog(_dlg["title"], _dlg.get("note", ""), _dlg["example"], _dlg["tag"])
    elif _dlg:
        _pe_knowledge_dialog(_dlg["title"], _dlg["akeys"], _dlg["tag"])


def _pe_agent_section():
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    import altair as alt
    import DigiM_PerformanceExplorer as dmpe
    alt.data_transformers.disable_max_rows()
    _M = "_pea_memo"

    if "_pe_ready" not in st.session_state:
        st.session_state._pe_ready = dmpe.available()
    _ok, _why = st.session_state._pe_ready
    if not _ok:
        st.info(f"{_why} This view reads the PostgreSQL analytics archive (digim_*_archive) only.")
        if st.button("Retry", key="pea_retry"):
            del st.session_state["_pe_ready"]
            st.rerun()
        return
    _pe_archive_notice(dmpe, "pea")
    if "_pe_options" not in st.session_state:
        st.session_state._pe_options = dmpe.filter_options()
    _opt = st.session_state._pe_options
    _tz = str(dmpe.display_tz())

    # --- Conditions ------------------------------------------------------
    _last = _opt["last"] or datetime.now()
    _c = st.columns(4)
    _d_from = _c[0].date_input("From:", value=_pe_wval("pea_from_d", (_last - timedelta(days=30)).date()), key=_pe_wkey("pea_from_d"))
    _t_from = _c[1].time_input("From (time):", value=_pe_wval("pea_from_t", dt_time(0, 0)), step=60, key=_pe_wkey("pea_from_t"))
    _d_to = _c[2].date_input("To:", value=_pe_wval("pea_to_d", _last.date()), key=_pe_wkey("pea_to_d"))
    _t_to = _c[3].time_input("To (time):", value=_pe_wval("pea_to_t", dt_time(23, 59)), step=60, key=_pe_wkey("pea_to_t"))
    _agents = st.multiselect("Agents:", _opt["agents"], default=_pe_wsel("pea_agents", _opt["agents"]), key=_pe_wkey("pea_agents"), placeholder="All agents")
    st.caption(f"Times are in {_tz}. A turn answered by several agents counts for each of them.")
    _private = st.checkbox("Private Mode", value=_pe_wval("pea_private", True), key=_pe_wkey("pea_private"),
                           help="Same as the chat's Private Mode: leave out the knowledge chunks flagged private (vector Knowledge / Book). Graph and PageIndex have no private flag and stay.")

    _clicked = st.button("Run analysis", key="pea_run", type="primary")
    _busy = _pe_busy_slot()
    if _clicked:
        _p_from = datetime.combine(_d_from, _t_from)
        _p_to = datetime.combine(_d_to, _t_to) + timedelta(minutes=1)
        if _p_to <= _p_from:
            _busy.warning("\"To\" must be later than \"From\".")
        else:
            with _busy:
                with st.spinner("Loading answers..."):
                    _new = dmpe.load_agent_scope(_p_from, _p_to, _agents)
                if len(_new["answers"]):
                    _bar = st.progress(0.0, text="Extracting keywords...")
                    dmpe.tokenize_scope(_new, on_progress=lambda i, n: _bar.progress(
                        min(i / max(n, 1), 1.0), text=f"Extracting keywords... {i}/{n}"), inputs=False)
                    _bar.empty()
                    with st.spinner("Loading references and steps..."):
                        dmpe.load_refs(_new, private_mode=_private)
                        dmpe.load_steps(_new)
            st.session_state._pea_scope = _new
            for _k in (_M, "_pea_reask"):
                st.session_state.pop(_k, None)

    _sc = st.session_state.get("_pea_scope")
    if _sc is None:
        st.caption("Set the period and the agents, then press \"Run analysis\".")
        return
    if not len(_sc["answers"]):
        st.info("No answers match these conditions.")
        return

    _pf, _pt = _sc["period"]
    _desc = [f"{_pf:%Y-%m-%d %H:%M} – {(_pt - timedelta(minutes=1)):%Y-%m-%d %H:%M}"]
    if _sc["filters"]["agents"]:
        _desc.append("agents: " + ", ".join(dmpe.agent_label(a) for a in _sc["filters"]["agents"]))
    _desc.append(_pe_private_note(_sc).strip().rstrip("."))
    dmper.arm("Performance Explorer — Agent summary", f"Times are in {_tz}.")
    st.caption("Showing: " + " / ".join(_desc))

    _an = _sc["answers"]
    _steps = _sc.get("steps")
    _cov = _pe_memo(("coverage",), lambda: dmpe.steps_coverage(_sc), _M)
    _kc = st.columns(5)
    _kc[0].metric("Agents", f"{_an['agent'].nunique():,}")
    _kc[1].metric("Answers", f"{len(_an):,}")
    _kc[2].metric("Turns", f"{len(_sc['turns']):,}")
    _kc[3].metric("References", f"{len(_sc['refs']):,}")
    _kc[4].metric("Answers with step data", f"{_cov[0]:,}")

    _s = st.columns([1, 3])
    _top_n = int(_s[0].number_input("Top N (keywords / knowledge):", min_value=3, max_value=50, value=_pe_wval("pea_top_n", 10), key=_pe_wkey("pea_top_n")))
    _stop = dmpe.parse_stop_words(_s[1].text_input(
        "Exclude words (comma separated):", value=_pe_wval("pea_stop", ""), key=_pe_wkey("pea_stop"),
        help="Words to leave out of every keyword ranking and word cloud, on top of the built-in list of filler words."))

    _names = _pe_memo(("agents",), lambda: list(_an["agent"].value_counts().index), _M)
    _keep = _pe_memo(("axis_values",), lambda: dmpe.axis_values(_sc), _M)
    _no_steps = ("Support-agent, skill and rewrite records are not in the archive yet. "
                 "Run History Retention > Backup Now once; after that every turn brings its own records.")

    def _agent_pick(label, key, with_all=True):
        _o = (["(all agents)"] if with_all else []) + _names
        _v = st.selectbox(label, _o, key=key)
        return None if _v == "(all agents)" else _v

    def _akeys(agent):
        return _pe_memo(("akeys", agent), lambda: set(_an["akey"] if agent is None else _an.loc[_an["agent"] == agent, "akey"]), _M)

    _tabs = st.tabs(["1. Output", "2. Habit", "3. Knowledge", "4. Skill", "5. Support agents", "6. Feedback signals"])

    # =================================================================
    # 1. Output
    # =================================================================
    with _tabs[0]:
        st.markdown("#### By agent")
        st.dataframe(
            _pe_memo(("summary",), lambda: dmpe.agent_summary(_sc), _M), hide_index=True,
            column_config={
                "agent": st.column_config.TextColumn("Agent"),
                "answers": st.column_config.NumberColumn("Answers"),
                "turns": st.column_config.NumberColumn("Turns"),
                "sessions": st.column_config.NumberColumn("Sessions"),
                "users": st.column_config.NumberColumn("Users"),
                "avg_answer_chars": st.column_config.NumberColumn("Avg answer chars", format="%d"),
                "avg_answer_sec": st.column_config.NumberColumn("Avg sec to answer", format="%.1f", help="From the input being sent to the answer being finished, retrieval included."),
                "avg_llm_sec": st.column_config.NumberColumn("Avg LLM sec", format="%.1f", help="The main LLM call alone. Empty for answers mirrored between March 2026 and the fix of the response-time export whose history is gone."),
                "avg_prompt_tokens": st.column_config.NumberColumn("Avg prompt tokens", format="%d"),
                "avg_response_tokens": st.column_config.NumberColumn("Avg response tokens", format="%d"),
                "response_tokens": st.column_config.NumberColumn("Response tokens", format="%d"),
                "refs_per_answer": st.column_config.NumberColumn("Refs / answer", format="%.1f"),
                "models": st.column_config.TextColumn("Models", width="large"),
            })
        st.markdown(f"#### Turns per {_sc['bucket']}")
        _tl = _pe_memo(("timeline",), lambda: dmpe.usage_timeline(_sc, _keep), _M)
        st.altair_chart(
            alt.Chart(_tl).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60, filled=True)).encode(
                x=alt.X("bucket:T", title=None), y=alt.Y("turns:Q", title="Turns"),
                color=_pe_series_color(dmpe, _keep, set(_tl["series"]), "Agent"),
                tooltip=[alt.Tooltip("series:N", title="Agent"), alt.Tooltip("bucket:T", title="Period"),
                         alt.Tooltip("turns:Q", title="Turns")],
            ).properties(height=280), use_container_width=True)
        st.markdown("#### By model")
        st.dataframe(
            _pe_memo(("models",), lambda: dmpe.agent_models(_sc), _M), hide_index=True,
            column_config={
                "agent": st.column_config.TextColumn("Agent"),
                "model_name": st.column_config.TextColumn("Model"),
                "answers": st.column_config.NumberColumn("Answers"),
                "avg_answer_chars": st.column_config.NumberColumn("Avg answer chars", format="%d"),
                "avg_answer_sec": st.column_config.NumberColumn("Avg sec to answer", format="%.1f"),
                "avg_llm_sec": st.column_config.NumberColumn("Avg LLM sec", format="%.1f"),
                "avg_response_tokens": st.column_config.NumberColumn("Avg response tokens", format="%d"),
            })
        _oa = _agent_pick("Answer keywords of:", "pea_out_agent")
        st.markdown(f"#### What {_oa or 'the agents'} wrote about")
        _pe_answer_panel(dmpe, _sc, None, f"agent:{_oa}", _top_n, _stop, akeys=None if _oa is None else _akeys(_oa), store=_M)

    # =================================================================
    # 2. Habit
    # =================================================================
    with _tabs[1]:
        st.markdown("#### Practices that ran")
        st.dataframe(
            _pe_memo(("habit",), lambda: dmpe.habit_summary(_sc), _M), hide_index=True,
            column_config={
                "agent": st.column_config.TextColumn("Agent"),
                "practice": st.column_config.TextColumn("Practice"),
                "answers": st.column_config.NumberColumn("Answers"),
                "turns": st.column_config.NumberColumn("Turns"),
                "share": st.column_config.NumberColumn("Share %", help="Share of the agent's answers."),
            })
        _ht, _hk = _pe_memo(("habit_timeline",), lambda: dmpe.habit_timeline(_sc), _M)
        st.markdown(f"#### Answers per {_sc['bucket']} by practice")
        st.altair_chart(
            alt.Chart(_ht).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60, filled=True)).encode(
                x=alt.X("bucket:T", title=None), y=alt.Y("answers:Q", title="Answers"),
                color=_pe_series_color(dmpe, _hk, set(_ht["series"]), "Practice"),
                tooltip=[alt.Tooltip("series:N", title="Practice"), alt.Tooltip("bucket:T", title="Period"),
                         alt.Tooltip("answers:Q", title="Answers")],
            ).properties(height=280), use_container_width=True)
        st.markdown("#### Habit chosen by the Thinking agent")
        if _steps is None:
            st.info(_no_steps)
        else:
            _hb, _bk = _pe_memo(("thinking",), lambda: dmpe.thinking_choices(_sc), _M)
            if _hb.empty:
                st.caption("The Thinking agent did not run in this selection.")
            else:
                st.dataframe(
                    _hb, hide_index=True,
                    column_config={
                        "agent": st.column_config.TextColumn("Agent"),
                        "habit": st.column_config.TextColumn("Habit chosen"),
                        "turns": st.column_config.NumberColumn("Turns"),
                        "share": st.column_config.NumberColumn("Share %", help="Share of the agent's turns where Thinking ran."),
                        "avg_sec": st.column_config.NumberColumn("Avg thinking sec", format="%.1f"),
                    })
                st.caption("A practice with no row here was started by a command or a fixed setting, not chosen by Thinking.")

    # =================================================================
    # 3. Knowledge
    # =================================================================
    with _tabs[2]:
        _ka = _agent_pick("Knowledge and Books of:", "pea_kn_agent", with_all=False)
        _kk = _akeys(_ka)
        _kn_busy = _pe_busy_slot()
        st.markdown("#### By knowledge base")
        _rs = _pe_memo(("rag", _ka), lambda: dmpe.rag_summary(_sc, _kk), _M)
        if _rs.empty:
            st.caption("No knowledge was referenced in this selection.")
        else:
            st.dataframe(
                _rs, hide_index=True,
                column_config={
                    "rag_name": st.column_config.TextColumn("RAG"),
                    "db_name": st.column_config.TextColumn("DB"),
                    "references": st.column_config.NumberColumn("References"),
                    "chunks": st.column_config.NumberColumn("Distinct knowledge"),
                    "answers": st.column_config.NumberColumn("Answers"),
                    "answer_share": st.column_config.NumberColumn("Answer share %", help="Share of the answers in this selection that referenced it."),
                    "utility_sum": st.column_config.NumberColumn("Cumulative utility", format="%.2f"),
                    "utility_avg": st.column_config.NumberColumn("Avg utility", format="%.3f"),
                })

        _secs, _has_cfg = _pe_memo(("kn_sections", _ka, _top_n), lambda: dmpe.knowledge_sections(_sc, _ka, _top_n), _M)
        st.markdown("#### Most used knowledge, per Knowledge and Book")
        st.caption("In the order the agent lists its Knowledge, then its Books." if _has_cfg else
                   "This agent's file is no longer there, so its knowledge bases are listed by references.")

        def _maps():
            return {_x["rag_name"]: dmpe.knowledge_map(_x["collections"], private_mode=bool(_sc.get("private_mode")))
                    for _x in _secs
                    if _x["collections"] and len(_x["ranking"])}
        if ("kn_maps", _ka) not in st.session_state.get(_M, {}):
            with _kn_busy, st.spinner("Placing the knowledge on a map..."):
                _kmaps = _pe_memo(("kn_maps", _ka), _maps, _M)
        else:
            _kmaps = _pe_memo(("kn_maps", _ka), _maps, _M)

        _pal = _PE_SERIES_DARK if _pe_dark() else _PE_SERIES_LIGHT
        for _x in _secs:
            _r = _x["ranking"]
            _kind = " · ".join(v for v in (_x["origin"], _x["retriever"], "" if _x["active"] or not _x["retriever"] else "inactive") if v)
            st.markdown(f"**{_x['rag_name']}** — {_kind}")
            if _r.empty:
                st.caption("Not referenced in this selection.")
                continue
            st.caption(f"{_x['references']:,} references to {_x['distinct']:,} knowledge.")
            _top = _r[_r["top"]]
            st.dataframe(
                _top[["rank", "title", "db_name", "ref_count", "answers", "dist_q", "dist_a", "utility_sum"]], hide_index=True,
                column_config={
                    "rank": st.column_config.NumberColumn("#", width="small"),
                    "title": st.column_config.TextColumn("Knowledge", width="large"),
                    "db_name": st.column_config.TextColumn("DB"),
                    "ref_count": st.column_config.NumberColumn("References"),
                    "answers": st.column_config.NumberColumn("Answers"),
                    "dist_q": st.column_config.NumberColumn("To question", format="%.3f", help="Average distance between the knowledge and the question. Smaller = closer."),
                    "dist_a": st.column_config.NumberColumn("To answer", format="%.3f", help="Average distance between the knowledge and the answer. Smaller = closer."),
                    "utility_sum": st.column_config.NumberColumn("Cumulative utility", format="%.3f"),
                })
            _g1, _g2 = st.columns([1, 1])
            _bd = _top.dropna(subset=["dist_q", "dist_a"])
            if _bd.empty:
                _g1.caption("No distances are recorded for this knowledge base, so there is no bar chart.")
            else:
                _bd = _bd.assign(label=_bd["rank"].astype(str) + ". " + _bd["title"].str.slice(0, 26))
                _long = pd.concat([
                    _bd[["label", "rank", "title"]].assign(measure="To question", distance=_bd["dist_q"]),
                    _bd[["label", "rank", "title"]].assign(measure="To answer", distance=_bd["dist_a"])])
                _g1.altair_chart(
                    alt.Chart(_long).mark_bar(cornerRadiusEnd=3).encode(
                        y=alt.Y("label:N", title=None, sort=list(_bd["label"]), axis=alt.Axis(labelLimit=220)),
                        yOffset=alt.YOffset("measure:N", sort=["To question", "To answer"]),
                        x=alt.X("distance:Q", title="Distance (smaller = closer)"),
                        color=alt.Color("measure:N", title=None, sort=["To question", "To answer"],
                                        scale=alt.Scale(domain=["To question", "To answer"], range=_pal[:2]),
                                        legend=alt.Legend(orient="top")),
                        tooltip=[alt.Tooltip("title:N", title="Knowledge"), alt.Tooltip("measure:N", title="Measure"),
                                 alt.Tooltip("distance:Q", title="Distance", format=".3f")],
                    ).properties(height=max(160, 34 * len(_bd) + 60)), use_container_width=True)
            _mp = _kmaps.get(_x["rag_name"])
            if _mp is None:
                _g2.caption("No map for this knowledge base: only vector collections can be placed on one.")
            else:
                _md = _mp.merge(_r[["db_name", "chunk_id", "ref_count", "rank", "top"]], on=["db_name", "chunk_id"], how="left")
                _md["state"] = np.where(_md["top"].fillna(False).astype(bool), f"Top {int(_top_n)}",
                                        np.where(_md["ref_count"].notna(), "Referenced", "Not referenced"))
                _md["ref_count"] = _md["ref_count"].fillna(0)
                _md["title"] = _md["title"].str.slice(0, 60)
                _dom = [f"Top {int(_top_n)}", "Referenced", "Not referenced"]
                _pts = alt.Chart(_md).mark_circle(stroke=_pe_surface(), strokeWidth=1).encode(
                    x=alt.X("x:Q", axis=None), y=alt.Y("y:Q", axis=None),
                    color=alt.Color("state:N", title=None, sort=_dom, legend=alt.Legend(orient="top"),
                                    scale=alt.Scale(domain=_dom, range=[_pal[0], "#86b6ef", _pe_gray()])),
                    size=alt.Size("ref_count:Q", legend=None, scale=alt.Scale(range=[45, 420])),
                    order=alt.Order("ref_count:Q"),
                    tooltip=[alt.Tooltip("title:N", title="Knowledge"), alt.Tooltip("db_name:N", title="DB"),
                             alt.Tooltip("state:N", title="State"), alt.Tooltip("ref_count:Q", title="References")])
                _lbl = alt.Chart(_md[_md["state"] == _dom[0]]).mark_text(dx=10, dy=-10, fontSize=11).encode(
                    x="x:Q", y="y:Q", text="rank:Q")
                _g2.altair_chart((_pts + _lbl).properties(height=max(260, 34 * len(_bd) + 60)), use_container_width=True)
        st.caption("Bars: the average distance of each top knowledge to the questions and to the answers that referenced it. "
                   "Map: every knowledge of the collection placed by the first two principal components of its vector, "
                   "as in Analytics Results - Knowledge Utility; size follows the number of references.")
        if _steps is not None:
            _hb, _bk = _pe_memo(("thinking",), lambda: dmpe.thinking_choices(_sc), _M)
            _bk = _bk if _bk.empty else _bk[_bk["agent"] == _ka]
            if len(_bk):
                st.markdown("#### Books the Thinking agent chose")
                st.dataframe(_bk, hide_index=True, column_config={
                    "agent": st.column_config.TextColumn("Agent"), "book": st.column_config.TextColumn("Book"),
                    "turns": st.column_config.NumberColumn("Turns")})

    # =================================================================
    # 4. Skill
    # =================================================================
    with _tabs[3]:
        if _steps is None:
            st.info(_no_steps)
        else:
            _sk, _rw = _pe_memo(("skills",), lambda: dmpe.skill_summary(_sc), _M)
            st.markdown("#### Skills that ran")
            if _sk.empty:
                st.caption("No skill ran in this selection.")
            else:
                st.dataframe(
                    _sk, hide_index=True,
                    column_config={
                        "step_name": st.column_config.TextColumn("Skill"),
                        "phase": st.column_config.TextColumn("Phase", width="small"),
                        "runs": st.column_config.NumberColumn("Runs"),
                        "avg_sec": st.column_config.NumberColumn("Avg sec", format="%.1f", help="Recorded for turns run after this version was installed; empty for earlier ones."),
                        "total_sec": st.column_config.NumberColumn("Total sec", format="%d"),
                        "prompt_tokens": st.column_config.NumberColumn("Prompt tokens", format="%d", help="Tokens the skill's own LLM calls consumed, on top of the main answer. 0 for skills that call no LLM."),
                        "response_tokens": st.column_config.NumberColumn("Response tokens", format="%d"),
                        "errors": st.column_config.NumberColumn("Errors"),
                        "skipped": st.column_config.NumberColumn("Not applied", help="AFTER skills whose output was not applied to the answer."),
                        "merge": st.column_config.TextColumn("Merge"),
                        "models": st.column_config.TextColumn("Models"),
                    })
            st.markdown("#### Answers rewritten afterwards")
            if _rw.empty:
                st.caption("No answer was rewritten in this selection.")
            else:
                st.dataframe(
                    _rw, hide_index=True,
                    column_config={
                        "agent": st.column_config.TextColumn("Agent"),
                        "step_name": st.column_config.TextColumn("Skill"),
                        "rewrites": st.column_config.NumberColumn("Rewrites"),
                        "answers": st.column_config.NumberColumn("Answers"),
                        "avg_chars_before": st.column_config.NumberColumn("Avg chars before", format="%d"),
                        "avg_chars_after": st.column_config.NumberColumn("Avg chars after", format="%d"),
                    })

    # =================================================================
    # 5. Support agents
    # =================================================================
    with _tabs[4]:
        if _steps is None:
            st.info(_no_steps)
        else:
            _sa = _agent_pick("Support agents of:", "pea_sup_agent")
            _sup = _pe_memo(("support", _sa), lambda: dmpe.support_summary(_sc, _sa), _M)
            if _sup.empty:
                st.caption("No support agent ran in this selection.")
            else:
                st.markdown("#### Runs, time and tokens")
                st.dataframe(
                    _sup, hide_index=True,
                    column_config={
                        "step": st.column_config.TextColumn("Step"),
                        "who": st.column_config.TextColumn("Agent / engine"),
                        "step_model": st.column_config.TextColumn("Model"),
                        "runs": st.column_config.NumberColumn("Runs"),
                        "avg_sec": st.column_config.NumberColumn("Avg sec", format="%.1f"),
                        "total_sec": st.column_config.NumberColumn("Total sec", format="%d"),
                        "prompt_tokens": st.column_config.NumberColumn("Prompt tokens", format="%d"),
                        "response_tokens": st.column_config.NumberColumn("Response tokens", format="%d"),
                    })
                _tb, _tb_n, _tb_wait = _pe_memo(("time", _sa), lambda: dmpe.time_breakdown(_sc, _sa), _M)
                if len(_tb):
                    st.markdown("#### Where the time goes (seconds per answer)")
                    _bars = alt.Chart(_tb).mark_bar(size=22, cornerRadiusEnd=4, color=(_PE_SERIES_DARK if _pe_dark() else _PE_SERIES_LIGHT)[0]).encode(
                        y=alt.Y("step:N", title=None, sort="-x"), x=alt.X("sec_per_answer:Q", title="Seconds per answer"),
                        tooltip=[alt.Tooltip("step:N", title="Step"), alt.Tooltip("sec_per_answer:Q", title="Sec per answer")])
                    st.altair_chart((_bars + _bars.mark_text(align="left", dx=4).encode(text=alt.Text("sec_per_answer:Q", format=".1f"))
                                     ).properties(height=max(120, 34 * len(_tb) + 40)), use_container_width=True)
                    st.caption(f"Over the {_tb_n:,} answers that have step data; the user waited {_tb_wait:.1f} s on average. "
                               "Query generators and the meta search run in parallel, so the bars can add up to more than that. "
                               "The dialog digest runs after the answer is shown.")

    # =================================================================
    # 6. Feedback signals
    # =================================================================
    with _tabs[5]:
        st.caption("Written feedback is too rare to analyse, so this tab shows what users did to the answers instead.")
        st.dataframe(
            _pe_memo(("signals",), lambda: dmpe.feedback_signals(_sc), _M), hide_index=True,
            column_config={
                "agent": st.column_config.TextColumn("Agent"),
                "answers": st.column_config.NumberColumn("Answers", help="Answers still in the session."),
                "deleted": st.column_config.NumberColumn("Deleted", help="Answers the user removed from the session."),
                "deleted_rate": st.column_config.NumberColumn("Deleted %", format="%.1f"),
                "memory_excluded": st.column_config.NumberColumn("Kept out of memory", help="Answers the user excluded from the conversation memory."),
                "memory_excluded_rate": st.column_config.NumberColumn("Kept out %", format="%.1f"),
                "rewritten": st.column_config.NumberColumn("Rewritten", help="Answers rewritten afterwards with a skill. Empty until the step records reach the archive."),
            })
        st.markdown("#### Asked again right away")
        _rc = st.columns([2, 1, 2])
        _thr = _rc[0].slider("Counts as the same question from similarity:", min_value=0.80, max_value=1.00, value=0.93, step=0.01, key="pea_reask_thr")
        _rc[1].markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
        _ra_clicked = _rc[1].button("Compute", key="pea_reask_run", help="Loads the input vectors and compares each input with the next one in the same session.")
        _ra_busy = _pe_busy_slot()
        if _ra_clicked:
            with _ra_busy, st.spinner("Comparing consecutive inputs..."):
                if "qvec" not in _sc:
                    dmpe.load_vectors(_sc)
                st.session_state._pea_reask = dmpe.reask_pairs(_sc)
        _pairs = st.session_state.get("_pea_reask")
        if _pairs is None:
            st.caption("Press \"Compute\" to compare each input with the next one in the same session.")
        elif _pairs.empty:
            st.info("No consecutive turns with vectors in this selection.")
        else:
            st.dataframe(
                _pe_memo(("reask", _thr), lambda: dmpe.reask_summary(_pairs, _thr), _M), hide_index=True,
                column_config={
                    "agent": st.column_config.TextColumn("Agent"),
                    "followed_turns": st.column_config.NumberColumn("Turns followed by another", help="Turns with a vectorized next turn in the same session."),
                    "reasked": st.column_config.NumberColumn("Asked again"),
                    "reask_rate": st.column_config.NumberColumn("Asked again %", format="%.1f"),
                })
            _hit = _pairs[_pairs["similarity"] >= _thr].sort_values("similarity", ascending=False)
            st.caption(f"{len(_hit):,} of {len(_pairs):,} follow-up inputs are at least {_thr:.2f} similar to the input before them. "
                       "A reused instruction with different content also scores high (around 0.85-0.92 here), "
                       "so check the examples before reading the rate as dissatisfaction. Inputs without a vector are not compared.")
            if len(_hit) and st.checkbox("Show examples", key="pea_reask_show"):
                for _r in _hit.head(5).itertuples(index=False):
                    st.markdown(f"**{', '.join(_r.agent)}** · {_r.ts:%Y-%m-%d %H:%M} · similarity {_r.similarity:.2f}")
                    st.code(_r.input[:400] + ("…" if len(_r.input) > 400 else ""), language=None, wrap_lines=True)
                    st.caption("→ asked next")
                    st.code(_r.next_input[:400] + ("…" if len(_r.next_input) > 400 else ""), language=None, wrap_lines=True)
                    st.divider()


### Performance Explorer: Agent section, knowledge map of one agent ###
def _agent_performance_explorer():
    """Agent-side analytics — cross-session aggregates per agent. Mirrors UME
    in shape: pick an agent, optional period, then two tabs:
      - Overview: scale (sessions/turns/users/period) + monthly activity
      - KB Utilization: per-RAG scatter (query-type colored, referenced
        chunks highlighted), top-N rankings, PageIndex page hotspots."""
    st = dmper.ui()  # records what is drawn while an HTML export is being prepared
    import DigiM_AgentPerformanceExplorer as ape
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import io as _io_ape

    # --- Agent + period picker -------------------------------------------
    _all_agents = ape.list_agents_with_history()
    if not _all_agents:
        st.info("No saved chat history yet — start a conversation first.")
        return

    # Default to the sidebar-active agent when it exists in the dropdown
    _default_idx = (_all_agents.index(st.session_state.agent_file)
                     if st.session_state.agent_file in _all_agents else 0)
    _ape_af = st.selectbox("Agent:", _all_agents, index=(_all_agents.index(_pe_wval("ape_agent", None)) if _pe_wval("ape_agent", None) in _all_agents else _default_idx), key=_pe_wkey("ape_agent"))

    _today = now_time.date()
    try:
        _def_from = _today.replace(year=_today.year - 1)
    except ValueError:
        _def_from = _today
    _pcol1, _pcol2 = st.columns(2)
    _ape_from = _pcol1.date_input("Period From:", value=_pe_wval("ape_from", _def_from), key=_pe_wkey("ape_from"))
    _ape_to   = _pcol2.date_input("Period To:",   value=_pe_wval("ape_to", _today), key=_pe_wkey("ape_to"))
    _ape_private = st.checkbox("Private Mode", value=_pe_wval("ape_private", True), key=_pe_wkey("ape_private"),
                               help="Same as the chat's Private Mode: leave out the knowledge chunks flagged private (vector Knowledge / Book). Graph and PageIndex have no private flag and stay.")

    # --- Scan + cache -----------------------------------------------------
    _cache_key = f"_ape_cache_{_ape_af}_{_ape_from}_{_ape_to}"
    if st.button("Run analysis", key="ape_run", type="primary"):
        with st.spinner("Scanning sessions..."):
            _turns = ape.scan_agent_turns(
                _ape_af, period_from=_ape_from.isoformat(),
                period_to=_ape_to.isoformat())
        st.session_state[_cache_key] = _turns

    _turns = st.session_state.get(_cache_key)
    if _turns is None:
        st.caption("Pick an agent and period, then press \"Run analysis\".")
        return
    if not _turns:
        st.info(f"No turns for {_ape_af} in {_ape_from} – {_ape_to}.")
        return

    dmper.arm(f"Performance Explorer — Knowledge map: {_ape_af}", f"Period {_ape_from} – {_ape_to}")
    _tab_overview, _tab_kb = st.tabs(["Overview", "Knowledge / Book Utilization"])

    # =================================================================
    # Tab 1 — Overview
    # =================================================================
    with _tab_overview:
        _ov = ape.overview_stats(_turns)
        _kc = st.columns(5)
        _kc[0].metric("Sessions", _ov["sessions"])
        _kc[1].metric("Turns", _ov["turns"])
        _kc[2].metric("Users", _ov["users"])
        _kc[3].metric("Total chars", f"{_ov['total_chars']:,}")
        _kc[4].metric("Avg turns / session", _ov["avg_turns_per_session"])
        st.caption(f"Period (data): **{_ov['first_ts']} – {_ov['last_ts']}**")

        if _ov["monthly"]:
            st.markdown("#### Monthly activity (turns)")
            _months = list(_ov["monthly"].keys())
            _counts = list(_ov["monthly"].values())
            _fig, _ax = plt.subplots(figsize=(10, 3.2))
            _ax.bar(_months, _counts, color="#4A90D9", alpha=0.85)
            _ax.set_xticklabels(_months, rotation=45, ha="right", fontsize=9)
            _ax.grid(True, alpha=0.3)
            plt.tight_layout()
            st.pyplot(_fig); plt.close(_fig)

        if _ov["user_top"]:
            st.markdown("#### Top users (by turn count)")
            st.dataframe(
                pd.DataFrame(_ov["user_top"], columns=["user_id", "turns"]),
                hide_index=True, use_container_width=True, height=320,
            )

    # =================================================================
    # Tab 2 — Knowledge / Book Utilization
    # =================================================================
    with _tab_kb:
        _agg = ape.aggregate_chunk_refs(_turns)
        if _ape_private and _agg:
            _agg, _priv_n, _priv_missing = ape.exclude_private(_agg)
            st.caption(f"Private Mode left out {_priv_n:,} private chunks." if _priv_n else
                       "Private Mode is on (no private chunk was referenced).")
            if _priv_missing:
                st.caption("Could not check (collection no longer there): " + ", ".join(_priv_missing[:5]))
        if not _agg:
            st.info("No RAG references were captured in these turns.")
            return

        # Per-RAG summary table
        _summary_rows = []
        for _rag, _rag_agg in _agg.items():
            _s = ape.rag_summary(_rag_agg)
            _summary_rows.append({
                "RAG_NAME":       _rag,
                "Unique chunks":  _s["unique_chunks"],
                "Total refs":     _s["total_refs"],
                "Σ utility":      _s["utility_sum"],
                "Max utility":    _s["utility_max"],
            })
        _summary_df = pd.DataFrame(_summary_rows).sort_values(
            "Total refs", ascending=False)
        st.markdown("**Per-RAG summary (period-cumulative)**")
        st.dataframe(_summary_df, hide_index=True, use_container_width=True)

        # Value + size controls. Value picks which metric drives color (sign)
        # and dot size (|value|). Uniform-size disables the |value| scaling.
        _sc1, _sc2, _sc3 = st.columns(3)
        _ape_dim = _sc1.radio("Dimension reduction:", ["PCA", "t-SNE"],
                                index=0, horizontal=True, key="ape_dim")
        _ape_size_mode = _sc2.radio(
            "Value:",
            ["count", "Σ similarity_Q", "Σ similarity_A", "Σ utility"],
            index=0, horizontal=True, key="ape_dot_size",
            help="Color follows sign (blue +, red −, gray 0). "
                 "Dot size follows |value| unless Uniform size is on.",
        )
        _ape_uniform_size = _sc3.checkbox(
            "Uniform size", value=False, key="ape_uniform_size",
            help="OFF: dot size scales with |value|.  ON: every referenced dot is the same size.",
        )
        _ape_tsne_perp = 30
        if _ape_dim == "t-SNE":
            _ape_tsne_perp = int(st.number_input(
                "Perplexity:", value=30, step=1, min_value=2,
                key="ape_tsne_perp"))

        # Per-RAG scatter: for Vector RAGs we fetch the entire Chroma
        # collection as background, color referenced chunks by their
        # dominant QUERY_SEQ × QUERY_MODE, size by chosen mode.
        try:
            _agent_data = dmu.read_json_file(_ape_af, agent_folder_path) or {}
        except Exception:
            _agent_data = {}
        _rag_to_def = {k.get("RAG_NAME"): (k, "KNOWLEDGE")
                        for k in (_agent_data.get("KNOWLEDGE") or [])}
        for _b in (_agent_data.get("BOOK") or []):
            _rag_to_def[_b.get("RAG_NAME")] = (_b, "BOOK")

        for _rag, _rag_agg in _agg.items():
            _def, _origin = _rag_to_def.get(_rag, (None, "?"))
            with st.expander(f"### {_rag} ({_origin})", expanded=False):
                _retr = (_def or {}).get("RETRIEVER", "Vector") if _def else "?"
                st.caption(f"RETRIEVER: **{_retr}**  /  DBs: {', '.join(_rag_agg.keys())}")

                if _retr == "Vector" and _def:
                    _render_ape_vector_scatter(
                        _def, _rag, _rag_agg,
                        dim=_ape_dim, perp=_ape_tsne_perp,
                        size_mode=_ape_size_mode,
                        uniform=_ape_uniform_size,
                        exclude_private=_ape_private,
                    )
                elif _retr == "PageIndex" and _def:
                    _render_ape_pageindex_tree(_def, _rag, _rag_agg)
                else:
                    st.caption("(Scatter unavailable — fallback to ranking only)")

                st.markdown("**Top chunks by ref_count**")
                _rank_count = ape.rank_chunks(_rag_agg, by="ref_count", top_n=10)
                st.dataframe(pd.DataFrame(_rank_count), hide_index=True,
                              use_container_width=True)
                st.markdown("**Top chunks by Σ knowledge_utility**")
                _rank_util = ape.rank_chunks(_rag_agg, by="knowledge_utility_sum",
                                              top_n=10)
                st.dataframe(pd.DataFrame(_rank_util), hide_index=True,
                              use_container_width=True)


def _ape_value_for_mode(slot, mode):
    """Raw signed value of the chosen metric — drives both color and size."""
    if mode == "Σ similarity_Q":
        return slot.get("similarity_Q_sum", 0.0)
    if mode == "Σ similarity_A":
        return slot.get("similarity_A_sum", 0.0)
    if mode == "Σ utility":
        return slot.get("knowledge_utility_sum", 0.0)
    # "count"
    return slot.get("ref_count", 0)


def _ape_color_for_value(value):
    """Blue (+) / red (−) / gray (0) — sign of the chosen metric only."""
    if value > 0:
        return "#1565C0"
    if value < 0:
        return "#C62828"
    return "#9E9E9E"


# Per-metric absolute-value caps, calibrated against production-scale data
# (one chunk's lifetime totals on agent_01DigitalMATSUMOTO: count≈500,
# Σ sim_Q≈200, Σ sim_A≈200, Σ utility≈|50|). Anything beyond caps to max.
_APE_ABS_CAP = {
    "count":          30.0,
    "Σ similarity_Q": 10.0,
    "Σ similarity_A": 10.0,
    "Σ utility":      5.0,
}
_APE_UNIFORM_SIZE = 110


def _ape_size_for_value(value, mode, uniform=False):
    """Pixel-area driven by |value| / metric cap, clamped to 40–260 px.
    When uniform=True, return a constant so every referenced dot is identical."""
    if uniform:
        return _APE_UNIFORM_SIZE
    cap = _APE_ABS_CAP.get(mode, 30.0)
    return 40 + 220 * min(abs(value) / cap, 1.0)


def _render_ape_vector_scatter(rag_def, rag_name, rag_agg, dim, perp, size_mode, uniform=False,
                               exclude_private=False):
    """Vector RAG scatter. Background = every chunk in every backing Chroma
    collection (gray). Foreground = chunks referenced this period, colored
    by the SIGN of the selected metric (blue+, red−, gray 0) and sized by
    its absolute value (or uniform if the user opted in)."""
    import matplotlib.pyplot as plt
    import ast

    _db_client = dmc.get_chroma_client()
    _all_rows = []
    for _data in rag_def.get("DATA", []):
        if _data.get("DATA_TYPE") != "DB":
            continue
        _col_name = _data["DATA_NAME"]
        try:
            _col = _db_client.get_collection(_col_name)
            _resp = _col.get(include=["metadatas", "embeddings"])
        except Exception:
            st.caption(f"(skipped {_col_name}: collection not found)")
            continue
        _ids = _resp["ids"]; _metas = _resp["metadatas"]; _embeds = _resp["embeddings"]
        for _i, _id in enumerate(_ids):
            _meta = _metas[_i] or {}
            if exclude_private and _meta.get("private") is True:
                continue
            _vec_str = _meta.get("vector_data_value_text", "")
            try:
                _vec = ast.literal_eval(_vec_str) if isinstance(_vec_str, str) else _vec_str
            except Exception:
                continue
            _all_rows.append({
                "id":         str(_id),
                "db":         _col_name,
                "title":      _meta.get("title", ""),
                "category":   _meta.get("category", ""),
                "vector_data_value_text": _vec,
            })
    if not _all_rows:
        st.caption("(no Chroma rows to plot)")
        return

    _df_in = pd.DataFrame(_all_rows)
    try:
        _df_red, _info = dmva.reduce_dimensions(
            _df_in, method=dim,
            params={"perplexity": perp} if dim == "t-SNE" else {})
    except Exception as _e:
        st.warning(f"Dimension reduction failed: {_e}")
        return

    _x = _df_red["X1"].values
    _y = _df_red["X2"].values
    _ids_red = _df_red["id"].astype(str).tolist()
    _dbs_red = _df_red["db"].astype(str).tolist() if "db" in _df_red.columns else [""] * len(_ids_red)

    _fig, _ax = plt.subplots(figsize=(9, 5.8))
    _ax.scatter(_x, _y, color=(0.55, 0.55, 0.55, 0.55), s=18,
                 edgecolors="white", linewidths=0.4, label="all chunks")

    _pos_n = _neg_n = _zero_n = 0
    for _i, (_id, _db) in enumerate(zip(_ids_red, _dbs_red)):
        _slot = (rag_agg.get(_db) or {}).get(_id)
        if not _slot:
            continue
        _val = _ape_value_for_mode(_slot, size_mode)
        _color = _ape_color_for_value(_val)
        _size = _ape_size_for_value(_val, size_mode, uniform=uniform)
        if _val > 0: _pos_n += 1
        elif _val < 0: _neg_n += 1
        else: _zero_n += 1
        _ax.scatter(_x[_i], _y[_i], color=_color, s=_size,
                     edgecolors="black", linewidths=0.6, zorder=3)

    _size_label = "uniform" if uniform else f"|{size_mode}|"
    _ax.set_title(f"{rag_name} — {dim}  /  value = {size_mode}  /  size = {_size_label}")
    # Three-bin legend by sign (independent of query type).
    from matplotlib.lines import Line2D as _L2D
    _legend = [
        _L2D([0], [0], marker="o", linestyle="None", markerfacecolor="#1565C0",
             markeredgecolor="black", markersize=8, label=f"positive ({_pos_n})"),
        _L2D([0], [0], marker="o", linestyle="None", markerfacecolor="#C62828",
             markeredgecolor="black", markersize=8, label=f"negative ({_neg_n})"),
        _L2D([0], [0], marker="o", linestyle="None", markerfacecolor="#9E9E9E",
             markeredgecolor="black", markersize=8, label=f"zero ({_zero_n})"),
    ]
    _ax.legend(handles=_legend, loc="best", fontsize=8)
    _ax.grid(True, alpha=0.3)
    plt.tight_layout()
    st.pyplot(_fig); plt.close(_fig)


def _render_ape_pageindex_tree(rag_def, rag_name, rag_agg, return_png=False, draw=True):
    """PageIndex Page Tree — same shape as Knowledge Explorer's PageIndex
    view. Pages grouped under their category, referenced ones rendered in
    blue with `(N refs)` next to the title; unreferenced pages stay muted."""
    import matplotlib.pyplot as plt

    _all_pages = []
    for _data in rag_def.get("DATA", []):
        if _data.get("DATA_TYPE") != "PAGE_INDEX":
            continue
        _idx_path = os.path.join("user/common/rag/pages",
                                   _data["DATA_NAME"], "_index.json")
        try:
            _idx = json.load(open(_idx_path, encoding="utf-8"))
        except Exception:
            continue
        for _p in (_idx.get("PAGES") or []):
            _all_pages.append(_p)
    if not _all_pages:
        st.caption("(no PageIndex pages to plot)")
        return None

    # Group by category preserving the order they first appear
    _categories: dict = {}
    for _p in _all_pages:
        cat = _p.get("category", "Uncategorized")
        _categories.setdefault(cat, []).append(_p)

    _ref_dict = rag_agg.get("PageIndex") or {}
    _ref_total = sum(slot["ref_count"] for slot in _ref_dict.values())

    _total_rows = len(_all_pages) + len(_categories)
    _fig, _ax = plt.subplots(figsize=(12, max(4, _total_rows * 0.32)))
    _ax.set_xlim(-0.5, 12)
    _ax.set_ylim(-0.5, _total_rows)
    _ax.axis("off")
    _ax.set_title(
        f"PageIndex: {rag_name}  "
        f"({len(_all_pages)} pages / {len(_ref_dict)} referenced / "
        f"{_ref_total} total refs)",
        fontsize=12, fontweight="bold",
    )

    y_pos = _total_rows - 1
    for cat, pages in _categories.items():
        _ax.text(0.2, y_pos, f"[{cat}]", fontsize=10, fontweight="bold",
                  va="center", fontfamily="IPAexGothic")
        y_pos -= 1
        for p in pages:
            pid = str(p.get("id", ""))
            title = p.get("title", "")
            slot = _ref_dict.get(pid)
            if slot and slot["ref_count"] > 0:
                color = "#1565C0"; weight = "bold"; marker = ">>>"
                suffix = f"  ({slot['ref_count']} refs)"
            else:
                color = "#888888"; weight = "normal"; marker = " - "
                suffix = ""
            _ax.text(1.0, y_pos, f"{marker} [{pid}] {title}{suffix}",
                      fontsize=9, va="center", color=color,
                      fontweight=weight, fontfamily="IPAexGothic")
            y_pos -= 1
    plt.tight_layout()
    if draw:
        st.pyplot(_fig)
    # The tree is drawn live rather than saved, so the HTML export asks for
    # the same figure as bytes instead of re-deriving the layout.
    _png = None
    if return_png:
        import io as _io
        _buf = _io.BytesIO()
        _fig.savefig(_buf, format="png", dpi=130, bbox_inches="tight")
        _png = _buf.getvalue()
    plt.close(_fig)
    return _png



### Evaluation screen ###
_EVAL_ANALYTICS_BASE = "user/common/analytics/evaluation/"


def _save_eval_session(plugin_folder: str, display_name: str,
                        input_path: str, state: dict) -> str:
    """Persist one Evaluation run to disk so the sidebar can offer it as a
    saved report (mirrors Knowledge Explorer's `_save_analysis_session`).

    Layout under `_EVAL_ANALYTICS_BASE`:
        eval<ts>/
            meta.json     — plugin_folder, display_name, timestamps
            input.xlsx    — copy of the uploaded input (best-effort)
            report.md     — the generated Markdown report
            state.pkl     — pickled dict of (result, llm, report, input)
    """
    import pickle, shutil
    _ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    _folder = os.path.join(_EVAL_ANALYTICS_BASE, f"eval{_ts}")
    os.makedirs(_folder, exist_ok=True)
    _meta = {
        "plugin_folder": plugin_folder,
        "display_name":  display_name,
        "input_filename": Path(input_path).name if input_path else "",
        "timestamp":  _ts,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    dmu.save_json_file(_meta, os.path.join(_folder, "meta.json"))
    if input_path and os.path.exists(input_path):
        try:
            shutil.copy2(input_path, os.path.join(_folder, "input.xlsx"))
        except Exception:
            pass
    if state.get("report"):
        try:
            dmu.save_text_file(state["report"], os.path.join(_folder, "report.md"))
        except Exception:
            pass
    try:
        with open(os.path.join(_folder, "state.pkl"), "wb") as f:
            pickle.dump(state, f)
    except Exception:
        pass
    return _folder


def _load_eval_session(folder_path: str):
    """Read `meta.json` + `state.pkl`. Returns (meta, state) or (None, None)."""
    import pickle
    _meta_path = os.path.join(folder_path, "meta.json")
    if not os.path.exists(_meta_path):
        return None, None
    _meta = dmu.read_json_file(_meta_path)
    _state: dict = {}
    _pkl_path = os.path.join(folder_path, "state.pkl")
    if os.path.exists(_pkl_path):
        try:
            with open(_pkl_path, "rb") as f:
                _state = pickle.load(f)
        except Exception:
            _state = {}
    return _meta, _state


def _evaluation_screen():
    """Sidebar → Evaluation. Picks a plugin under user/common/evaluation/,
    uploads input (Excel), runs the plugin's analysis, renders the result,
    optionally asks a chosen agent to evaluate it, and exports a Markdown
    report. Adding a new evaluation is a matter of dropping a new
    `<name>/main.py` under the evaluation folder."""
    import DigiM_Evaluation as de

    _plugins = de.list_evaluations()
    if not _plugins:
        st.subheader("Evaluation")
        st.info(
            "No evaluation plugins found. Add a plugin under "
            "`user/common/evaluation/<name>/main.py`."
        )
        return

    # --- Handle load request from the sidebar picker --------------------
    # Must run BEFORE the plugin selectbox is instantiated so we can
    # pre-set its session_state (Streamlit locks widget state after first
    # instantiation in a given script run).
    _load_folder = st.session_state.pop("_eval_load_folder", None)
    if _load_folder:
        _loaded_meta, _loaded_state = _load_eval_session(_load_folder)
        if _loaded_meta:
            _lp_folder = _loaded_meta.get("plugin_folder", "")
            for _p_meta in _plugins:
                if _p_meta["folder"] == _lp_folder:
                    st.session_state["eval_plugin_sel"] = (
                        f"{_p_meta['display_name']} ({_p_meta['folder']})"
                    )
                    _pfx = f"_eval_{_lp_folder}"
                    for _k, _v in (_loaded_state or {}).items():
                        # Special-case: `selected_categories` restores the
                        # checkbox row, not a state suffix under _pfx.
                        if _k == "selected_categories":
                            _sel = _v or []
                            if _sel:
                                _cat_cb_pfx = f"eval_cat_cb_{_lp_folder}_"
                                # Turn every checkbox off first (to reflect
                                # exactly what was saved), then flip on the
                                # ones in the saved list.
                                _all_cats = []
                                try:
                                    _all_cats = list(_p_meta["plugin"].list_categories())
                                except Exception:
                                    pass
                                for _c in _all_cats:
                                    st.session_state[_cat_cb_pfx + _c] = (_c in _sel)
                            continue
                        st.session_state[_pfx + "_" + _k] = _v
                    # If original input path is stale, fall back to the copy
                    # saved under the analytics folder.
                    _saved_input = os.path.join(_load_folder, "input.xlsx")
                    if os.path.exists(_saved_input) and not (
                        st.session_state.get(_pfx + "_input")
                        and os.path.exists(st.session_state[_pfx + "_input"])
                    ):
                        st.session_state[_pfx + "_input"] = _saved_input
                    st.session_state["_eval_loaded_banner"] = (
                        f"Loaded saved report: "
                        f"{_loaded_meta.get('created_at', '')} — "
                        f"{_loaded_meta.get('display_name', '')} — "
                        f"{_loaded_meta.get('input_filename', '')}"
                    )
                    break

    st.subheader("Evaluation")

    _banner = st.session_state.pop("_eval_loaded_banner", None)
    if _banner:
        st.info(_banner)

    _opt_labels = [f"{p['display_name']} ({p['folder']})" for p in _plugins]
    _sel = st.selectbox("Evaluation:", _opt_labels, key="eval_plugin_sel")
    _sel_idx = _opt_labels.index(_sel)
    _meta = _plugins[_sel_idx]
    _plugin = _meta["plugin"]

    if _meta.get("description"):
        st.caption(_meta["description"])
    try:
        _sample = _plugin.sample_path() if hasattr(_plugin, "sample_path") else None
        if _sample:
            _sample_p = Path(_sample)
            _sc1, _sc2 = st.columns([3, 1])
            # Show only the filename (not the absolute path) — the full server
            # path is sensitive and shouldn't leak into the UI.
            _sc1.caption(f"📎 Sample input: `{_sample_p.name}`")
            if _sample_p.exists() and _sample_p.is_file():
                try:
                    # `read_bytes()` gives a byte-for-byte copy of the source
                    # xlsx (verified: SHA256 identical). No pandas / openpyxl
                    # round-trip, so column widths / fills / fonts / freeze
                    # panes / merged cells / formulas / non-touched sheets
                    # are all preserved in the downloaded file.
                    _sc2.download_button(
                        "Download template (.xlsx)",
                        data=_sample_p.read_bytes(),
                        file_name=_sample_p.name,
                        mime=("application/vnd.openxmlformats-officedocument."
                               "spreadsheetml.sheet"),
                        key=f"eval_sample_dl_{_meta['folder']}",
                    )
                except Exception:
                    pass
    except Exception:
        pass

    _state_pfx = f"_eval_{_meta['folder']}"

    # ---------- A plugin's own tools before the upload (e.g. making its test set) ----------
    if hasattr(_plugin, "render_tools"):
        try:
            _plugin.render_tools(dict(st.session_state.web_service), dict(st.session_state.web_user))
        except Exception as _e_tools:
            st.error(f"{_meta['display_name']}: {_e_tools}")

    # ---------- Upload ----------
    _uploader_key = f"eval_upload_{_meta['folder']}_{st.session_state.get(_state_pfx + '_upload_counter', 0)}"
    _uploaded = st.file_uploader(
        "Upload input (.xlsx)", type=["xlsx"], key=_uploader_key,
        label_visibility="collapsed",
    )
    if _uploaded is not None:
        _ts_in = datetime.now().strftime("%Y%m%d_%H%M%S")
        _saved = Path(temp_folder_path) / f"eval_{_meta['folder']}_{_ts_in}_{_uploaded.name}"
        _saved.write_bytes(_uploaded.getbuffer())
        st.session_state[_state_pfx + "_input"] = str(_saved)
        st.session_state[_state_pfx + "_upload_counter"] = (
            st.session_state.get(_state_pfx + "_upload_counter", 0) + 1
        )
        st.session_state.pop(_state_pfx + "_result", None)
        st.session_state.pop(_state_pfx + "_llm", None)
        st.session_state.pop(_state_pfx + "_report", None)
        st.rerun()

    _input_path = st.session_state.get(_state_pfx + "_input")
    if _input_path:
        st.caption(f"Loaded: `{Path(_input_path).name}`")

    # ---------- Category checkbox filter (before Run analysis) ----------
    # Plugins that declare `list_categories()` get a pre-run checklist so the
    # operator can narrow the analysis (and downstream render / report / save)
    # to just the categories they care about. Default: all checked.
    _plugin_cats = None
    if hasattr(_plugin, "list_categories"):
        try:
            _plugin_cats = list(_plugin.list_categories())
        except Exception:
            _plugin_cats = None
    _cat_cb_prefix = f"eval_cat_cb_{_meta['folder']}_"
    if _plugin_cats:
        st.markdown("**Target categories (choose before Run analysis, multi-select):**")
        _cb_cols = st.columns(min(len(_plugin_cats), 7))
        for _i, _c in enumerate(_plugin_cats):
            _cb_key = _cat_cb_prefix + _c
            if _cb_key not in st.session_state:
                st.session_state[_cb_key] = True   # default: all checked
            _cb_cols[_i % len(_cb_cols)].checkbox(_c, key=_cb_key)
    _selected_cats = ([c for c in (_plugin_cats or [])
                          if st.session_state.get(_cat_cb_prefix + c, True)]
                       if _plugin_cats else None)

    # ---------- Dedicated evaluation agent (fixed, not user-selectable) ----
    # Reproducibility over flexibility: the plugin declares which agent to
    # use so the same input always routes to the same model. Both Run
    # analysis (per-category LLM structured extraction via `llm_augment`)
    # and the LLM Evaluation button below read this via session_state.
    if hasattr(_plugin, "default_agent"):
        _eval_agent_pre = _plugin.default_agent()
    else:
        # Backward compat: plugin didn't declare a dedicated agent — fall
        # back to the first registered agent (or None if there are none).
        _agent_files_pre = [a["FILE"] for a in st.session_state.agents]
        _eval_agent_pre = _agent_files_pre[0] if _agent_files_pre else None
    if _eval_agent_pre:
        # Pin into session_state so the LLM Evaluation section can read it.
        st.session_state[f"eval_llm_agent_{_meta['folder']}"] = _eval_agent_pre
        st.caption(
            f"🔒 Evaluation agent: `{_eval_agent_pre}` "
            "(fixed to the dedicated agent — locked for reproducibility)"
        )

    _bc1, _bc2 = st.columns([1, 3])
    _run_disabled = (not bool(_input_path)
                      or bool(st.session_state._bg_task)
                      or (_plugin_cats is not None and not _selected_cats))
    if _bc1.button("Run analysis", key="eval_run", type="primary",
                    disabled=_run_disabled):
        with st.spinner("Running…"):
            try:
                _res = _plugin.run(_input_path)
                st.session_state[_state_pfx + "_result"] = _res
                st.session_state.pop(_state_pfx + "_llm", None)
                st.session_state.pop(_state_pfx + "_report", None)
                # Auto-fire per-category LLM structured analysis (personality-
                # formation rubric / goal structure) so the operator does not need to
                # click per-category buttons. Skipped when no agent is
                # selected or the plugin doesn't expose the hook.
                if _eval_agent_pre and hasattr(_plugin, "llm_augment"):
                    try:
                        _aug = _plugin.llm_augment(
                            _res, _eval_agent_pre,
                            dict(st.session_state.web_service),
                            dict(st.session_state.web_user),
                            categories=_selected_cats,
                        ) or {}
                        # Per-category errors are surfaced via the special
                        # `_llm_augment_errors` slot (see llm_augment docs).
                        _aug_errs = _aug.pop("_llm_augment_errors", None)
                        for _k, _v in _aug.items():
                            st.session_state[_k] = _v
                        if _aug_errs:
                            for _cat_err, _msg_err in _aug_errs.items():
                                st.error(
f"LLM structured analysis ({_cat_err}) failed: {_msg_err}"
                                )
                    except Exception as _e_aug:
                        # Non-fatal — the render layer falls back to a
                        # "not yet analyzed" placeholder when no cache.
                        st.warning(f"LLM structured analysis skipped: {_e_aug}")
            except Exception as _e:
                st.error(f"Analysis failed: {_e}")
        st.rerun()
    if _plugin_cats is not None and not _selected_cats:
        _bc2.warning("Select at least one category.")

    _result = st.session_state.get(_state_pfx + "_result")
    if not _result:
        st.caption("Upload an input file and press *Run analysis*.")
        return

    # Filter category_order to the user's checkbox selection. The filter is
    # applied lazily at render time so toggling a checkbox doesn't require
    # re-running the plugin. `_view_result` is a shallow copy — the original
    # is preserved in session_state so unchecked categories can come back
    # instantly on the next toggle.
    if _selected_cats is not None:
        _view_result = dict(_result)
        _view_result["category_order"] = [
            c for c in _result.get("category_order", []) if c in _selected_cats
        ]
    else:
        _view_result = _result

    # ---------- Render plugin output ----------
    st.markdown("---")
    try:
        _plugin.render(_view_result)
    except Exception as _e:
        st.error(f"Render failed: {_e}")

    # ---------- LLM evaluation ----------
    st.markdown("---")
    st.subheader("LLM Evaluation")
    # LLM Evaluation is the aggregate overview commentary — unlike Run
    # analysis's structured extractions (which need a fixed dedicated agent
    # for scoring reproducibility), the commentary here benefits from
    # letting the operator swap in a stronger writer model on demand.
    # Default falls back to the plugin's dedicated agent.
    _agent_files_llm = [a["FILE"] for a in st.session_state.agents]
    if _agent_files_llm:
        _default_llm_agent = _eval_agent_pre if _eval_agent_pre in _agent_files_llm \
                              else _agent_files_llm[0]
        _sel_key = f"eval_llm_writer_agent_{_meta['folder']}"
        _eval_agent = st.selectbox(
            "Agent for commentary:",
            _agent_files_llm,
            index=_agent_files_llm.index(_default_llm_agent),
            key=_sel_key,
            help=(
                "LLM Evaluation selects the separate agent used to generate the summary comment."
                "The Run analysis (structured scoring) above continues to use "
                f"`{_eval_agent_pre or '(none)'}` (pinned)."
            ),
        )
        # Free-form question box. When left empty the button falls back to
        # the default strengths/weaknesses commentary. When filled, the LLM
        # answers the question grounded in the analysis report.
        _q_key = f"eval_llm_question_{_meta['folder']}"
        _user_question = st.text_area(
            "Question (optional)",
            key=_q_key,
            height=90,
            placeholder=(
                "Enter anything you want to ask about the analysis result.\n"
                "Example: 'Which axis diverges most between Answer(AI) and Ground Truth,"
                "and what likely causes it?'\n"
                "When empty, produces the default review: overall score / strengths / weaknesses / suggestions."
            ),
            help=(
                "Passes the analysis result (report_md) to the LLM as context and "
                "returns the answer to this question as Markdown."
            ),
        )
        _btn_label = ("Answer this question"
                       if (_user_question or "").strip()
                       else "Evaluate with LLM (default review)")
        _le_c1, _le_c2 = st.columns([1, 3])
        if _le_c1.button(_btn_label, key="eval_llm_run",
                          disabled=bool(st.session_state._bg_task)):
            with st.spinner("Asking agent…"):
                try:
                    # Pass the filtered view so the LLM commentary reflects
                    # only the selected categories (matches what the operator
                    # sees on screen).
                    _txt, _model = de.llm_evaluate(
                        _plugin, _view_result, _eval_agent,
                        dict(st.session_state.web_service),
                        dict(st.session_state.web_user),
                        user_question=(_user_question or "").strip(),
                    )
                    st.session_state[_state_pfx + "_llm"] = {
                        "text":     _txt, "model": _model,
                        "agent":    _eval_agent,
                        "question": (_user_question or "").strip(),
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                except Exception as _e:
                    st.error(f"LLM evaluation failed: {_e}")
            st.rerun()

        _llm = st.session_state.get(_state_pfx + "_llm")
        if _llm:
            _q_shown = _llm.get("question") or ""
            _mode = "Q&A" if _q_shown else "Default review"
            st.caption(
                f"Mode: `{_mode}`  /  Agent: `{_llm['agent']}`  /  "
                f"Model: `{_llm['model']}`  /  Generated: {_llm['timestamp']}"
            )
            if _q_shown:
                with st.expander("📝 Submitted question", expanded=False):
                    st.markdown(_q_shown)
            st.markdown(_llm.get("text", ""))
    else:
        st.caption("No agents available.")

    # ---------- Generate Report ----------
    st.markdown("---")
    st.subheader("Generate Report")
    _bcr1, _bcr2 = st.columns([1, 3])
    if _bcr1.button("Generate Report", key="eval_gen_report"):
        try:
            # Report reflects the current checkbox selection so downloads /
            # saved sessions capture what the operator was looking at.
            _md = _plugin.report_md(_view_result)
            _llm = st.session_state.get(_state_pfx + "_llm")
            if _llm and _llm.get("text"):
                _md += (f"\n\n---\n\n## LLM Evaluation\n\n"
                          f"- Agent: `{_llm['agent']}`\n"
                          f"- Model: `{_llm['model']}`\n"
                          f"- Generated: {_llm['timestamp']}\n\n"
                          f"{_llm['text']}\n")
            st.session_state[_state_pfx + "_report"] = _md
            # Persist to disk so the sidebar can offer this run as a saved
            # report (parity with Knowledge Explorer / User Memory Explorer).
            try:
                _saved_folder = _save_eval_session(
                    _meta["folder"], _meta["display_name"], _input_path,
                    {
                        # Save the filtered view — the categories checked at
                        # save time are what the reloaded report shows.
                        "result":            _view_result,
                        "selected_categories": _selected_cats,
                        "llm":               _llm,
                        "report":            _md,
                        "input":             _input_path,
                    },
                )
                # Show just the folder name (basename) — the full server path
                # is sensitive and shouldn't leak into the UI.
                _bcr2.success(
                    f"Generated report and saved the session: "
                    f"{Path(_saved_folder).name}"
                )
            except Exception as _e_save:
                _bcr2.warning(f"Report generated but save failed: {_e_save}")
        except Exception as _e:
            st.error(f"Report generation failed: {_e}")
    _report_md = st.session_state.get(_state_pfx + "_report")
    if _report_md:
        _ts_dl = datetime.now().strftime("%Y%m%d_%H%M%S")
        st.download_button(
            "Download (.md)", data=_report_md.encode("utf-8"),
            file_name=f"Evaluation_{_meta['folder']}_{_ts_dl}.md",
            mime="text/markdown", key=f"eval_dl_{_meta['folder']}",
        )
        with st.expander("Preview", expanded=False):
            st.markdown(_report_md)



### Support Agent Test screen ###
def _support_agent_test():
    """Support-Agent evaluation (the legacy sidebar Support Eval, moved to the main view)."""
    st.subheader("Support Agent Test")

    _agent_file = st.session_state.get("agent_file", "")
    _eval_targets = {}
    if _agent_file:
        try:
            _eval_targets = dmse.get_support_targets(_agent_file)
        except Exception:
            pass

    st.caption(f"Target agent: {_agent_file or '(none selected)'}")
    if not _eval_targets:
        st.info("The selected agent has no support agent configured.")
        return

    _target_options = {v["label"]: k for k, v in _eval_targets.items()}
    _target_options["Both"] = "both"
    _selected_label = st.selectbox("Target", list(_target_options.keys()), key="eval_target_select")
    _selected_target = _target_options[_selected_label]

    _all_engines = []
    for k, v in _eval_targets.items():
        if _selected_target in ("both", k):
            _all_engines.extend(v["engines"])
    _all_engines = list(dict.fromkeys(_all_engines))
    _selected_engines = st.multiselect("Engines", _all_engines, default=_all_engines, key="eval_engines")

    _num_questions = st.number_input("Question count", min_value=1, max_value=20, value=3, key="eval_num_q")
    _default_questions = "What do you think about AI governance?\nWhat was a recent book you enjoyed?\nPlease introduce yourself"
    _questions_text = st.text_area("Questions (one per line)", value=_default_questions,
                                   height=120, key="eval_questions")
    _questions = [q.strip() for q in _questions_text.strip().split("\n") if q.strip()][:_num_questions]

    if st.button("Run evaluation", key="run_support_eval", disabled=bool(st.session_state._bg_task)):
        if not _selected_engines:
            st.warning("Please select engines")
        elif not _questions:
            st.warning("Please enter questions")
        else:
            _eval_af = _agent_file
            _eval_tgt = _selected_target
            _eval_eng = list(_selected_engines)
            _eval_qs = list(_questions)
            def _run_eval():
                _results, _summary, _excel = dmse.run_eval_for_ui(
                    _eval_af, _eval_tgt, _eval_eng, _eval_qs)
                st.session_state.eval_results_excel = _excel
                st.session_state.eval_summary = _summary
            _run_bg_task("eval", "Running support-agent evaluation", _run_eval)
            st.rerun()

    if st.session_state.eval_summary:
        st.dataframe(pd.DataFrame(st.session_state.eval_summary), hide_index=True)

    if st.session_state.eval_results_excel:
        st.download_button(
            label="Result Excel",
            data=st.session_state.eval_results_excel,
            file_name=f"support_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="download_eval_excel"
        )


### Streamlit screens ###
def main():
    _perf_marks.clear()
    _perf_mark("start")
    # Initialize the session state
    initialize_session_states()
    _perf_mark("init_state")

    # Run the login flow
    if login_enable_flg == "Y":
        ensure_login()

    # Sidebar setup
    with st.sidebar:
        st.title(web_title)

        # Show the logged-in user info
        if login_enable_flg == "Y":
            if "login_user" in st.session_state and st.session_state.login_user:
                lu = st.session_state.login_user
                st.markdown(f"User: {lu.get('Name', '')}")
                if st.button("Logout"):
                    _clear_auth_cookie(_get_cookie_manager())
                    # Clear all UI cache (session_state).
                    # When another user logs in, don't leave behind the previous user's
                    # session list, agent settings, permission flags, etc.
                    _preserved = {"_cookie_manager"}
                    for key in list(st.session_state.keys()):
                        if key in _preserved:
                            continue
                        del st.session_state[key]
                    st.session_state._just_logged_out = True
                    st.rerun()

        # Switch the main view
        _view_options = ["Chat"]
        if st.session_state.allowed_knowledge_explorer:
            _view_options.append("Knowledge Explorer")
        if st.session_state.allowed_user_memory_explorer:
            _view_options.append("User Memory Explorer")
        if st.session_state.allowed_agent_performance_explorer:
            _view_options.append("Performance Explorer")
        if st.session_state.allowed_evaluation:
            _view_options.append("Evaluation")
        if st.session_state.allowed_support_eval:
            _view_options.append("Support Agent Test")
        if st.session_state.allowed_scheduler:
            _view_options.append("Scheduler")
        if st.session_state.allowed_master_maintenance:
            _view_options.append("Master Maintenance")
        if st.session_state.allowed_agent_maintenance:
            _view_options.append("Agent Maintenance")
        if len(_view_options) > 1:
            _current = st.session_state.get("main_view", "Chat")
            _view_index = _view_options.index(_current) if _current in _view_options else 0
            st.session_state.main_view = st.radio("View:", _view_options, index=_view_index, horizontal=True, label_visibility="collapsed")
        else:
            st.session_state.main_view = "Chat"

        # Select the agent (JSON)
        if agent_id_selected := st.selectbox("Select Agent:", st.session_state.agent_list, index=st.session_state.agent_list_index):
            if st.session_state.agent_id != agent_id_selected:
                # Reset ORG / Persona selection when the agent changes
                st.session_state.selected_org = None
                st.session_state.selected_persona_ids = []
                # Personality Override widgets are seeded from the current
                # agent, so they must be dropped when the agent changes — but
                # only then. Clearing on every rerun would pop the toggle
                # before the expander re-renders it further down the sidebar,
                # making the override impossible to switch on at all.
                _reset_personality_override()
            st.session_state.agent_id = agent_id_selected
            st.session_state.agent_file = next((a2["FILE"] for a2 in st.session_state.agents if a2["AGENT"] == st.session_state.agent_id), None)
            st.session_state.agent_data = dmu.read_json_file(st.session_state.agent_file, agent_folder_path)
            st.session_state.engine_name = st.session_state.agent_data.get("ENGINE", {}).get("LLM", {}).get("DEFAULT", "")
            st.session_state.imagegen_engine_name = st.session_state.agent_data.get("ENGINE", {}).get("IMAGEGEN", {}).get("DEFAULT", "")
            _apply_agent_execution_defaults(st.session_state.agent_data)
            _apply_agent_thinking_defaults(st.session_state.agent_data)

        # ORG / Persona selection (only when the agent has ORG defined)
        _agent_orgs = st.session_state.agent_data.get("ORG") or []
        if isinstance(_agent_orgs, list) and _agent_orgs:
            def _format_org(org_dict):
                if not isinstance(org_dict, dict) or not org_dict:
                    return "(empty)"
                return ", ".join(f"{k}={v}" for k, v in org_dict.items())

            _org_labels = [_format_org(o) for o in _agent_orgs]
            _label_to_org = dict(zip(_org_labels, _agent_orgs))

            # If there's an existing selection, restore that index; otherwise pick the first
            _current_idx = 0
            if st.session_state.selected_org in _agent_orgs:
                _current_idx = _agent_orgs.index(st.session_state.selected_org)
            _selected_label = st.selectbox("ORG:", _org_labels, index=_current_idx, key="org_select")
            _selected_org = _label_to_org[_selected_label]
            if st.session_state.selected_org != _selected_org:
                st.session_state.selected_org = _selected_org
                # Filled once the ORG's personas are read below, so a failed read
                # does not use up the initial selection.
                st.session_state.selected_persona_ids = []
                st.session_state._persona_prefill = True

            # Fetch personas matching the ORG
            _persona_files = st.session_state.agent_data.get("PERSONA_FILES") or None
            _persona_source = st.session_state.agent_data.get("PERSONA_SOURCE")
            try:
                _candidate_personas = dap.find_personas_by_org(
                    _selected_org,
                    template_agent=st.session_state.agent_file,
                    persona_files=_persona_files,
                    source=_persona_source,
                )
            except Exception as _e:
                _candidate_personas = []
                st.warning(f"Failed to fetch personas: {_e}")

            if _candidate_personas:
                if st.session_state.pop("_persona_prefill", False):
                    st.session_state.selected_persona_ids = dap.initial_persona_ids(
                        st.session_state.agent_data, _candidate_personas)
                    st.session_state.pop("persona_select", None)
                _persona_labels = [f"{p['persona_id']}: {p['name']}" for p in _candidate_personas]
                _label_to_pid = {lbl: p["persona_id"] for lbl, p in zip(_persona_labels, _candidate_personas)}
                _pid_to_label = {p["persona_id"]: lbl for lbl, p in zip(_persona_labels, _candidate_personas)}
                _default_labels = [_pid_to_label[pid] for pid in st.session_state.selected_persona_ids if pid in _pid_to_label]
                _selected_labels = st.multiselect("Personas:", _persona_labels, default=_default_labels, key="persona_select")
                st.session_state.selected_persona_ids = [_label_to_pid[lbl] for lbl in _selected_labels]
                # The agent's EXECUTION_DEFAULTS.MAX_PERSONAS is applied to
                # max_personas on agent switch / session load, so it is the default here.
                st.session_state.personas_all = st.checkbox(
                    "Answer with all selected personas",
                    value=bool(st.session_state.get("personas_all", False)),
                    help=("On: every persona selected above answers, without the automatic pick, and Max Personas "
                          "is not used. Off: PersonaSelector picks up to Max Personas of them for the question."),
                )
                st.session_state.max_personas = st.number_input(
                    "Max Personas",
                    min_value=1, max_value=20,
                    value=int(st.session_state.get("max_personas", 3)),
                    step=1,
                    disabled=bool(st.session_state.personas_all),
                    help=("Upper bound on how many personas PersonaSelector picks from the ones selected above"
                          " in chain.PERSONAS=\"THINKING\" steps. Personas picked by hand above"
                          " all run in chain.PERSONAS=\"WEB_UI\" steps."),
                )
                _p_modes = {"INDEPENDENT": "Answer independently",
                            "SEE_OTHERS": "Answer after reading earlier answers",
                            "DISCUSSION": "Discuss in turn",
                            "FREE_TALK": "Talk freely (random order)"}
                _p_mode_now = st.session_state.get("personas_mode", "INDEPENDENT")
                st.session_state.personas_mode = st.selectbox(
                    "Persona mode:", list(_p_modes), format_func=_p_modes.get,
                    index=list(_p_modes).index(_p_mode_now) if _p_mode_now in _p_modes else 0,
                    help=("Answer independently: in parallel, none sees the others' answers. "
                          "Answer after reading earlier answers: one by one, each reading the answers already given. "
                          "Discuss in turn: in rounds, each responding to what has been said so far. "
                          "Talk freely: the next speaker is drawn at random each time, weighted by how close "
                          "they are to the theme; someone may speak often, or not at all. "
                          "A summary step reads every answer in all three."),
                )
                if st.session_state.personas_mode in ("DISCUSSION", "FREE_TALK"):
                    _dc1, _dc2 = st.columns(2)
                    if st.session_state.personas_mode == "DISCUSSION":
                        st.session_state.discussion_max_rounds = _dc1.number_input(
                            "Rounds", min_value=1, max_value=dme.DISCUSSION_MAX_ROUNDS_LIMIT, step=1,
                            value=int(st.session_state.get("discussion_max_rounds", 2)),
                            help="Each persona speaks once per round.")
                    else:
                        st.session_state.discussion_max_remarks = _dc1.number_input(
                            "Max remarks", min_value=2, max_value=dme.FREE_TALK_MAX_REMARKS_LIMIT, step=1,
                            value=int(st.session_state.get("discussion_max_remarks", 6)),
                            help="How many remarks the talk may have in all.")
                    st.session_state.discussion_max_tokens = _dc2.number_input(
                        "Token limit", min_value=0, max_value=200000, step=500,
                        value=int(st.session_state.get("discussion_max_tokens", 0)),
                        help=("For the whole discussion. When it is reached, the discussion ends before the "
                              "next speaker (no remark is cut off). 0 = no limit."))
                    if st.session_state.personas_mode == "FREE_TALK":
                        st.session_state.discussion_speaker_bias = st.slider(
                            "Speaker bias", min_value=0.0, max_value=dme.SPEAKER_BIAS_LIMIT, step=0.5,
                            value=float(st.session_state.get("discussion_speaker_bias", 1.0)),
                            help=("0: everyone about equally likely to speak. Higher: the personas closest to the "
                                  "theme speak more, and those far from it may not speak at all. Nobody speaks "
                                  "twice in a row, and someone named in the last remark is likely to answer."))
                    _rules_now = st.session_state.get("discussion_rules")
                    st.session_state.discussion_rules = st.text_area(
                        "Ground rules", height=150,
                        value=dme.DEFAULT_DISCUSSION_RULES if _rules_now is None else _rules_now,
                        help="Given to every speaker. Leave empty for no rules.")
                # Worded for both cases: up here the Thinking widgets still hold the
                # agent's default, not what was just switched in the chat.
                st.caption(f"{len(st.session_state.selected_persona_ids)} selected. With Thinking Mode and the "
                           "Personas target on, auto-select picks up to Max Personas of them; otherwise every "
                           "selected persona answers.")
            else:
                st.caption("No matching personas")
                st.session_state.selected_persona_ids = []

        _perf_mark("sb_head")
        side_col1, side_col2 = st.columns(2)

        # Issue a new session (specify the ID, refresh the session anew)
        if st.session_state.get("main_view") == "Knowledge Explorer":
            if side_col1.button("New Analysis", key="new_analysis_sidebar"):
                for _k in list(st.session_state.keys()):
                    if _k.startswith("_rag_"):
                        del st.session_state[_k]
                st.rerun()
        elif st.session_state.get("main_view") == "User Memory Explorer":
            if side_col1.button("Clear Dialogue", key="ume_clear_dialogue"):
                # Clear all analysis result state (Twin chats per-user, RWA
                # caches, KMeans clusters, cluster explanations, generated
                # report, etc.) — anything with the `_ume_` prefix. Selection
                # state (no underscore prefix: ume_deep_user, ume_cross_users)
                # is preserved so the user doesn't have to re-pick.
                for _k in list(st.session_state.keys()):
                    if str(_k).startswith("_ume_"):
                        del st.session_state[_k]
                st.rerun()
        else:
            if side_col1.button("New Chat", key="new_chat"):
                st.session_state.main_view = "Chat"
                session_id = dms.set_new_session_id()
                session_name = "New Chat"
                situation = {}
                situation["TIME"] = ""
                situation["SITUATION"] = ""
                refresh_session_states()
                refresh_session(session_id, session_name, situation, True)

        # Update the chat history
        if side_col2.button("Refresh List", key="refresh_session_list"):
            st.session_state.sidebar_message = ""
            refresh_session_list(st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)

        _perf_mark("sb_newchat")
        # Select the agent's engines
        engines_expander = st.expander("Engines")
        with engines_expander:
            # LLM engine selection
            _engine_list = dma.get_engine_list(st.session_state.agent_data, model_type="LLM")
            if _engine_list:
                _engine_index = _engine_list.index(st.session_state.engine_name) if st.session_state.engine_name in _engine_list else 0
                st.session_state.engine_name = st.selectbox("Select Engine(LLM):", _engine_list, index=_engine_index)

            # IMAGEGEN engine selection
            _imagegen_engine_list = dma.get_engine_list(st.session_state.agent_data, model_type="IMAGEGEN")
            if _imagegen_engine_list:
                _imagegen_index = _imagegen_engine_list.index(st.session_state.imagegen_engine_name) if st.session_state.imagegen_engine_name in _imagegen_engine_list else 0
                st.session_state.imagegen_engine_name = st.selectbox("Select Engine(IMAGEGEN):", _imagegen_engine_list, index=_imagegen_index)

        _perf_mark("sb_engines")
        # Session management
        sessions_expander = st.expander("Sessions")
        with sessions_expander:
            # Manage in-flight background jobs
            _running_jobs = djr.list_jobs(user_id=st.session_state.get("user_id")) if st.session_state.get("user_admin_flg") != "Y" else djr.list_jobs()
            st.markdown("**Background Jobs**")
            if not _running_jobs:
                st.caption("No jobs in flight")
            else:
                # Render one checkbox per job (stable per-job_id key) instead
                # of a multiselect whose options dict changes every 2s on the
                # sidebar auto-refresh — that was eating the user's selection.
                st.caption("Running Jobs")
                _selected_job_ids = []
                for j in _running_jobs:
                    _jid = j["job_id"]
                    _elapsed = (datetime.now() - j["start_time"]).total_seconds()
                    _sid = f" [{j['session_id']}]" if j.get("session_id") else ""
                    _label = (
                        f"{j['type']}{_sid} | {j['message']} ({int(_elapsed)}s)"
                        f"{' [cancelling]' if j['cancel_requested'] else ''}"
                    )
                    _ck_key = f"bg_job_sel__{_jid}"
                    if st.checkbox(_label, key=_ck_key):
                        _selected_job_ids.append(_jid)
                if st.button("Cancel Selected Jobs", key="cancel_bg_jobs"):
                    _cancelled = 0
                    for _jid in _selected_job_ids:
                        if djr.cancel_job(_jid):
                            _cancelled += 1
                    # Clear the per-job checkbox state so the next render
                    # doesn't show stale ticks for jobs that have just been
                    # cancelled and swept from the registry.
                    for _jid in _selected_job_ids:
                        st.session_state.pop(f"bg_job_sel__{_jid}", None)
                    st.session_state.sidebar_message = f"Requested cancellation for {_cancelled} background job(s)"
                    st.rerun()
                # Force release — clears the bg-task flag file/state when the
                # in-process thread no longer exists (typical after a Streamlit
                # restart while a batch was running, which leaves a stale
                # /tmp/digim_bg_task_*.json behind and shows a phantom ⏳).
                # Last-resort below Cancel so it can't be hit accidentally.
                if st.button("Force release bg-task flag",
                              key="bg_force_release_sessions",
                              help="Clears the sidebar `⏳` indicator when the underlying job is no longer in the registry. Use this if Cancel does not work."):
                    st.session_state._bg_task = None
                    _clear_bg_task_status()
                    st.toast("Background task flag cleared.")
                    st.rerun()
            st.markdown("---")

            num_session_visible = st.number_input(label="Visible Sessions", value=5, step=1, format="%d")
            # Use *_visible variant so the list is already sorted by
            # last_update_date desc (newest first). Labels show session name
            # only via format_func while the multiselect value stays the
            # session id for stable identity (name duplicates would otherwise
            # collide).
            # Building this list walks every session folder (and loads the history
            # of any whose status.yaml lacks a field), so it is far too slow to
            # repeat on every rerun. Refresh it when it is missing or an action
            # below invalidated it.
            if st.session_state.get("session_inactive_list") is None:
                st.session_state.session_inactive_list = dms.get_session_list_inactive_visible(
                    st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)
            _inact_label_map = {
                item["id"]: (item.get("name") or item["id"])
                for item in st.session_state.session_inactive_list
            }
            st.session_state.session_inactive_list_selected = st.multiselect(
                "Activate Sessions",
                list(_inact_label_map.keys()),
                format_func=lambda _sid: _inact_label_map.get(_sid, _sid),
            )
            if st.button("Activate", key="activate_sessions"):
                for session_id_selected in st.session_state.session_inactive_list_selected:
                    activate_session = dms.DigiMSession(session_id_selected)
                    activate_session.save_active_session("Y")
                    activate_session.save_user_dialog_session("UNSAVED")
                _activated_labels = [_inact_label_map.get(_sid, _sid) for _sid in st.session_state.session_inactive_list_selected]
                st.session_state.sidebar_message = f"Re-displayed sessions ({', '.join(_activated_labels)})"
                st.session_state.session_inactive_list = None
                st.session_state.session_list = dms.get_session_list_visible(
                    st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)
                st.rerun()

            # DB Export / Archive (shown only to users with Session Archive permission)
            if st.session_state.allowed_session_archive:
                st.markdown("---")

                # DB Export button (shown only when connection info is configured)
                if _db_configured:
                    # Connection test: lightweight psycopg2 SELECT 1 (5s timeout)
                    if st.button("Check DB Connection", key="db_check"):
                        with st.spinner("Checking DB connection..."):
                            try:
                                import psycopg2
                                _cfg = dict(dmdbe.DB_CONFIG)
                                _cfg["connect_timeout"] = 5
                                with psycopg2.connect(**_cfg) as _conn:
                                    with _conn.cursor() as _cur:
                                        _cur.execute("SELECT version()")
                                        _ver = _cur.fetchone()[0]
                                st.session_state.sidebar_message = f"DB connection OK: {_ver}"
                            except Exception as _e:
                                st.session_state.sidebar_message = f"DB connection failed: {_e}"
                        st.rerun()

                    # The per-turn auto-export (DB_EXPORT_AUTO) keeps the analytics
                    # mirror current. What is left for a button is retrying the
                    # sessions it gave up on, and the embedding step, which is
                    # billed and so never runs as a side effect of another button.
                    _ex1, _ex2 = st.columns(2)
                    if _ex1.button("Retry Pending Exports", key="db_export",
                                   help="Export the sessions whose analytics mirror is behind "
                                        "(status not DONE). Only those sessions are read."):
                        with st.spinner("Exporting pending sessions..."):
                            try:
                                _r = dmdbe.retry_pending()
                                st.session_state.sidebar_message = (
                                    f"Export: {_r['exported']} exported, {_r['empty']} empty, "
                                    f"{len(_r['errors'])} failed (of {_r['pending']} pending)")
                                if _r["errors"]:
                                    st.session_state.sidebar_message += " — " + "; ".join(
                                        f"{e['id']}: {e['error']}" for e in _r["errors"][:3])
                            except Exception as e:
                                st.session_state.sidebar_message = f"DB export error: {e}"
                        st.rerun()
                    if _ex2.button("Vectorize Dialogs", key="db_vectorize",
                                   help="Embed the exported turns that have no vector yet "
                                        "(calls the embedding API)."):
                        with st.spinner("Vectorizing..."):
                            try:
                                _n0 = dmdbe.count_unvectorized()
                                dmdbe.vectorize_dialogs()
                                _n1 = dmdbe.count_unvectorized()
                                st.session_state.sidebar_message = f"Vectorized {_n0 - _n1} turns ({_n1} left)"
                            except Exception as e:
                                st.session_state.sidebar_message = f"Vectorization error: {e}"
                        st.rerun()

                # --- History retention ----------------------------------------
                # Everything below reads the session tree or the database, so it
                # runs on a button press and keeps its result in session_state:
                # the sidebar is rendered on every rerun.
                st.markdown("**History Retention**")
                _ha_store = dmha._store_method()
                st.caption(
                    f"Store: {_ha_store}. Sessions idle for the period below are zipped into "
                    f"`{dmha.cfg.archive_folder}` before they are deleted"
                    + ("; their rows are also kept in `digim_chat_history_archive`."
                       if _ha_store == "PostgreSQL" else
                       "; their documents are also kept in the archive container."
                       if _ha_store == "CosmosDB" else ".")
                    + (" Analytics rows are copied to `digim_*_archive` and never deleted."
                       if dmha._mirror_configured() else ""))
                _ha_days = st.number_input(
                    "Idle Days", min_value=1, value=int(dmha.cfg.default_days), step=1,
                    key="archive_days_input",
                    help="A session qualifies when both its last turn and the last write to its history "
                         "are at least this many days old.")
                # The session open in this window is never taken: its in-memory
                # copy would write it straight back on the next action.
                _ha_exclude = {getattr(st.session_state.get("session"), "session_id", "")}
                _hb1, _hb2 = st.columns(2)
                if _hb1.button("Preview", key="hist_preview"):
                    try:
                        st.session_state._hist_preview = dmha.scan(days=_ha_days, exclude=_ha_exclude)
                    except Exception as e:
                        st.session_state.sidebar_message = f"Preview error: {e}"
                    st.rerun()
                if _hb2.button("Backup Now", key="hist_backup",
                               help="Copy the DB sessions that changed to the archive store, and the "
                                    "analytics tables (sessions / dialogs / references with vectors) to "
                                    "their *_archive tables; nothing is deleted. In JSON mode, also zip "
                                    "the sessions that qualify."):
                    with st.spinner("Backing up..."):
                        try:
                            _r = dmha.backup(
                                days=None if _ha_store in ("PostgreSQL", "CosmosDB") else _ha_days,
                                exclude=_ha_exclude)
                            st.session_state.sidebar_message = (
                                f"Backup: {len(_r['synced'])} DB sessions copied, {len(_r['zipped'])} zipped"
                                + (f" into {_r['zip']}" if _r["zip"] else "")
                                + (f"; analytics archive: {dmha._mirror_summary(_r['mirror'])}"
                                   if (_r.get("mirror") or {}).get("status") == "ok" else "")
                                + (f", {len(_r['errors'])} failed" if _r["errors"] else ""))
                        except Exception as e:
                            st.session_state.sidebar_message = f"Backup error: {e}"
                    st.rerun()
                _prev = st.session_state.get("_hist_preview")
                if _prev is not None:
                    _elig = [r for r in _prev if r["eligible"]]
                    st.caption(f"{len(_elig)} of {len(_prev)} sessions qualify "
                               f"({sum(r['size'] for r in _elig) / 1e6:.1f} MB)")
                    if _elig:
                        st.dataframe(
                            pd.DataFrame([{"id": r["id"], "name": r["name"], "backend": r["backend"],
                                           "idle days": r["age_days"],
                                           "last turn": (r["last_conversation"] or "")[:10],
                                           "backup": r["backup"]}
                                          for r in _elig]),
                            hide_index=True, height=min(35 * len(_elig) + 38, 240))
                # A fresh key after each purge brings the confirmation back unticked.
                _ha_ok = st.checkbox("Delete the qualifying sessions after backing them up",
                                     key=f"hist_purge_ok_{st.session_state.get('_hist_purge_n', 0)}")
                if st.button("Purge Old Sessions", key="archive_sessions", disabled=not _ha_ok):
                    with st.spinner("Backing up and deleting..."):
                        try:
                            _r = dmha.purge(_ha_days, exclude=_ha_exclude)
                            st.session_state.sidebar_message = (
                                f"Purge: {len(_r['purged'])} sessions deleted"
                                + (f" (backup: {_r['zip']})" if _r["zip"] else "")
                                + (f", {len(_r['skipped'])} skipped" if _r["skipped"] else "")
                                + (f", {len(_r['errors'])} failed" if _r["errors"] else ""))
                            st.session_state.last_archive_zip = (
                                os.path.join(dmha.cfg.archive_folder, _r["zip"]) if _r["zip"] else None)
                            refresh_session_list(st.session_state.service_id, st.session_state.user_id,
                                                 st.session_state.user_admin_flg)
                        except Exception as e:
                            st.session_state.sidebar_message = f"Purge error: {e}"
                    st.session_state._hist_preview = None
                    st.session_state._hist_purge_n = st.session_state.get("_hist_purge_n", 0) + 1
                    st.rerun()

                # Old turns inside sessions that are still in use. Whole turns
                # only, and the newest ones stay: the next turn builds on the
                # newest digest, so the conversation carries on.
                st.markdown("**Old Turns**")
                st.caption("Turns older than the period below are zipped and removed from their session "
                           "(with their vectors, contents and analytics files); each session keeps its newest turns. "
                           "Analytics rows are not touched.")
                _ht1, _ht2 = st.columns(2)
                _ht_days = _ht1.number_input(
                    "Turn Age Days", min_value=1, value=int(dmha.cfg.turn_days), step=1,
                    key="archive_turn_days_input",
                    help="A turn qualifies when its last prompt / response is at least this many days old.")
                _ht_keep = _ht2.number_input(
                    "Keep Newest", min_value=1, value=int(dmha.cfg.keep_turns), step=1,
                    key="archive_keep_turns_input",
                    help="Turns every session keeps however old they are. The newest active turn is always kept.")
                if st.button("Preview Turns", key="hist_turn_preview"):
                    try:
                        st.session_state._hist_turn_preview = dmha.scan_turns(
                            days=_ht_days, keep=_ht_keep, exclude=_ha_exclude)
                    except Exception as e:
                        st.session_state.sidebar_message = f"Preview error: {e}"
                    st.rerun()
                _tprev = st.session_state.get("_hist_turn_preview")
                if _tprev is not None:
                    _telig = [r for r in _tprev if r["eligible"]]
                    st.caption(f"{sum(len(r['prune']) for r in _telig)} turns in {len(_telig)} of "
                               f"{len(_tprev)} sessions qualify")
                    if _telig:
                        st.dataframe(
                            pd.DataFrame([{"id": r["id"], "name": r["name"], "backend": r["backend"],
                                           "turns": r["turns"], "to delete": len(r["prune"]),
                                           "seq": f"{r['prune'][0]}-{r['prune'][-1]}",
                                           "oldest turn": r["oldest_turn"][:10]}
                                          for r in _telig]),
                            hide_index=True, height=min(35 * len(_telig) + 38, 240))
                _ht_ok = st.checkbox("Delete the qualifying turns after backing them up",
                                     key=f"hist_prune_ok_{st.session_state.get('_hist_prune_n', 0)}")
                if st.button("Prune Old Turns", key="hist_prune", disabled=not _ht_ok):
                    with st.spinner("Backing up and deleting turns..."):
                        try:
                            _r = dmha.prune_turns(days=_ht_days, keep=_ht_keep, exclude=_ha_exclude)
                            st.session_state.sidebar_message = (
                                f"Prune: {_r['turns']} turns deleted from {len(_r['pruned'])} sessions"
                                + (f" (backup: {_r['zip']})" if _r["zip"] else "")
                                + (f", {len(_r['skipped'])} skipped" if _r["skipped"] else "")
                                + (f", {len(_r['errors'])} failed" if _r["errors"] else ""))
                            st.session_state.last_archive_zip = (
                                os.path.join(dmha.cfg.archive_folder, _r["zip"]) if _r["zip"] else None)
                        except Exception as e:
                            st.session_state.sidebar_message = f"Prune error: {e}"
                    st.session_state._hist_turn_preview = None
                    st.session_state._hist_prune_n = st.session_state.get("_hist_prune_n", 0) + 1
                    st.rerun()

                # Archive ZIPs: download and restore
                _archive_dir = dmha.cfg.archive_folder
                _zip_files = sorted(
                    [f for f in os.listdir(_archive_dir) if f.endswith(".zip")],
                    reverse=True,
                ) if os.path.exists(_archive_dir) else []
                if _zip_files:
                    _selected_zip = st.selectbox("Archive ZIP", _zip_files, key="selected_archive_zip")
                    _selected_zip_path = os.path.join(_archive_dir, _selected_zip)
                    # download_button reads the whole file on every rerun, and a
                    # ZIP carrying DB history runs to hundreds of MB; only pay
                    # that once someone asks for the file.
                    if st.checkbox(f"Prepare Download ({os.path.getsize(_selected_zip_path) / 1e6:.1f} MB)",
                                   key="hist_dl_ready"):
                        with open(_selected_zip_path, "rb") as f:
                            st.download_button(
                                label="Download ZIP",
                                data=f,
                                file_name=_selected_zip,
                                mime="application/zip",
                                key="download_archive_zip",
                            )
                    if st.button("List Sessions in ZIP", key="hist_zip_list"):
                        try:
                            st.session_state._hist_zip_sessions = (
                                _selected_zip, sorted(dmha.zip_sessions(_selected_zip).items()))
                        except Exception as e:
                            st.session_state.sidebar_message = f"ZIP read error: {e}"
                        st.rerun()
                    _zs = st.session_state.get("_hist_zip_sessions")
                    if _zs and _zs[0] == _selected_zip and _zs[1]:
                        _zs_label = {sid: (f"{sid}  {m.get('name', '')}".strip()
                                           + (f"  (turns {m['seqs'][0]}-{m['seqs'][-1]})"
                                              if m.get("scope") == "turns" and m.get("seqs") else ""))
                                     for sid, m in _zs[1]}
                        _rsid = st.selectbox("Session to Restore", list(_zs_label),
                                             format_func=lambda s: _zs_label.get(s, s),
                                             key="hist_restore_sid")
                        _rover = st.checkbox("Replace it if it still exists", key="hist_restore_overwrite",
                                             help="For a turns backup: replace those turns if the session has them.")
                        if st.button("Restore Session", key="hist_restore",
                                     help="A turns backup puts its turns back into the session they came from."):
                            try:
                                _r = dmha.restore(_rsid, zip_name=_selected_zip, overwrite=_rover)
                                st.session_state.sidebar_message = (
                                    (f"Restored {len(_r['seqs'])} turns into {_r['id']} "
                                     if _r["restored_as"] == "turns" else
                                     f"Restored {_r['id']} as a {_r['restored_as']} session ")
                                    + f"({_r['files']} files"
                                    + (f", {_r['rows']} rows" if _r.get("rows") is not None else "") + ")")
                                # This window's copy of the session is the one the restore
                                # just changed under it.
                                if _r["id"] == getattr(st.session_state.get("session"), "session_id", ""):
                                    st.session_state.session.set_history()
                                refresh_session_list(st.session_state.service_id, st.session_state.user_id,
                                                     st.session_state.user_admin_flg)
                            except Exception as e:
                                st.session_state.sidebar_message = f"Restore error: {e}"
                            st.rerun()
                else:
                    st.caption("No archive ZIPs available")

        _perf_mark("sb_sessions")
        # Knowledge update flow
        if st.session_state.allowed_rag_management:
            rag_expander = st.expander("RAG Management")
            with rag_expander:
                # RAG update flow
                if st.button("Update RAG Data", key="update_rag", disabled=bool(st.session_state._bg_task)):
                    def _rag_update():
                        dmc.generate_rag()
                        # Legacy UserDialog auto-save (kept for compat). Triggered when auto_save_flg=Y.
                        if cfg.user_dialog_auto_save_flg == "Y":
                            try:
                                dmgu.save_user_dialogs(st.session_state.web_service, st.session_state.web_user)
                            except Exception:
                                pass
                        # New short-term UserMemory: auto-process unsaved sessions
                        if (os.getenv("USER_MEMORY_HISTORY_AUTO_SAVE_FLG") or "N") == "Y":
                            import DigiM_GeneUserMemory as _dmgum_rag
                            try:
                                _dmgum_rag.save_history_for_unsaved_sessions()
                            except Exception:
                                pass
                    _run_bg_task("rag", "Updating RAG data", _rag_update)
                    st.rerun()

                # RAG deletion (delete all if none selected)
                st.session_state.rag_data_list_selected = st.multiselect("RAG DB", st.session_state.rag_data_list)
                if st.button("Delete RAG DB", key="delete_rag_db"):
                    dmc.del_rag_db(st.session_state.rag_data_list_selected)
                    st.session_state.sidebar_message = "Deleted RAG"
                    st.session_state.rag_data_list = dmc.get_rag_list()

                # Graph DB deletion (removes only graph.json — mapping.json /
                # dictionary.json / source/ CSVs are kept so re-ingestion can
                # rebuild from `Update RAG data` or the batch CLI).
                try:
                    import DigiM_Graph as _dmg_del_ui
                    # built_only: a graph with no graph.json has nothing to
                    # delete, and master-registered names never leave the list.
                    _graph_names_del = _dmg_del_ui.get_graph_list(built_only=True)
                except Exception:
                    _graph_names_del = []
                if _graph_names_del:
                    _graph_del_sel = st.multiselect(
                        "Graph DB", _graph_names_del, key="delete_graph_db_multi",
                        help="Delete graph.json only (mapping.json / dictionary.json / source/ are kept).",
                    )
                    if st.button("Delete Graph DB", key="delete_graph_db"):
                        _targets = _graph_del_sel or _graph_names_del
                        _cnt, _errs_del = 0, []
                        for _gname_del in _targets:
                            try:
                                _gd_del = _dmg_del_ui.resolve_graph_dir(_gname_del)
                                if _dmg_del_ui.delete_graph(_gd_del):
                                    _cnt += 1
                            except Exception as _e_del:
                                _errs_del.append(f"{_gname_del}: {_e_del}")
                        st.session_state.sidebar_message = (
                            f"Deleted Graph ({_cnt})"
                            + (f" / failed: {'; '.join(_errs_del)}" if _errs_del else ""))
                        # Drop the stale selection before rerunning: the deleted
                        # name is gone from the options and Streamlit errors on a
                        # multiselect default that is no longer selectable.
                        st.session_state.pop("delete_graph_db_multi", None)
                        st.rerun()

                # PageIndex Export: download the selected PageIndex as a ZIP of Excel + individual files
                _pi_dict = dmc.get_page_index_list()
                _pi_names = list(_pi_dict.keys())
                if _pi_names:
                    st.markdown("---")
                    st.markdown("**Page Index Export**")
                    _pi_export = st.selectbox("Page Index", _pi_names, key="pi_export_select")
                    if _pi_export:
                        try:
                            _pi_zip = dmc.export_pageindex_as_excel_bundle(_pi_export)
                        except Exception as _pi_err:
                            _pi_zip = None
                            st.error(f"Export failed: {_pi_err}")
                        if _pi_zip:
                            st.download_button(
                                "Download (Excel + Files)", data=_pi_zip,
                                file_name=f"{_pi_export}.zip", mime="application/zip",
                                key=f"pi_dl_{_pi_export}",
                            )

                # Save the session's user dialog
                if cfg.user_dialog_auto_save_flg == "N":
                    st.markdown("---")
                    st.markdown("**User Dialog**")
                    if st.button("Save User Dialog", key="save_user_dialog"):
                        dmgu.save_user_dialogs(st.session_state.web_service, st.session_state.web_user)
                        st.session_state.sidebar_message = "Saved the user dialog"

                # User Memory (backend display, manual update)
                if st.session_state.allowed_user_memory:
                    import DigiM_UserMemory as _dmum_admin
                    import DigiM_UserMemorySetting as _dmus_admin
                    import DigiM_GeneUserMemory as _dmgum_admin
                    st.markdown("---")
                    st.markdown("**User Memory (Admin)**")
                    st.caption(
                        f"backends: history={_dmum_admin.get_backend('history')} / "
                        f"nowaday={_dmum_admin.get_backend('nowaday')} / "
                        f"persona={_dmum_admin.get_backend('persona')}"
                    )
                    st.caption(
                        f"system default layers: {', '.join(_dmum_admin.get_default_layers())}"
                    )

                    # Pick targets from user master (empty = all users)
                    try:
                        _user_master_for_um = load_user_master()
                    except Exception:
                        _user_master_for_um = {}
                    _um_target_options = sorted(_user_master_for_um.keys())
                    _um_target_users = st.multiselect(
                        "Target User IDs (empty = all users)",
                        _um_target_options, default=[], key="um_admin_target_users",
                    )

                    # Period: start date (calendar). Off = all periods
                    _um_period_use = st.checkbox("Filter by start date", value=True, key="um_admin_period_use")
                    _um_period_value = "all"
                    if _um_period_use:
                        _um_default_start = (now_time - timedelta(days=30)).date()
                        _um_period_date = st.date_input(
                            "Period (aggregate sessions on/after this date)",
                            value=_um_default_start,
                            key="um_admin_period_date",
                        )
                        _um_period_value = f"since_{_um_period_date.strftime('%Y-%m-%d')}"
                    st.caption(f"period={_um_period_value}")

                    # Unified update button: run History → Nowaday → Persona sequentially
                    if st.button("Update User Memory (History → Nowaday → Persona)", key="um_update_all", disabled=bool(st.session_state._bg_task)):
                        _per = _um_period_value
                        _tgt_users = list(_um_target_users) if _um_target_users else None
                        _svc = st.session_state.service_id
                        def _um_pipeline():
                            _r = _dmgum_admin.update_user_memory_pipeline(
                                target_user_ids=_tgt_users, period=_per, service_id=_svc,
                            )
                            # Surface per-user errors to the bg-task layer so they end up
                            # in user/_bg_errors.log with a stack-traceable summary.
                            _errs = (_r or {}).get("errors") or []
                            _hist_errs = ((_r or {}).get("history") or {}).get("errors") or []
                            if _errs or _hist_errs:
                                raise RuntimeError(
                                    f"User Memory pipeline finished with errors: "
                                    f"history_errors={_hist_errs} step_errors={_errs}"
                                )
                        _label = f"Updating User Memory (users={'all' if not _tgt_users else len(_tgt_users)} period={_per})"
                        _run_bg_task("um_pipeline", _label, _um_pipeline)
                        st.rerun()

        # Schedule management is in a separate menu (Scheduler) and is not touched from RAG Management.

        # User Memory expander moved to the main area (below BOOK).

        _perf_mark("sb_rag")
        # Web API management
        if st.session_state.allowed_web_api:
            api_expander = st.expander("Web API")
            with api_expander:
                import subprocess
                # Port comes from system.env (API_PORT); never hardcoded. If
                # missing/malformed, fall back to 8899 so the button still
                # works out of the box.
                try:
                    _api_port = int(os.getenv("API_PORT") or 8899)
                except (TypeError, ValueError):
                    _api_port = 8899

                # Check FastAPI process status
                _api_check = subprocess.run(
                    ["pgrep", "-f", "uvicorn DigiM_API:app"],
                    capture_output=True, text=True
                )
                _api_running = _api_check.returncode == 0

                if _api_running:
                    st.success(f"FastAPI: Running (port {_api_port})")
                    if st.button("Stop API Server", key="stop_api"):
                        subprocess.run(["pkill", "-f", "uvicorn DigiM_API:app"])
                        st.session_state.sidebar_message = "Stopped FastAPI"
                        st.rerun()
                else:
                    st.warning("FastAPI: Stopped")
                    if st.button("Start API Server", key="start_api"):
                        subprocess.Popen(
                            ["uvicorn", "DigiM_API:app", "--host", "0.0.0.0", "--port", str(_api_port)],
                            stdout=open("/var/log/digim_api.log", "a"),
                            stderr=subprocess.STDOUT,
                            start_new_session=True
                        )
                        # Poll the port until uvicorn accepts a TCP connect —
                        # DigiM_API imports ChromaDB / LLM wrappers and startup
                        # regularly takes 5-10 s, so the old `sleep(2)` used to
                        # report "Running" while Health Check still failed with
                        # ECONNREFUSED. Give it up to 30 s.
                        import socket, time
                        _ready = False
                        for _ in range(30):
                            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as _s:
                                _s.settimeout(0.5)
                                if _s.connect_ex(("127.0.0.1", _api_port)) == 0:
                                    _ready = True
                                    break
                            time.sleep(1)
                        st.session_state.sidebar_message = (
                            "Started FastAPI" if _ready
                            else f"FastAPI process launched but port {_api_port} not "
                                  "accepting connections after 30 s — check "
                                  "/var/log/digim_api.log"
                        )
                        st.rerun()

                # Health check
                if _api_running:
                    if st.button("Health Check", key="api_health"):
                        try:
                            import urllib.request
                            with urllib.request.urlopen(f"http://localhost:{_api_port}/health", timeout=5) as resp:
                                _health = resp.read().decode()
                            st.code(_health)
                        except Exception as e:
                            st.error(f"Health Check Failed: {e}")

        # Support-agent evaluation has moved to the "Support Agent Test" main view

        _perf_mark("sb_api")
        # Background-task monitor
        if st.session_state._bg_task:
            _task_status = _read_bg_task_status()
            if _task_status.get("status") == "done":
                # st.error() here was wiped by the st.rerun() below in the same
                # pass, so a failed Update RAG looked like it had succeeded.
                if _task_status.get("error"):
                    st.session_state.sidebar_message = f"Error: {_task_status['error']}"
                else:
                    st.session_state.sidebar_message = f"{_task_status.get('message', '')} completed"
                # The RAG DB list is otherwise rebuilt only at login or after a
                # delete, so collections created by this run stayed hidden.
                if (st.session_state._bg_task or {}).get("type") == "rag":
                    st.session_state.rag_data_list = dmc.get_rag_list()
                st.session_state._bg_task = None
                _clear_bg_task_status()
                st.rerun()
            else:
                @st.fragment(run_every=2)
                def _task_monitor():
                    _ts = _read_bg_task_status()
                    if _ts.get("status") == "done":
                        st.session_state._bg_task_refresh = True
                        st.rerun(scope="app")
                    st.info(f"⏳ {_ts.get('message', 'Running...')}")
                _task_monitor()

        st.write(st.session_state.sidebar_message)

        _perf_mark("sb_bg")
        # Session list is shown only on the Chat screen
        if st.session_state.get("main_view", "Chat") == "Chat":
            st.markdown("----")
            # Session-name search filter
            _session_filter = st.text_input(
                "Session Name:", value="",
                placeholder="Search name + history (wildcard * supported)",
                label_visibility="collapsed",
            )

            # Deep history search — concatenates the human-meaningful content
            # of every turn (user prompt + AI response + digest) into a single
            # lowercased haystack, cached on (file_path, mtime). We skip
            # `prompt.text` because that's the assembled LLM prompt including
            # system context, RAG chunks, and memory — bulky and noisy for
            # search purposes. The simple substring case (`*foo*`, the common
            # form when the user types `foo`) is handled by `in` for speed;
            # only patterns with internal `*` fall back to fnmatch.
            @st.cache_data(show_spinner=False, max_entries=512)
            def _session_haystack(_path: str, _mtime: float) -> str:
                try:
                    _data = json.loads(Path(_path).read_text(encoding="utf-8"))
                except Exception:
                    return ""
                _parts = []
                for _seq_key in sorted(
                    (k for k in _data.keys() if isinstance(k, str) and k.isdigit()),
                    key=int,
                ):
                    _seq_block = _data.get(_seq_key) or {}
                    if not isinstance(_seq_block, dict):
                        continue
                    for _sk in sorted(
                        (k for k in _seq_block.keys() if isinstance(k, str) and k.isdigit()),
                        key=int,
                    ):
                        _sub = _seq_block.get(_sk) or {}
                        if not isinstance(_sub, dict):
                            continue
                        _q = (_sub.get("prompt") or {}).get("query") or {}
                        for _field in (
                            _q.get("input"),
                            (_sub.get("response") or {}).get("text"),
                            ((_sub.get("digest") or {}) or {}).get("text"),
                        ):
                            if isinstance(_field, str) and _field:
                                _parts.append(_field)
                return ("\n".join(_parts)).lower()

            def _history_matches(_path: str, _mtime: float, _pattern_lower: str) -> bool:
                _hay = _session_haystack(_path, _mtime)
                if not _hay:
                    return False
                # Fast path: pattern is `*foo*` with no internal wildcards.
                if (_pattern_lower.startswith("*") and _pattern_lower.endswith("*")
                        and "*" not in _pattern_lower[1:-1]):
                    return _pattern_lower[1:-1] in _hay
                import fnmatch
                return fnmatch.fnmatch(_hay, _pattern_lower)

            # Render the session list
            num_sessions = 0
            for session_dict in st.session_state.session_list:
                try:
                    if num_session_visible > num_sessions:
                        session_id_list = session_dict["id"]
                        session_key_list = session_folder_prefix + session_id_list
                        # The status row already carries the name and the
                        # active flag. Building a DigiMSession here loaded the
                        # entire history of every listed session on every
                        # rerun (0.1-0.8s each), which is the reload the render
                        # path is not allowed to do.
                        session_name_list = session_dict.get("name") or ""
                        session_active_flg = session_dict.get("active") or "Y"
                        if session_active_flg != "N":
                            # Two-stage filter:
                            #   1) Name match (cheap) — fnmatch wildcard
                            #   2) Fallback: scan the latest digest (or the
                            #      newest prompt/response if no digest yet)
                            if _session_filter:
                                import fnmatch
                                _pattern = _session_filter if "*" in _session_filter else f"*{_session_filter}*"
                                _pat_lower = _pattern.lower()
                                _name_hit = fnmatch.fnmatch(session_name_list.lower(), _pat_lower)
                                if not _name_hit:
                                    _sf = str(Path(dms.user_folder_path) / session_key_list
                                               / dms.session_file_name)
                                    try:
                                        _mtime = Path(_sf).stat().st_mtime if Path(_sf).exists() else 0.0
                                    except Exception:
                                        _mtime = 0.0
                                    if not _history_matches(_sf, _mtime, _pat_lower):
                                        continue
                            if bool(re.fullmatch(r"[+-]?\d+(\.\d+)?", session_id_list)):
                                session_name_btn = session_id_list +"_"+ session_name_list
                            else:
                                session_name_btn = session_name_list
                            session_name_btn = session_name_btn[:15]
                            # `session_name` can be empty right after login
                            # (status.yaml `name` field not yet populated for
                            # freshly-created sessions or before the first
                            # refresh). Fall back to the session_id so the
                            # button always has a visible label — otherwise
                            # Streamlit renders an empty button that reads
                            # as "session name missing".
                            if not session_name_btn.strip():
                                session_name_btn = session_id_list[:15]
                            if st.button(session_name_btn, key=session_key_list):
                                # Reading the situation means loading the whole
                                # history, so it waits for the click instead of
                                # happening once per listed row per rerun.
                                situation = dms.get_situation(session_id_list)
                                if not situation:
                                    # No stored situation: leave TIME empty so
                                    # refresh_session() resolves the mode from the
                                    # agent's EXECUTION_DEFAULTS rather than pinning
                                    # now_time as a fixed situation timestamp.
                                    situation["TIME"] = ""
                                    situation["SITUATION"] = ""
                                st.session_state.main_view = "Chat"
                                refresh_session_states()
                                refresh_session(session_id_list, session_name_list, situation)
#                            if st.button(f"Del:{session_id_list}", key=f"{session_key_list}_del_btn"):
                            if st.button(f"Del", key=f"{session_key_list}_del_btn"):
                                del_session = dms.DigiMSession(session_id_list, session_name_list)
                                del_session.save_active_session("N")
                                del_session.save_user_dialog_session("DISCARD")
                                st.session_state.sidebar_message = f"Hid session ({session_id_list}_{session_name_list})"
                                st.rerun()
                            num_sessions += 1
                except Exception as e:
                    sid = session_dict["id"]
                    st.warning(f"Skipped session {sid} due to render error: {e}")
                    continue

        # Knowledge Explorer: saved analysis sessions
        elif st.session_state.get("main_view", "Chat") == "Knowledge Explorer":
            st.markdown("----")
            _analytics_base = "user/common/analytics/knowledge_explorer/"
            if os.path.exists(_analytics_base):
                _saved_folders = sorted(
                    [f for f in os.listdir(_analytics_base) if os.path.isdir(os.path.join(_analytics_base, f)) and f != ".gitkeep"],
                    reverse=True)
                for _sf in _saved_folders[:10]:
                    _meta_p = os.path.join(_analytics_base, _sf, "meta.json")
                    if os.path.exists(_meta_p):
                        _m = dmu.read_json_file(_meta_p)
                        _label = f"{_m.get('created_at', '')[:10]} {_m.get('collection', '')}"[:20]
                        if st.button(_label, key=f"rag_load_{_sf}"):
                            st.session_state._rag_load_folder = os.path.join(_analytics_base, _sf)
                            st.rerun()

        # User Memory Explorer: saved analysis sessions
        elif st.session_state.get("main_view", "Chat") == "User Memory Explorer":
            st.markdown("----")
            _ume_base = "user/common/analytics/user_memory_explorer/"
            if os.path.exists(_ume_base):
                _ume_folders = sorted(
                    [f for f in os.listdir(_ume_base)
                     if os.path.isdir(os.path.join(_ume_base, f)) and f.startswith("analytics")],
                    reverse=True)
                for _sf in _ume_folders[:10]:
                    _meta_p = os.path.join(_ume_base, _sf, "meta.json")
                    if os.path.exists(_meta_p):
                        _m = dmu.read_json_file(_meta_p)
                        _label = f"{_m.get('created_at', '')[:10]} {_m.get('label', '')}"[:24]
                        if st.button(_label, key=f"ume_load_{_sf}"):
                            st.session_state._ume_load_folder = os.path.join(_ume_base, _sf)
                            st.rerun()

        # Evaluation: saved reports (parity with Knowledge Explorer / UME)
        elif st.session_state.get("main_view", "Chat") == "Evaluation":
            st.markdown("----")
            _ev_base = _EVAL_ANALYTICS_BASE
            if os.path.exists(_ev_base):
                _ev_folders = sorted(
                    [f for f in os.listdir(_ev_base)
                     if os.path.isdir(os.path.join(_ev_base, f)) and f.startswith("eval")],
                    reverse=True)
                for _sf in _ev_folders[:10]:
                    _meta_p = os.path.join(_ev_base, _sf, "meta.json")
                    if not os.path.exists(_meta_p):
                        continue
                    _m = dmu.read_json_file(_meta_p)
                    _label = f"{_m.get('created_at', '')[:10]} {_m.get('display_name', '')}"[:24]
                    # Load button and Del button STACKED (Del directly below
                    # the session it targets) — mirrors the Chat session
                    # sidebar pattern so operators can prune noisy runs
                    # individually without a Reset-all sweep.
                    if st.button(_label, key=f"eval_load_{_sf}"):
                        st.session_state._eval_load_folder = os.path.join(_ev_base, _sf)
                        st.rerun()
                    if st.button("Del", key=f"eval_del_{_sf}"):
                        import shutil as _shutil
                        try:
                            _shutil.rmtree(os.path.join(_ev_base, _sf))
                            st.session_state.sidebar_message = (
                                f"Deleted saved Evaluation: {_sf}"
                            )
                        except Exception as _e:
                            st.session_state.sidebar_message = (
                                f"Delete failed ({_sf}): {_e}"
                            )
                        st.rerun()

        # Performance Explorer: saved analyses (parity with Knowledge Explorer / UME / Evaluation)
        elif st.session_state.get("main_view", "Chat") == "Performance Explorer":
            st.markdown("----")
            if os.path.exists(_PE_SAVE_BASE):
                _pe_folders = sorted(
                    [f for f in os.listdir(_PE_SAVE_BASE)
                     if os.path.isdir(os.path.join(_PE_SAVE_BASE, f)) and f.startswith("analytics")],
                    reverse=True)
                for _sf in _pe_folders[:10]:
                    _meta_p = os.path.join(_PE_SAVE_BASE, _sf, "meta.json")
                    if not os.path.exists(_meta_p):
                        continue
                    _m = dmu.read_json_file(_meta_p)
                    _label = f"{_m.get('created_at', '')[:10]} {_m.get('label', '')}"[:32]
                    if st.button(_label, key=f"pe_load_{_sf}", help=_m.get("label", "")):
                        st.session_state._pe_load_folder = os.path.join(_PE_SAVE_BASE, _sf)
                        st.rerun()
                    if st.button("Del", key=f"pe_del_{_sf}"):
                        import shutil as _shutil
                        try:
                            _shutil.rmtree(os.path.join(_PE_SAVE_BASE, _sf))
                            st.session_state.sidebar_message = f"Deleted saved Performance Explorer analytics: {_sf}"
                        except Exception as _e:
                            st.session_state.sidebar_message = f"Delete failed ({_sf}): {_e}"
                        st.rerun()

    _perf_mark("sb_list")

    # Switch main-area screens
    if st.session_state.get("main_view") == "Knowledge Explorer":
        _knowledge_explorer()
        return
    if st.session_state.get("main_view") == "User Memory Explorer":
        _user_memory_explorer()
        return
    if st.session_state.get("main_view") == "Performance Explorer":
        _performance_explorer()
        return
    if st.session_state.get("main_view") == "Evaluation":
        _evaluation_screen()
        return
    if st.session_state.get("main_view") == "Support Agent Test":
        _support_agent_test()
        return
    if st.session_state.get("main_view") == "Scheduler":
        _scheduler_view()
        return
    if st.session_state.get("main_view") == "Master Maintenance":
        if st.session_state.allowed_master_maintenance:
            _master_maintenance()
        return
    if st.session_state.get("main_view") == "Agent Maintenance":
        if st.session_state.allowed_agent_maintenance:
            _agent_maintenance()
        return

    # A name saved by the background run after this tab last read the session.
    # Only a tab still showing "New Chat" takes it, so a name being typed stays.
    if st.session_state.pop("_session_name_stale", False):
        _saved = (dmu.read_yaml_file(st.session_state.session.session_status_path) or {}).get("name") or ""
        if (_saved not in ("", "New Chat") and _saved != st.session_state.session.session_name
                and st.session_state.session.session_name in ("", "New Chat")):
            st.session_state.session.session_name = _saved
            st.session_state.pop("_await_session_name_until", None)
            refresh_session_list(st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)

    # Configure the chat session name
    if session_name := st.text_input("Chat Name:", value=st.session_state.session.session_name):
        # Rebuilding the session object reloads the whole history from the store,
        # and this runs on every rerun, so only do it when the box actually holds
        # a different name than the session in hand.
        if session_name != st.session_state.session.session_name:
            st.session_state.session = dms.DigiMSession(st.session_state.session.session_id, session_name)
        _saved_session_name = dms.get_session_name(st.session_state.session.session_id)
        if session_name != _saved_session_name and _saved_session_name != "":
            if st.button("Change Session Name", key="chg_session_name"):
                st.session_state.session.chg_session_name(session_name)
                st.session_state.sidebar_message = "Changed the session name"
                st.rerun()

    # Session Summary settings + Situation Setting are rendered further down
    # the page, right below the User Memory expander (see search for
    # `_render_session_summary_settings()` below).

    # Top header row: only History controls now — Time / Exec / RAG / Web
    # Search / Situation / Personality Override / User Memory / Session
    # Summary / Skills all consolidated into the "Conversation Settings"
    # expander further down (see the block after the file uploader).
    # A background run or a skill wrote its turn straight to the store; the render
    # path below deliberately never re-reads it (see CLAUDE.md), so take the one
    # reload here, on a normal script run.
    if st.session_state.pop("_history_stale", False):
        st.session_state.session.set_history()

    _hdr_history_cols = st.columns([1, 1, 1, 1])
    with _hdr_history_cols[0]:
        num_seq_visible = 10
        _sub_a, _sub_b = st.columns(2)
        option = _sub_a.radio("History Seq Visible:", ("LATEST", "FULL"))
        if option == "LATEST":
            st.session_state.seq_visible_set = True
            if num_seq_visible := _sub_b.number_input(label="Visible Seq", value=10, step=1, format="%d"):
                st.session_state.seq_visible_set = True
        elif option == "FULL":
            st.session_state.seq_visible_set = False
    with _hdr_history_cols[1]:
        option = st.radio("History Detail Visible:", ("ALL", "SUMMARY"))
        if option == "ALL":
            st.session_state.chat_history_visible_dict = st.session_state.session.chat_history_active_dict
        elif option == "SUMMARY":
            st.session_state.chat_history_visible_dict = st.session_state.session.chat_history_active_omit_dict
    with _hdr_history_cols[2]:
        # Timestamp next to speaker name in chat history — default off so
        # long history reads clean, opt-in when the user needs precise timing.
        st.session_state.chat_show_timestamps = st.checkbox(
            "Show timestamps",
            value=st.session_state.get("chat_show_timestamps", False),
            help="When on, each chat bubble's header shows the message timestamp next to the speaker name.",
        )
    with _hdr_history_cols[3]:
        if st.button("Delete Chat History(Chk)", key="delete_chat_history"):
            if st.session_state.seq_memory:
                for del_seq in st.session_state.seq_memory:
                    st.session_state.session.chg_seq_history(del_seq, "N")
                st.session_state.sidebar_message = "Deleted chat history"
                st.session_state.seq_memory = []
                st.rerun()
        if st.session_state.allowed_analytics_knowledge:
            # Same visible range the render loop below uses, so the count on the
            # button matches the turns actually on screen.
            _ku_bulk_from = (int(dms.max_seq_dict(st.session_state.chat_history_visible_dict)) - num_seq_visible
                             if st.session_state.seq_visible_set else 0)
            # Scanning the refs costs ~5ms per turn, which the rerun-per-widget
            # model would pay on every click. The visible dict is replaced (not
            # mutated) whenever the history changes, so identity is enough to
            # tell a settled screen from a changed one.
            _ku_bulk_vis = st.session_state.chat_history_visible_dict
            _ku_bulk_cache = st.session_state.get("_ku_bulk_cache")
            if _ku_bulk_cache is not None and _ku_bulk_cache[0] is _ku_bulk_vis and _ku_bulk_cache[1] == _ku_bulk_from:
                _ku_bulk_targets = _ku_bulk_cache[2]
            else:
                _ku_bulk_targets = _knowledge_utility_targets(_ku_bulk_vis, _ku_bulk_from)
                st.session_state._ku_bulk_cache = (_ku_bulk_vis, _ku_bulk_from, _ku_bulk_targets)
            if st.button(f"Knowledge Utility (Not Run: {len(_ku_bulk_targets)})",
                         key="bulk_knowledge_utility",
                         disabled=bool(st.session_state._bg_task) or not _ku_bulk_targets,
                         help="Runs Analytics Results - Knowledge Utility for every turn shown below that retrieved knowledge but has no result yet."):
                _ku_bulk_jobs = list(_ku_bulk_targets)
                _ku_bulk_session = st.session_state.session
                _ku_bulk_mode = st.session_state.analytics_knowledge_mode or "Norm(All)"
                _ku_bulk_dim = dict(st.session_state.analytics_dimension_mode) or {"method": "PCA", "params": {}}
                _ku_bulk_exec_info = {
                    "SERVICE_INFO": dict(st.session_state.web_service),
                    "USER_INFO":    dict(st.session_state.web_user),
                }
                # The status file path is derived from session_state, which the
                # worker thread must not touch, so resolve it here.
                _ku_bulk_task_file = _bg_task_path()
                _ku_bulk_label = f"Analyzing knowledge utility ({len(_ku_bulk_jobs)} turns)"

                def _run_ku_bulk():
                    _failed = []
                    for _i, _t in enumerate(_ku_bulk_jobs, 1):
                        try:
                            with open(_ku_bulk_task_file, "r") as _f:
                                _status = _json.load(_f)
                        except Exception:
                            _status = {}
                        _status.update({"status": "running", "error": "",
                                        "message": f"{_ku_bulk_label} {_i}/{len(_ku_bulk_jobs)}: {_t['seq']}-{_t['sub_seq']}"})
                        _write_bg_task_status_to(_ku_bulk_task_file, _status)
                        try:
                            _run_knowledge_utility_turn(
                                _ku_bulk_session, _t, _ku_bulk_mode, _ku_bulk_dim, _ku_bulk_exec_info)
                        except Exception as _ku_e:
                            # One unanalyzable turn must not abandon the rest.
                            _failed.append(f"{_t['seq']}-{_t['sub_seq']}: {_ku_e}")
                    if _failed:
                        raise RuntimeError(f"{len(_failed)}/{len(_ku_bulk_jobs)} turns failed - " + "; ".join(_failed))

                _run_bg_task("knowledge", _ku_bulk_label, _run_ku_bulk)
                st.rerun()

    # Placeholders for local vars set inside the Conversation Settings
    # expander below (they must be defined here in case the expander is
    # gated off by `allowed_conversation_settings=False`).
    time_setting = st.session_state.time_setting
    situation_setting = st.session_state.situation_setting

    _perf_mark("header")

    # Configure Chat history row count
    max_seq = dms.max_seq_dict(st.session_state.chat_history_visible_dict)
    seq_visible_key = 0
    if st.session_state.seq_visible_set:
        seq_visible_key = int(max_seq) - num_seq_visible
    else:
        seq_visible_key = 0

    # Turns before the first stored seq were moved to an archive ZIP (History
    # Retention > Old Turns). Seq numbers are never reused, so the gap says so.
    _first_seq = min((int(_s) for _s in (st.session_state.session.chat_history_dict or {}) if str(_s).isdigit()),
                     default=1)
    if _first_seq > 1 and seq_visible_key <= _first_seq:
        st.caption(f"Turns 1-{_first_seq - 1} of this session were moved to the history archive.")

    # Render chat history
    # Temporary instrumentation: one line per rerun in logs/streamlit.log, so the
    # "the UI feels slow" report can be read as numbers instead of guessed at.
    _perf_t0 = _time.perf_counter()
    _t_baton = None
    download_data = []
    for k, v in st.session_state.chat_history_visible_dict.items():
        if int(k) >= seq_visible_key:
            st.markdown("----")
            for k2, v2 in v.items():
                if k2 != "SETTING":
                    if _t_baton is not None:
                        _perf_add("t_analytics", _t_baton)
                    _t_baton = _time.perf_counter()
                    seq_key = f"key_{k}_{k2}"
                    prompt_role = v2["prompt"]["role"]
                    if v.get("SETTING", {}).get("user_info", {}).get("USER_ID") is not None:
                        prompt_role = v["SETTING"]["user_info"]["USER_ID"]
                    # Toggled by the "Show timestamps" checkbox at the top
                    # of the chat header. Default is off — timestamps clutter
                    # long histories; opt-in when timing matters.
                    _show_ts = st.session_state.get("chat_show_timestamps", False)
                    _u_ts = f" ({v2['prompt']['timestamp']})" if _show_ts else ""
                    _a_ts = f" ({v2['response']['timestamp']})" if _show_ts else ""
                    with st.chat_message("human"):
                        # Strip CONTEXT-SKILL guardrail-wrapped blocks from the
                        # bubble body — the augmented user_query is kept as-is
                        # in chat_memory for LLM memory retrieval, but showing
                        # the multi-hundred-line reference block inline makes
                        # the transcript unreadable.
                        _raw_input = v2["prompt"]["query"]["input"]
                        _display_input = dmt.strip_skill_wraps(_raw_input)
                        content_text = f"**{prompt_role}{_u_ts}:**\n\n" + _display_input
                        download_data.append({"role": v2["prompt"]["role"], "content": content_text})
#                        st.markdown(content_text.replace("\n", "<br>"), unsafe_allow_html=True)
                        st.markdown(content_text, unsafe_allow_html=True)
                        for uploaded_content in v2["prompt"]["query"]["contents"]:
                            download_data.append({"role": v2["prompt"]["role"], "image": st.session_state.session.session_folder_path +"contents/"+ uploaded_content["file_name"]})
                            show_uploaded_files_memory(seq_key, st.session_state.session.session_folder_path +"contents/", uploaded_content["file_name"], uploaded_content["file_type"])
                    with st.chat_message("ai", avatar=_chat_avatar(v2.get("setting") or {})):
                        _append_text = _append_skill_text(v2)
                        content_text = (f"**{v2['setting']['name']}{_a_ts}:**\n\n"
                                        + v2["response"]["text"] + _append_text)
                        download_data.append({"role": v2["response"]["role"], "content": content_text})
#                        st.markdown(content_text.replace("\n", "<br>").replace("#", ""), unsafe_allow_html=True)
                        render_response_markdown(content_text)
                        if "image" in v2:
                            for gen_content in v2["image"].values():
                                download_data.append({"role": v2["response"]["role"], "image": st.session_state.session.session_folder_path +"contents/"+ gen_content["file_name"]})
                                show_uploaded_files_memory(seq_key, st.session_state.session.session_folder_path +"contents/", gen_content["file_name"], gen_content["file_type"])
                        render_copy_button(v2["response"]["text"] + _append_text,
                                            f"copy_{k}_{k2}")
                        _render_speech(k, v2.get("_src_sub_seq_last", k2), v2.get("setting"))

                    if v2["setting"]["type"] in ["LLM","IMAGEGEN"]:
                        _perf_add("t_msg", _t_baton); _t_baton = _time.perf_counter()
                        if st.session_state.allowed_feedback:
                            if "feedback" in v2["setting"]:
                                agent_feedback = v2["setting"]["feedback"]

                                if "ACTIVE" in agent_feedback and agent_feedback["ACTIVE"] == "Y":
                                    # Fetch category choices
                                    _cat_map = dmms.load("category_map")
                                    _cat_options = list(_cat_map.get("Category", {}).keys()) if _cat_map else ["Unset"]
                                    _default_cat = agent_feedback.get("DEFAULT_CATEGORY") or _cat_options[0]

                                    # Include session_id in the widget key so that a draft for the same (seq, sub_seq)
                                    # does not linger when switching sessions
                                    _sid = st.session_state.session.session_id

                                    with st.chat_message("Feedback"):
                                        feedback = {}
                                        feedback["name"] = "Feedback"

                                        for fb_item in agent_feedback["FEEDBACK_ITEM_LIST"]:
                                            feedback[fb_item] = {}
                                            feedback[fb_item]["visible"] = False
                                            feedback[fb_item]["flg"] = False
                                            feedback[fb_item]["memo"] = ""
                                            feedback[fb_item]["category"] = _default_cat
                                            if "feedback" in v2:
                                                feedback[fb_item] = v2.get("feedback", {}).get(fb_item, feedback[fb_item])
                                            feedback[fb_item]["saved_memo"] = feedback[fb_item]["memo"]

                                            if st.checkbox(f"{fb_item}", key=f"feedback_{_sid}_{fb_item}_{k}_{k2}", value=feedback[fb_item]["visible"]):
                                                feedback[fb_item]["memo"] = st.text_area("Memo:", key=f"feedback_{_sid}_{fb_item}_memo{k}_{k2}", value=feedback[fb_item]["memo"], height=100, label_visibility="collapsed")
                                                _cat_idx = _cat_options.index(feedback[fb_item].get("category", _default_cat)) if feedback[fb_item].get("category", _default_cat) in _cat_options else 0
                                                feedback[fb_item]["category"] = st.selectbox("Category:", _cat_options, index=_cat_idx, key=f"feedback_{_sid}_{fb_item}_cat{k}_{k2}", label_visibility="collapsed")
                                                feedback[fb_item]["visible"] = True
                                            else:
                                                feedback[fb_item]["memo"] = ""
                                                feedback[fb_item]["visible"] = False

                                        if st.button("Feedback", key=f"feedback_btn_{_sid}_{k}_{k2}"):
                                            for fb_item in agent_feedback["FEEDBACK_ITEM_LIST"]:
                                                if feedback[fb_item]["memo"]!=feedback[fb_item]["saved_memo"] and feedback[fb_item]["memo"]!="":
                                                    feedback[fb_item]["flg"] = True
                                                if feedback[fb_item]["memo"]=="":
                                                    feedback[fb_item]["flg"] = False

                                            # The collapsed (SUMMARY) view is keyed "1" while the
                                            # answer it shows — and the feedback it displays — belong
                                            # to the turn's last entry, so write back to that one.
                                            _fb_sub = v2.get("_src_sub_seq_last", k2)
                                            if any(k != "name" for k in fb_item):
                                                st.session_state.session.set_feedback_history(k, _fb_sub, feedback)
                                                dmgf.create_feedback_data(st.session_state.session.session_id, v2["setting"]["agent_file"])
                                                st.session_state.sidebar_message = f"Saved feedback ({k}_{_fb_sub})"
                                                st.rerun()
                                            else:
                                                st.session_state.sidebar_message = f"No changes to feedback ({k}_{_fb_sub})"

                        _perf_add("t_feedback", _t_baton); _t_baton = _time.perf_counter()
                        # Detail
                        if st.session_state.allowed_details:
                            with st.chat_message("detail"):
                                _detail_info = st.session_state.session.get_detail_info(k, v2.get("_src_sub_seq", k2))
                                download_data.append({"role": "detail", "content": _detail_info})
                                chat_expander = st.expander("Detail Information")
                                with chat_expander:
                                    # Three tabs: the LLM-input recon and the
                                    # token-usage rollup are new (top); Detail
                                    # is the previous text-block view.
                                    _dt_t1, _dt_t2, _dt_t3, _dt_t4 = st.tabs(
                                        ["LLM Input", "Token Usage", "Detail", "Session Summary"]
                                    )
                                    with _dt_t1:
                                        _render_llm_input_tab(v2)
                                    with _dt_t2:
                                        _render_token_usage_tab(v2)
                                    with _dt_t3:
                                        # Already built above for the export payload.
                                        # Split into per-section blocks and attach a Copy button to each.
                                        # Current marker is "[Section]"; older sessions saved with "【...】" still split correctly.
                                        import re as _re
                                        _blocks = _re.split(r'\n(?=\[[^\]\n]+\]|【)', _detail_info)
                                        for _bi, _block in enumerate(_blocks):
                                            _block_stripped = _block.strip()
                                            if _block_stripped:
                                                render_copy_button(_block_stripped, f"detail_copy_{k}_{k2}_{_bi}")
                                                st.markdown(_block_stripped.replace("\n", "<br>"), unsafe_allow_html=True)
                                    with _dt_t4:
                                        _render_session_summary_tab(k, k2)

                        _perf_add("t_detail", _t_baton); _t_baton = _time.perf_counter()
                        # Analytics
                        if st.session_state.allowed_analytics_knowledge or st.session_state.allowed_analytics_compare:
                            with st.chat_message("analytics"):
                                if "analytics" in v2:
                                    _ku = (v2["analytics"] or {}).get("knowledge_utility") or {}
                                    if _ku:
                                        similarity_utility_dict = _ku.get("similarity_utility") or {}
                                        download_data.append({"role": "analytics", "content": "**knowledge Utility:**\n\n" + ", ".join(
                                            f"{_kk}: {_vv}" for _kk, _vv in similarity_utility_dict.items())})
                                        # Plots and chunk lines are collected further down, inside
                                        # the render loop, so the export follows the same per-DB
                                        # order as the screen and reuses the same resolved paths.

                                chat_expander = st.expander("Analytics Results")
                                with chat_expander:
                                    ref_timestamp = v2["prompt"]["timestamp"]
                                    analytics_dict = {}
                                    if "analytics" in v2:
                                        analytics_dict = v2["analytics"]
                                    # The collapsed (SUMMARY) view is keyed "1" while analytics
                                    # belongs to the entry that ran the chain, so the runs below
                                    # and the image file names follow that coordinate.
                                    _an_sub = v2.get("_src_sub_seq_last", k2)
                                    if "LLM" == v2["setting"]["type"]:
                                        if st.session_state.allowed_analytics_compare:
                                            if compare_agent_id_selected := st.selectbox("Select Compare Agent:", st.session_state.agent_list, index=st.session_state.agent_list_index, key=f"conpareAgent_list{k}_{k2}"):
                                                if compare_agent_id_selected != st.session_state.compare_agent_id:
                                                    st.session_state.compare_agent_id = compare_agent_id_selected
                                                    st.session_state.compare_engine_name = ""
#                                                    st.session_state.compare_imagegen_engine_name = ""
                                            _compare_agent_file_tmp = next((a2["FILE"] for a2 in st.session_state.agents if a2["AGENT"] == st.session_state.compare_agent_id), None)
                                            _compare_agent_data_tmp = dmu.read_json_file(_compare_agent_file_tmp, agent_folder_path) if _compare_agent_file_tmp else {}
                                            _cmp_llm_list = dma.get_engine_list(_compare_agent_data_tmp, model_type="LLM")
                                            if _cmp_llm_list:
                                                _cmp_llm_idx = _cmp_llm_list.index(st.session_state.compare_engine_name) if st.session_state.compare_engine_name in _cmp_llm_list else 0
                                                st.session_state.compare_engine_name = st.selectbox("Compare Engine(LLM):", _cmp_llm_list, index=_cmp_llm_idx, key=f"cmpEngine_llm{k}_{k2}")
#                                            _cmp_imagegen_list = dma.get_engine_list(_compare_agent_data_tmp, model_type="IMAGEGEN")
#                                            if _cmp_imagegen_list:
#                                                _cmp_img_idx = _cmp_imagegen_list.index(st.session_state.compare_imagegen_engine_name) if st.session_state.compare_imagegen_engine_name in _cmp_imagegen_list else 0
#                                                st.session_state.compare_imagegen_engine_name = st.selectbox("Compare Engine(IMAGEGEN):", _cmp_imagegen_list, index=_cmp_img_idx, key=f"cmpEngine_img{k}_{k2}")
                                            # Regression test — optionally exclude KNOWLEDGE / BOOK
                                            # entries from the compare agent for this run. Empty selection
                                            # = normal comparison (full agent vs full agent).
                                            _cmp_knowledge_names = [
                                                _k.get("RAG_NAME") for _k in (_compare_agent_data_tmp.get("KNOWLEDGE") or [])
                                                if _k.get("RAG_NAME")
                                            ]
                                            _cmp_book_names = [
                                                _b.get("RAG_NAME") for _b in (_compare_agent_data_tmp.get("BOOK") or [])
                                                if _b.get("RAG_NAME")
                                            ]
                                            _cmp_exclude_k = []
                                            _cmp_exclude_b = []
                                            if _cmp_knowledge_names:
                                                _cmp_exclude_k = st.multiselect(
                                                    "Exclude KNOWLEDGE (regression):",
                                                    _cmp_knowledge_names,
                                                    default=[],
                                                    key=f"cmpExcludeK_{k}_{k2}",
                                                    help="Select KNOWLEDGE RAG_NAMEs to exclude from comparison. Empty = full comparison.",
                                                )
                                            if _cmp_book_names:
                                                _cmp_exclude_b = st.multiselect(
                                                    "Exclude BOOK (regression):",
                                                    _cmp_book_names,
                                                    default=[],
                                                    key=f"cmpExcludeB_{k}_{k2}",
                                                    help="Select BOOK RAG_NAMEs to exclude from comparison. Empty = full comparison.",
                                                )
                                            compare_col1, _ = st.columns(2)
                                            if compare_col1.button("Analytics Results - Compare Agents", key=f"conpareAgent_btn{k}_{k2}", disabled=bool(st.session_state._bg_task)):
                                                _cmp_seq = k
                                                _cmp_sub_seq = str(int(_an_sub)-1)
                                                _cmp_agent_file = next((a2["FILE"] for a2 in st.session_state.agents if a2["AGENT"] == st.session_state.compare_agent_id), None)
                                                _cmp_agent_data = dmu.read_json_file(_cmp_agent_file, agent_folder_path) if _cmp_agent_file else {}
                                                _cmp_overwrite = {}
                                                if st.session_state.compare_engine_name and st.session_state.compare_engine_name in _cmp_agent_data.get("ENGINE", {}).get("LLM", {}):
                                                    _cmp_overwrite.setdefault("ENGINE", {})["LLM"] = _cmp_agent_data["ENGINE"]["LLM"][st.session_state.compare_engine_name]
                                                if st.session_state.compare_imagegen_engine_name and st.session_state.compare_imagegen_engine_name in _cmp_agent_data.get("ENGINE", {}).get("IMAGEGEN", {}):
                                                    _cmp_overwrite.setdefault("ENGINE", {})["IMAGEGEN"] = _cmp_agent_data["ENGINE"]["IMAGEGEN"][st.session_state.compare_imagegen_engine_name]
                                                # Apply KNOWLEDGE/BOOK exclusions — update_dict treats list values
                                                # as full replacements, so the filtered list replaces the original.
                                                _cmp_excl_k = list(_cmp_exclude_k)
                                                _cmp_excl_b = list(_cmp_exclude_b)
                                                if _cmp_excl_k:
                                                    _cmp_overwrite["KNOWLEDGE"] = [
                                                        _k for _k in (_cmp_agent_data.get("KNOWLEDGE") or [])
                                                        if _k.get("RAG_NAME") not in _cmp_excl_k
                                                    ]
                                                if _cmp_excl_b:
                                                    _cmp_overwrite["BOOK"] = [
                                                        _b for _b in (_cmp_agent_data.get("BOOK") or [])
                                                        if _b.get("RAG_NAME") not in _cmp_excl_b
                                                    ]
                                                _cmp_v2 = v2
                                                _cmp_svc = dict(st.session_state.web_service)
                                                _cmp_usr = dict(st.session_state.web_user)
                                                _cmp_agent_id = st.session_state.compare_agent_id
                                                _cmp_analytics_dict = analytics_dict
                                                _cmp_k, _cmp_k2 = k, _an_sub
                                                _cmp_session = st.session_state.session
                                                def _run_compare():
                                                    _, _, cmp_resp, cmp_model, _, cmp_know_ref = dmva.genLLMAgentSimple(
                                                        _cmp_svc, _cmp_usr, _cmp_v2["setting"]["session_id"], _cmp_v2["setting"]["session_name"],
                                                        _cmp_agent_file, model_type="LLM", sub_seq=1, query=_cmp_v2["prompt"]["query"]["input"],
                                                        import_contents=[], situation=_cmp_v2["prompt"]["query"]["situation"],
                                                        overwrite_items=_cmp_overwrite, prompt_temp_cd=_cmp_v2["prompt"]["prompt_template"]["setting"],
                                                        seq_limit=_cmp_seq, sub_seq_limit=_cmp_sub_seq)
                                                    vec_resp = dmu.embed_text(dmu.answer_body(_cmp_v2["response"]["text"]))
                                                    vec_cmp = dmu.embed_text(cmp_resp)
                                                    cmp_diff = dmu.calculate_cosine_distance(vec_resp, vec_cmp)
                                                    exec_agent_name = dma.get_agent_item(_cmp_v2["setting"]["agent_file"], "DISPLAY_NAME")
                                                    _, _, cmp_text, cmp_text_model, _, _ = dmt.compare_texts(
                                                        _cmp_svc, _cmp_usr, exec_agent_name, dmu.answer_body(_cmp_v2["response"]["text"]), _cmp_agent_id, cmp_resp)
                                                    if "compare_agents" not in _cmp_analytics_dict:
                                                        _cmp_analytics_dict["compare_agents"] = []
                                                    _cmp_analytics_dict["compare_agents"].append({
                                                        "compare_agent": {"timestamp": str(datetime.now()), "agent_file": _cmp_agent_file, "model_name": cmp_model,
                                                                          "response": cmp_resp, "diff": cmp_diff, "knowledge_rag": cmp_know_ref,
                                                                          "excluded_knowledge": _cmp_excl_k,
                                                                          "excluded_book": _cmp_excl_b},
                                                        "compare_text": {"compare_model_name": cmp_text_model, "text": cmp_text}})
                                                    _cmp_session.set_analytics_history(_cmp_k, _cmp_k2, _cmp_analytics_dict)
                                                _run_bg_task("compare", f"Running comparative analysis ({_cmp_k}_{_cmp_k2})", _run_compare)
                                                st.rerun()
                                    if st.session_state.allowed_analytics_knowledge:
                                        if v2["response"]["reference"]["knowledge_rag"]:
                                            # Split refs: Vector (ChromaDB/PageIndex) go to the
                                            # scatter-plot analyzer; Graph refs go to the
                                            # deterministic replay + response-linking pipeline.
                                            # Same button, dispatched by 'DB' == 'Graph'.
                                            _all_parsed_ku = [_p for _p in (dmu.parse_log_template(rd) for rd in v2["response"]["reference"]["knowledge_rag"]) if "similarity_Q" in _p]
                                            _ak_vec_refs   = [_p for _p in _all_parsed_ku if str(_p.get("DB", "")).lower() != "graph"]
                                            _ak_graph_refs = [_p for _p in _all_parsed_ku if str(_p.get("DB", "")).lower() == "graph"]
                                            ak_col1, ak_col2, ak_col3 = st.columns(3)
                                            # Dim-reduction / normalization knobs only apply to
                                            # the Vector branch (structural graph views have no
                                            # dim-reduction). Show them only when vector refs exist.
                                            if _ak_vec_refs:
                                                st.session_state.analytics_knowledge_mode = ak_col2.radio("Knowledge Utility:", ["Default", "Norm(All)", "Norm(Group)"], index=1, key=f"kumode_{k}_{k2}")
                                                st.session_state.analytics_dimension_mode["method"] = ak_col3.radio("Dimension Reduction:", ["PCA", "t-SNE"], index=0, key=f"drmode_{k}_{k2}")
                                                st.session_state.analytics_dimension_mode["params"] = {}
                                                if st.session_state.analytics_dimension_mode["method"] == "t-SNE":
                                                    st.session_state.analytics_dimension_mode["params"]["perplexity"] = ak_col3.number_input(label="t-SNE Perplexity:", value=40, step=1, format="%d", key=f"tsne_perplexity_{k}_{k2}")
                                            if ak_col1.button("Analytics Results - Knowledge Utility", key=f"knowledgeUtil_btn{k}_{k2}", disabled=bool(st.session_state._bg_task)):
                                                _ak_agent_file = v2["setting"]["agent_file"]
                                                _ak_title = f"{k}-{_an_sub}-{st.session_state.session.session_id}"
                                                _ak_folder = st.session_state.session.session_analytics_folder_path
                                                _ak_mode = st.session_state.analytics_knowledge_mode
                                                _ak_dim = dict(st.session_state.analytics_dimension_mode)
                                                _ak_k, _ak_k2 = k, _an_sub
                                                _ak_analytics_dict = analytics_dict
                                                _ak_session = st.session_state.session
                                                # ---- Graph branch: replay retrieval + response linking (sync, no LLM cost) ----
                                                if _ak_graph_refs:
                                                    import DigiM_Graph as _dmg_gu
                                                    _agent_data_gu = dmu.read_json_file(_ak_agent_file, agent_folder_path) or {}
                                                    _gu_agent_rags = [
                                                        _kk for _kk in (_agent_data_gu.get("KNOWLEDGE") or []) + (_agent_data_gu.get("BOOK") or [])
                                                        if _kk.get("RETRIEVER") == "Graph"
                                                    ]
                                                    _gu_by_name = {}
                                                    for _gp in _ak_graph_refs:
                                                        _gu_by_name.setdefault(_gp.get("rag", ""), []).append(_gp)
                                                    _q_text_gu = (v2.get("prompt", {}) or {}).get("query", {}).get("input", "") or ""
                                                    _resp_text_gu = dmu.answer_body((v2.get("response", {}) or {}).get("text", "") or "")
                                                    # Recover the multi-query list captured at chat time
                                                    # so the replay honors the same seed detection scope
                                                    # the original retrieval used.
                                                    _saved_traces = ((v2.get("response") or {}).get("reference") or {}).get("graph_seed_traces") or {}
                                                    _gu_out = {}
                                                    for _gu_rag_name in _gu_by_name.keys():
                                                        _gu_rag_cfg = next(
                                                            (_rr for _rr in _gu_agent_rags if _rr.get("RAG_NAME") == _gu_rag_name),
                                                            None,
                                                        )
                                                        if _gu_rag_cfg is None:
                                                            _gu_out[_gu_rag_name] = {"error": f"KNOWLEDGE/BOOK config not found for RAG_NAME '{_gu_rag_name}'"}
                                                            continue
                                                        try:
                                                            _saved_q = (_saved_traces.get(_gu_rag_name) or {}).get("queries") or None
                                                            _usage = _dmg_gu.analyze_graph_usage(
                                                                _q_text_gu, _resp_text_gu, _gu_rag_cfg,
                                                                queries=_saved_q,
                                                            )
                                                            if _usage:
                                                                _usage["edge_utility"] = _edge_utility_or_error(
                                                                    _q_text_gu, _resp_text_gu, _gu_rag_cfg, _gu_by_name[_gu_rag_name],
                                                                    _agent_data_gu, _usage.get("graph"), st.session_state.session)
                                                            _gu_out[_gu_rag_name] = _usage or {"error": "analyze_graph_usage returned None"}
                                                        except Exception as _gu_e:
                                                            _gu_out[_gu_rag_name] = {"error": str(_gu_e)}
                                                    _ak_analytics_dict["graph_utility"] = _gu_out
                                                    # Persist immediately so the render pass on the
                                                    # next rerun picks it up alongside analytics_dict.
                                                    _ak_session.set_analytics_history(_ak_k, _ak_k2, _ak_analytics_dict)
                                                # ---- Vector branch: existing scatter analyzer (background) ----
                                                if _ak_vec_refs:
                                                    _ak_refs_local = list(_ak_vec_refs)
                                                    _ak_persona_resolved = _resolve_persona_for_analytics(
                                                        _ak_agent_file, v2.get("setting") or {})
                                                    _ak_exec_info_resolved = {
                                                        "SERVICE_INFO": dict(st.session_state.web_service),
                                                        "USER_INFO":    dict(st.session_state.web_user),
                                                    }
                                                    _ak_query_points = _build_query_points(
                                                        v2, _ak_session, _ak_k, _ak_k2)
                                                    def _run_ak():
                                                        result = dmva.analytics_knowledge(
                                                            _ak_agent_file, ref_timestamp, _ak_title, _ak_refs_local,
                                                            _ak_folder, _ak_mode, _ak_dim,
                                                            persona=_ak_persona_resolved,
                                                            exec_info=_ak_exec_info_resolved,
                                                            query_points=_ak_query_points,
                                                        )
                                                        _ak_analytics_dict["knowledge_utility"] = result
                                                        _ak_session.set_analytics_history(_ak_k, _ak_k2, _ak_analytics_dict)
                                                    _run_bg_task("knowledge", f"Analyzing knowledge utility ({_ak_k}_{_ak_k2})", _run_ak)
                                                st.rerun()
                                    if "compare_agents" in analytics_dict:
                                        chat_expander_compare = st.expander("Analytics Results - Compare Agents")
                                        with chat_expander_compare:
                                            compare_agents = analytics_dict["compare_agents"]
                                            def _cmp_label(_i, _ag):
                                                _base = f"{_i+1}: {_ag['compare_agent']['agent_file']} ({_ag['compare_agent']['model_name']})"
                                                _excl_k = _ag['compare_agent'].get('excluded_knowledge') or []
                                                _excl_b = _ag['compare_agent'].get('excluded_book') or []
                                                _tags = []
                                                if _excl_k:
                                                    _tags.append(f"-K:{','.join(_excl_k)}")
                                                if _excl_b:
                                                    _tags.append(f"-B:{','.join(_excl_b)}")
                                                return _base + (f" [{' / '.join(_tags)}]" if _tags else "")
                                            compare_agent_labels = [_cmp_label(i, ag) for i, ag in enumerate(compare_agents)]
                                            selected_compare_idx = st.selectbox(
                                                "Select Compare Agent Result:",
                                                range(len(compare_agents)),
                                                format_func=lambda idx: compare_agent_labels[idx],
                                                key=f"compare_agent_select_{k}_{k2}"
                                            )
                                            compare_agent = compare_agents[selected_compare_idx]
                                            compare_agent_info = compare_agent["compare_agent"]
                                            compare_timestamp = compare_agent_info["timestamp"] if "timestamp" in compare_agent_info else ref_timestamp
                                            compare_agent_file = compare_agent_info["agent_file"]
                                            st.markdown(f"Agent: {compare_agent_file}")
                                            st.markdown(f"Model: {compare_agent_info['model_name']}")
                                            _cmp_excl_k_view = compare_agent_info.get('excluded_knowledge') or []
                                            _cmp_excl_b_view = compare_agent_info.get('excluded_book') or []
                                            if _cmp_excl_k_view:
                                                st.markdown(f"Excluded KNOWLEDGE: `{', '.join(_cmp_excl_k_view)}`")
                                            if _cmp_excl_b_view:
                                                st.markdown(f"Excluded BOOK: `{', '.join(_cmp_excl_b_view)}`")
                                            st.markdown(f"Diff: {compare_agent_info['diff']}")
                                            if st.session_state.allowed_analytics_knowledge:
                                                if "knowledge_rag" in compare_agent_info:
                                                    if compare_agent_info["knowledge_rag"]: #and "knowledge_utility" not in compare_agent_info:
                                                        ak_compare_col1, ak_compare_col2, ak_compare_col3 = st.columns(3)
                                                        st.session_state.analytics_knowledge_mode_compare = ak_compare_col2.radio("Analytics Knowledge Mode:", ["Default", "Norm(All)", "Norm(Group)"], index=1, key=f"akmode_compare_{k}_{k2}")
                                                        st.session_state.analytics_dimension_mode_compare["method"] = ak_compare_col3.radio("Dimension Reduction:", ["PCA", "t-SNE"], index=0, key=f"drmode_compare_{k}_{k2}")
                                                        st.session_state.analytics_dimension_mode_compare["params"] = {}
                                                        if st.session_state.analytics_dimension_mode_compare["method"] == "t-SNE":
                                                            st.session_state.analytics_dimension_mode_compare["params"]["perplexity"] = ak_compare_col3.number_input(label="t-SNE Perplexity:", value=40, step=1, format="%d", key=f"tsne_perplexity_compare_{k}_{k2}")
                                                        if ak_compare_col1.button("Analytics Results - Knowledge Utility", key=f"knowledgeUtil_btn{k}_{k2}_compare{selected_compare_idx}", disabled=bool(st.session_state._bg_task)):
                                                            _cak_title = f"{k}-{k2}-{st.session_state.session.session_id}_compare{selected_compare_idx}"
                                                            _cak_refs = [_p for _p in (dmu.parse_log_template(rd) for rd in compare_agent_info["knowledge_rag"]["knowledge_ref"]) if "similarity_Q" in _p]
                                                            _cak_agent_file = compare_agent_file
                                                            _cak_timestamp = compare_timestamp
                                                            _cak_folder = st.session_state.session.session_analytics_folder_path
                                                            _cak_mode = st.session_state.analytics_knowledge_mode_compare
                                                            _cak_dim = dict(st.session_state.analytics_dimension_mode_compare)
                                                            _cak_idx = selected_compare_idx
                                                            _cak_analytics_dict = analytics_dict
                                                            _cak_k, _cak_k2 = k, k2
                                                            _cak_session = st.session_state.session
                                                            _cak_persona_resolved = _resolve_persona_for_analytics(
                                                                _cak_agent_file, compare_agent_info or {})
                                                            _cak_exec_info_resolved = {
                                                                "SERVICE_INFO": dict(st.session_state.web_service),
                                                                "USER_INFO":    dict(st.session_state.web_user),
                                                            }
                                                            def _run_cak():
                                                                result = dmva.analytics_knowledge(
                                                                    _cak_agent_file, _cak_timestamp, _cak_title, _cak_refs,
                                                                    _cak_folder, _cak_mode, _cak_dim,
                                                                    persona=_cak_persona_resolved,
                                                                    exec_info=_cak_exec_info_resolved,
                                                                )
                                                                _cak_analytics_dict["compare_agents"][_cak_idx]["compare_agent"]["knowledge_utility"] = result
                                                                _cak_session.set_analytics_history(_cak_k, _cak_k2, _cak_analytics_dict)
                                                            _run_bg_task("knowledge", f"Analyzing knowledge utility ({_cak_k}_{_cak_k2}_compare{_cak_idx})", _run_cak)
                                                            st.rerun()
                                            st.markdown("")
                                            st.markdown(compare_agent_info["response"].replace("\n", "<br>"), unsafe_allow_html=True)
                                            st.markdown("")
                                            st.markdown(f"**Compare Text:** {compare_agent['compare_text']['compare_model_name']}")
                                            st.markdown(compare_agent["compare_text"]["text"].replace("\n", "<br>"), unsafe_allow_html=True)
                                            st.markdown("")
                                            if st.session_state.allowed_analytics_knowledge:
                                                if "knowledge_utility" in compare_agent_info:
                                                    chat_expander_analytics_compare = st.expander("Analytics Results - Knowledge Utility")
                                                    with chat_expander_analytics_compare:
                                                        compare_similarity_utility_dict = compare_agent_info["knowledge_utility"]["similarity_utility"]
                                                        st.markdown("**knowledge Utility:**")
                                                        st.markdown(", ".join(f"{k}: {v}" for k, v in compare_similarity_utility_dict.items()))
                                                        if "image_files" in compare_agent_info["knowledge_utility"]:
                                                            image_files = compare_agent_info["knowledge_utility"]["image_files"]
                                                            ext_for = lambda k: "csv" if "csv" in k else "png"
                                                            _ku_seq, _ku_sub = k, _an_sub
                                                            rag_to_files = {
                                                                rag: {lk: _resolve_ku_file(st.session_state.session.session_analytics_folder_path, _ku_seq, _ku_sub, v, lk, rag) for lk, v in image_files.items()}
                                                                for rag in sorted({os.path.splitext(f)[0].rsplit("_", 1)[-1] for v in image_files.values() for f in v})
                                                            }
                                                            # Compare-side PageIndex tree support, same as the main side.
                                                            _cmp_kbu_agent_data = dmu.read_json_file(compare_agent_file, agent_folder_path) or {}
                                                            _cmp_kbu_rag_defs = {
                                                                _r.get("RAG_NAME"): _r
                                                                for _r in ((_cmp_kbu_agent_data.get("KNOWLEDGE") or []) + (_cmp_kbu_agent_data.get("BOOK") or []))
                                                                if _r.get("RAG_NAME")
                                                            }
                                                            for rag_category, files in rag_to_files.items():
                                                                _cmp_rag_def_here = _cmp_kbu_rag_defs.get(rag_category)
                                                                _cmp_is_pi = bool(_cmp_rag_def_here and _cmp_rag_def_here.get("RETRIEVER") == "PageIndex")
                                                                if _cmp_is_pi:
                                                                    import DigiM_AgentPerformanceExplorer as _ape_ku_cmp
                                                                    _cmp_pi_refs = [
                                                                        _p for _p in (dmu.parse_log_template(_rd) for _rd in (compare_agent_info.get("knowledge_rag", {}).get("knowledge_ref") or []))
                                                                        if _p.get("rag") == rag_category and "similarity_Q" in _p
                                                                    ]
                                                                    _cmp_pi_agg = _ape_ku_cmp.aggregate_chunk_refs(
                                                                        [{"knowledge_refs": _cmp_pi_refs, "timestamp": ""}]
                                                                    )
                                                                    _render_ape_pageindex_tree(_cmp_rag_def_here, rag_category, _cmp_pi_agg.get(rag_category, {}))
                                                                else:
                                                                    st_scatter01, st_scatter02 = st.columns(2)
                                                                    if files.get("scatter_plot_file_ref"):
                                                                        _show_image(st_scatter01, st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_ref"])
                                                                    if files.get("scatter_plot_file_category"):
                                                                        _show_image(st_scatter02, st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_category"])
                                                                    with st.expander(f"Coordinate - {rag_category}"):
                                                                        rag_rank_df = pd.read_csv(st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_csv"])
                                                                        if 'category_color' in rag_rank_df.columns:
                                                                            display_items = ["id", "title", "create_date", "X1", "X2", "category_color", "category_sum", "category", "db", "value_text"]
                                                                            display_items = [c for c in display_items if c in rag_rank_df.columns]
                                                                        else:
                                                                            display_items = ["id", "title", "create_date", "X1", "X2", "value_text"]
                                                                        rag_rank_df = rag_rank_df[display_items]
                                                                        st.dataframe(rag_rank_df)
                                                                # Per-chunk similarity_Q vs similarity_A bar —
                                                                # shared by ChromaDB and PageIndex branches.
                                                                if files.get("similarity_plot_file"):
                                                                    _show_image(st, st.session_state.session.session_analytics_folder_path + files["similarity_plot_file"])
                                                                for ak_dict in compare_agent_info["knowledge_utility"]["similarity_rank"][rag_category]:
                                                                    st.markdown(ak_line(ak_dict))

                                    if st.session_state.allowed_analytics_knowledge:
                                        # Graph Utility results (Retrieval / Generation views)
                                        # rendered inside the same "Analytics Results - Knowledge
                                        # Utility" expander so the single button drives both types.
                                        if "graph_utility" in analytics_dict or "knowledge_utility" in analytics_dict:
                                            chat_expander_analytics = st.expander("Analytics Results - Knowledge Utility")
                                            # Resolve the agent's KNOWLEDGE (+ BOOK) RAG_NAME order so both
                                            # Graph and Vector sections render in the order defined in the
                                            # agent JSON (e.g. Identity → Experience → Style → Opinion) —
                                            # not dict-insertion / alphabetical.
                                            _ku_agent_file = (v2.get("setting") or {}).get("agent_file", "")
                                            _ku_agent_data = dmu.read_json_file(_ku_agent_file, agent_folder_path) if _ku_agent_file else {}
                                            _ku_rag_order = [
                                                _kk.get("RAG_NAME")
                                                for _kk in (_ku_agent_data.get("KNOWLEDGE") or []) + (_ku_agent_data.get("BOOK") or [])
                                                if _kk.get("RAG_NAME")
                                            ]
                                            def _ku_order_key(_name):
                                                try:
                                                    return _ku_rag_order.index(_name)
                                                except ValueError:
                                                    return len(_ku_rag_order) + hash(_name) % 1000
                                            with chat_expander_analytics:
                                                _gu_result_main = analytics_dict.get("graph_utility") or {}
                                                # ---- All-DB score summary (top of the expander) ----
                                                # Vector RAGs: reuse the existing similarity_utility score.
                                                # Graph RAGs: relation utilization (share of the injected,
                                                # judgeable relations the answer used).
                                                try:
                                                    _vec_scores_top = ((analytics_dict.get("knowledge_utility") or {})
                                                                        .get("similarity_utility") or {})
                                                    _gu_scores_top = {}
                                                    for _rn_top, _u_top in _gu_result_main.items():
                                                        if not _u_top or _u_top.get("error"):
                                                            continue
                                                        _gu_scores_top[_rn_top] = ((_u_top.get("edge_utility") or {})
                                                                                   .get("utilization"))
                                                    if _vec_scores_top or _gu_scores_top:
                                                        st.markdown("**Knowledge Utility (all-DB scores)**", unsafe_allow_html=True)
                                                        # Preserve KNOWLEDGE + BOOK declaration order (falls
                                                        # back to insertion order for RAGs not in that list).
                                                        _seen_top = set()
                                                        _rows_top = []
                                                        for _rn in _ku_rag_order:
                                                            if _rn in _vec_scores_top:
                                                                _rows_top.append(("Vector", _rn, _vec_scores_top[_rn]))
                                                                _seen_top.add(_rn)
                                                            elif _rn in _gu_scores_top:
                                                                _rows_top.append(("Graph", _rn, _gu_scores_top[_rn]))
                                                                _seen_top.add(_rn)
                                                        for _rn, _v in _vec_scores_top.items():
                                                            if _rn not in _seen_top:
                                                                _rows_top.append(("Vector", _rn, _v))
                                                                _seen_top.add(_rn)
                                                        for _rn, _v in _gu_scores_top.items():
                                                            if _rn not in _seen_top:
                                                                _rows_top.append(("Graph", _rn, _v))
                                                        _lines_top = []
                                                        for _kind, _rn, _v in _rows_top:
                                                            if _kind == "Graph":
                                                                # None: analysed before relation utility existed,
                                                                # or no injected relation could be judged.
                                                                _s = "N/A" if _v is None else f"{_v:.3f}"
                                                                _lines_top.append(f"**{_rn}** (Graph): {_s}")
                                                            else:
                                                                _lines_top.append(f"**{_rn}**: {_v}")
                                                        st.markdown(" ／ ".join(_lines_top), unsafe_allow_html=True)
                                                        st.markdown("---")
                                                except Exception as _sum_e:
                                                    st.caption(f"_(summary render failed: {_sum_e})_")
                                                for _gu_rag_name, _gu_usage in sorted(_gu_result_main.items(), key=lambda kv: _ku_order_key(kv[0])):
                                                    st.markdown(f"### {_gu_rag_name} (Graph)")
                                                    if not _gu_usage or _gu_usage.get("error"):
                                                        st.warning(f"Graph usage analysis failed ({_gu_rag_name}): {(_gu_usage or {}).get('error', 'unknown error')}")
                                                        continue
                                                    try:
                                                        import DigiM_GraphUtility as _dgu_main
                                                        # Vertical layout: (1) seed-generation trace (expander),
                                                        # (2) unified-view SVG + PNG download + seed chips,
                                                        # (3) Node / edge HTML tables (state colors + bold)
                                                        _prov_html = _dgu_main.seed_provenance_html(_gu_usage)
                                                        if _prov_html:
                                                            _seed_n = len(_gu_usage.get("seed_names") or [])
                                                            _q_n = len(_gu_usage.get("queries") or [])
                                                            with st.expander(
                                                                f"Seed generation trace  (final seeds {_seed_n} / queries {_q_n})",
                                                                expanded=False,
                                                            ):
                                                                st.markdown(_prov_html, unsafe_allow_html=True)
                                                        # Per-DB Recall — nodes only. Numerator = coloured
                                                        # nodes that were also retrieved (blue/skyblue),
                                                        # denominator = every node used in the answer
                                                        # (blue/skyblue + red). Edge recall is intentionally
                                                        # dropped from the headline.
                                                        _scores_this = _dgu_main.graph_recall_scores(_gu_usage)
                                                        def _fmt(_x):
                                                            return "N/A" if _x is None else f"{_x:.3f}"
                                                        _num = _scores_this['output_node_count'] - _scores_this['missed_node_count']
                                                        _den = _scores_this['output_node_count']
                                                        st.markdown(
                                                            f"**Recall** = **{_fmt(_scores_this['node_recall'])}** "
                                                            f"（分子: 検索でも認識したノード {_num} / 分母: 回答に用いたノード {_den}）",
                                                            unsafe_allow_html=True,
                                                        )
                                                        _gu_header_cols = st.columns([2, 2])
                                                        _gu_header_cols[0].markdown("**Knowledge Graph utilisation (unified view)**", unsafe_allow_html=True)
                                                        # Sensitive-name safety: default is "hover" so an
                                                        # Identity DB (which may hold personal / niche terms)
                                                        # doesn't display its labels during demos.
                                                        #   hover   — nothing shown; mouse-over reveals one label
                                                        #   colored — labels only on colored (used-in-retrieval /
                                                        #             used-in-output) nodes and edges
                                                        #   all     — every node/edge label shown
                                                        _gu_label_opts = ["hover", "colored", "all"]
                                                        _gu_label_mode = _gu_header_cols[1].selectbox(
                                                            "Labels",
                                                            _gu_label_opts,
                                                            index=_gu_label_opts.index(
                                                                st.session_state.get("gu_label_mode", "hover")),
                                                            key=f"gu_label_mode_sel_{_gu_rag_name}_{k}_{k2}",
                                                            help="hover: nothing shown; mouse-over to reveal one. colored: label only coloured nodes/edges. all: every node, plus the coloured edges. PNG export follows this setting.",
                                                        )
                                                        st.session_state["gu_label_mode"] = _gu_label_mode
                                                        st.markdown(
                                                            _dgu_main.unified_legend_html(),
                                                            unsafe_allow_html=True,
                                                        )
                                                        _gu_svg = _dgu_main.render_unified_svg(
                                                            _gu_usage, show_legend=False, label_mode=_gu_label_mode)
                                                        st.markdown(_gu_svg, unsafe_allow_html=True)
                                                        # Inline SVG travels straight into the HTML export, so the
                                                        # saved page keeps the graph crisp and zoomable.
                                                        download_data.append({"role": "analytics",
                                                                              "content": f"##### {_gu_rag_name} (Knowledge Graph)"})
                                                        download_data.append({"role": "analytics", "html": _gu_svg})
                                                        # Seeds horizontal chip row + PNG download button
                                                        _chip_html = _dgu_main.seeds_chip_html(_gu_usage)
                                                        if _chip_html:
                                                            st.markdown(_chip_html, unsafe_allow_html=True)
                                                        try:
                                                            _png_bytes = _dgu_main.render_unified_png(_gu_usage, label_mode=_gu_label_mode)
                                                            from datetime import datetime as _dt_dl
                                                            _dl_stamp = _dt_dl.now().strftime("%Y%m%d_%H%M%S")
                                                            st.download_button(
                                                                "📥 Download PNG",
                                                                data=_png_bytes,
                                                                file_name=f"graph_utility_{_gu_rag_name}_{_dl_stamp}.png",
                                                                mime="image/png",
                                                                key=f"gu_png_{_gu_rag_name}_{_dl_stamp}",
                                                            )
                                                        except Exception as _png_e:
                                                            st.caption(f"_(PNG generation failed: {_png_e})_")
                                                        # Per injected relation: how close the question and
                                                        # the answer each come to it.
                                                        _eu = _gu_usage.get("edge_utility")
                                                        if _eu and not _eu.get("error"):
                                                            st.markdown("**Relation utility: question vs answer**", unsafe_allow_html=True)
                                                            _eu_sum = _dgu_main.edge_utility_summary_md(_eu)
                                                            st.markdown(_eu_sum, unsafe_allow_html=True)
                                                            st.markdown(_dgu_main.edge_utility_legend_html(), unsafe_allow_html=True)
                                                            _eu_svg = _dgu_main.render_edge_utility_svg(_eu)
                                                            st.markdown(_eu_svg, unsafe_allow_html=True)
                                                            try:
                                                                from datetime import datetime as _dt_eu
                                                                st.download_button(
                                                                    "📥 Download PNG",
                                                                    data=_dgu_main.render_edge_utility_png(_eu),
                                                                    file_name=f"relation_utility_{_gu_rag_name}_{_dt_eu.now():%Y%m%d_%H%M%S}.png",
                                                                    mime="image/png",
                                                                    key=f"eu_png_{_gu_rag_name}_{k}_{k2}",
                                                                )
                                                            except Exception as _eu_png_e:
                                                                st.caption(f"_(PNG generation failed: {_eu_png_e})_")
                                                            download_data.append({"role": "analytics",
                                                                                  "content": f"##### {_gu_rag_name} (Relation utility)\n\n{_eu_sum}"})
                                                            download_data.append({"role": "analytics", "html": _eu_svg})
                                                            with st.expander(f"Scored relations ({_eu.get('injected', 0)})", expanded=False):
                                                                st.dataframe(pd.DataFrame(_dgu_main.edge_utility_rows(_eu)),
                                                                             hide_index=True, use_container_width=True)
                                                        elif _eu:
                                                            st.warning(f"Relation utility failed ({_gu_rag_name}): {_eu['error']}")
                                                        else:
                                                            st.caption("Run Knowledge Utility again to add the question-vs-answer comparison per relation.")
                                                        _tbl_html = _dgu_main.unified_usage_tables_html(_gu_usage)
                                                        with st.expander("Nodes (colored by state; seeds underlined)", expanded=False):
                                                            st.markdown(_tbl_html["nodes_html"], unsafe_allow_html=True)
                                                        with st.expander("Edges", expanded=False):
                                                            st.markdown(_tbl_html["edges_html"], unsafe_allow_html=True)
                                                        _missed_n_main = len(_gu_usage.get("missed_nodes") or [])
                                                        _missed_e_main = len(_gu_usage.get("missed_edges") or [])
                                                        if _missed_n_main or _missed_e_main:
                                                            st.warning(
                                                                f"Red = surfaced in the output but not retrieved: "
f"nodes {_missed_n_main} / edges {_missed_e_main}."
                                                                " Consider tuning HOPS / EDGE_LIMIT / FANOUT_LIMIT / seed dictionary."
                                                            )
                                                    except Exception as _gu_render_e:
                                                        st.warning(f"Graph render failed ({_gu_rag_name}): {_gu_render_e}")
                                        if "knowledge_utility" in analytics_dict:
                                            with chat_expander_analytics:
                                                similarity_utility_dict = analytics_dict["knowledge_utility"]["similarity_utility"]
                                                st.markdown("**knowledge Utility:**")
                                                st.markdown(", ".join(f"{k}: {v}" for k, v in similarity_utility_dict.items()))
                                                # Resolve KNOWLEDGE_INTERPRET support agent for this entry's parent agent
                                                _ki_parent_agent = v2.get("setting", {}).get("agent_file", "")
                                                _ki_parent_data = dmu.read_json_file(_ki_parent_agent, agent_folder_path) if _ki_parent_agent else {}
                                                _ki_agent_file = (
                                                    (_ki_parent_data.get("SUPPORT_AGENT", {}) or {}).get("KNOWLEDGE_INTERPRET")
                                                    or "agent_57KnowledgeInterpret.json"
                                                )
                                                _ki_user_query = (v2.get("prompt", {}).get("query", {}) or {}).get("input", "") or ""
                                                _ki_ai_response = dmu.answer_body((v2.get("response", {}) or {}).get("text", "") or "")
                                                _ki_interp = analytics_dict["knowledge_utility"].setdefault("llm_interpretation", {})

                                                if "image_files" in analytics_dict["knowledge_utility"]:
                                                    image_files = analytics_dict["knowledge_utility"]["image_files"]
                                                    ext_for = lambda k: "csv" if "csv" in k else "png"
                                                    # Sort by the agent JSON's KNOWLEDGE order (falls back
                                                    # to alphabetical for unknown names).
                                                    rag_categories = sorted(similarity_utility_dict.keys(),
                                                                            key=_ku_order_key)
                                                    _ku_seq, _ku_sub = k, _an_sub
                                                    rag_to_files = {
                                                        rag: {lk: _resolve_ku_file(st.session_state.session.session_analytics_folder_path, _ku_seq, _ku_sub, v, lk, rag) for lk, v in image_files.items()}
                                                        #for rag in sorted({os.path.splitext(f)[0].rsplit("_", 1)[-1] for v in image_files.values() for f in v})
                                                        for rag in rag_categories
                                                    }

                                                    # Helper closures bound to this (k, k2, analytics_dict, session) context
                                                    _ki_base = st.session_state.session.session_analytics_folder_path
                                                    def _ki_build_section(_rag, _files):
                                                        return {
                                                            "RAGName": _rag,
                                                            "SimilarityUtility": {_rag: similarity_utility_dict.get(_rag)},
                                                            "InventoryCsvPath": (_ki_base + _files["scatter_plot_file_csv"]) if _files.get("scatter_plot_file_csv") else None,
                                                            "SelectedDocs": analytics_dict["knowledge_utility"]["similarity_rank"].get(_rag, []) or [],
                                                            "ImagePaths": [
                                                                _ki_base + _files[_lk]
                                                                for _lk in ("scatter_plot_file_ref", "scatter_plot_file_category", "similarity_plot_file")
                                                                if _files.get(_lk)
                                                            ],
                                                        }
                                                    def _ki_run_interpret(_target_rag_key, _sections):
                                                        # Background-safe values
                                                        _bg_svc = dict(st.session_state.web_service)
                                                        _bg_usr = dict(st.session_state.web_user)
                                                        _bg_sid = st.session_state.session.session_id
                                                        _bg_sname = st.session_state.session.session_name
                                                        _bg_k, _bg_k2 = k, k2
                                                        _bg_analytics = analytics_dict
                                                        _bg_session = st.session_state.session
                                                        _bg_agent_file = _ki_agent_file
                                                        _bg_query, _bg_resp = _ki_user_query, _ki_ai_response
                                                        def _bg_fn():
                                                            _, _, _interp_text, _model, _, _ = dmt.call_function_by_name(
                                                                _bg_svc, _bg_usr, "knowledge_utility_interpret",
                                                                _bg_sid, _bg_sname, _bg_agent_file, "", [],
                                                                {"UserQuery": _bg_query, "AIResponse": _bg_resp,
                                                                 "Sections": _sections, "UseImages": True})
                                                            _bg_analytics["knowledge_utility"].setdefault("llm_interpretation", {})[_target_rag_key] = {
                                                                "text": _interp_text,
                                                                "model": _model,
                                                                "timestamp": str(datetime.now()),
                                                                "agent_file": _bg_agent_file,
                                                            }
                                                            _bg_session.set_analytics_history(_bg_k, _bg_k2, _bg_analytics)
                                                        _run_bg_task("knowledge_interpret",
                                                                     f"Interpreting Knowledge Utility ({_target_rag_key})",
                                                                     _bg_fn)
                                                        st.rerun()

                                                    # "Interpret All DBs" — top-level button
                                                    _ki_all_col1, _ki_all_col2 = st.columns([1, 3])
                                                    if _ki_all_col1.button("Interpret All DBs with LLM",
                                                                            key=f"ki_all_btn_{k}_{k2}",
                                                                            disabled=bool(st.session_state._bg_task)):
                                                        _all_sections = [_ki_build_section(_r, _f) for _r, _f in rag_to_files.items()]
                                                        _ki_run_interpret("_all", _all_sections)
                                                    if "_all" in _ki_interp:
                                                        with st.expander(f"LLM Interpretation (All DBs) — model: {_ki_interp['_all'].get('model','')}", expanded=True):
                                                            st.markdown(_ki_interp["_all"].get("text", ""))
                                                            st.caption(f"generated: {_ki_interp['_all'].get('timestamp','')}")

                                                    # Pre-load this turn's agent RAG defs so the loop can swap the
                                                    # (empty) scatter for a Page Tree on any PageIndex RAG.
                                                    _kbu_agent_data = dmu.read_json_file(v2.get("setting", {}).get("agent_file", ""), agent_folder_path) or {}
                                                    _kbu_rag_defs = {
                                                        _r.get("RAG_NAME"): _r
                                                        for _r in ((_kbu_agent_data.get("KNOWLEDGE") or []) + (_kbu_agent_data.get("BOOK") or []))
                                                        if _r.get("RAG_NAME")
                                                    }
                                                    for rag_category, files in rag_to_files.items():
                                                        st.markdown(f"### {rag_category}")
                                                        download_data.append({"role": "analytics",
                                                                              "content": f"##### {rag_category}"})
                                                        _rag_def_here = _kbu_rag_defs.get(rag_category)
                                                        _is_pi_render = bool(_rag_def_here and _rag_def_here.get("RETRIEVER") == "PageIndex")
                                                        if _is_pi_render:
                                                            import DigiM_AgentPerformanceExplorer as _ape_ku
                                                            _pi_refs = [
                                                                _p for _p in (dmu.parse_log_template(_rd) for _rd in v2["response"]["reference"]["knowledge_rag"])
                                                                if _p.get("rag") == rag_category and "similarity_Q" in _p
                                                            ]
                                                            _pi_agg = _ape_ku.aggregate_chunk_refs(
                                                                [{"knowledge_refs": _pi_refs, "timestamp": ""}]
                                                            )
                                                            _pi_png = _render_ape_pageindex_tree(
                                                                _rag_def_here, rag_category,
                                                                _pi_agg.get(rag_category, {}), return_png=True)
                                                            if _pi_png:
                                                                download_data.append({"role": "analytics", "png_bytes": _pi_png})
                                                        else:
                                                            st_scatter01, st_scatter02 = st.columns(2)
                                                            if files.get("scatter_plot_file_ref"):
                                                                _show_image(st_scatter01, st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_ref"])
                                                                download_data.append({"role": "analytics", "image": st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_ref"]})
                                                            if files.get("scatter_plot_file_category"):
                                                                _show_image(st_scatter02, st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_category"])
                                                                download_data.append({"role": "analytics", "image": st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_category"]})
                                                            if files.get("scatter_plot_file_csv"):
                                                                with st.expander(f"Coordinate - {rag_category}"):
                                                                    rag_rank_df = pd.read_csv(st.session_state.session.session_analytics_folder_path + files["scatter_plot_file_csv"])
                                                                    if 'category_color' in rag_rank_df.columns:
                                                                        display_items = ["id", "title", "create_date", "X1", "X2", "category_color", "category_sum", "category", "db", "value_text"]
                                                                        display_items = [c for c in display_items if c in rag_rank_df.columns]
                                                                    else:
                                                                        display_items = ["id", "title", "create_date", "X1", "X2", "value_text"]
                                                                    rag_rank_df = rag_rank_df[display_items]
                                                                    st.dataframe(rag_rank_df)
                                                        # Per-chunk similarity_Q vs similarity_A bar — useful for
                                                        # ChromaDB AND PageIndex alike (the chart is generated for
                                                        # every group in analytics_knowledge), so render it after
                                                        # whichever scatter/tree branch ran above.
                                                        if files.get("similarity_plot_file"):
                                                            _show_image(st, st.session_state.session.session_analytics_folder_path + files["similarity_plot_file"])
                                                            download_data.append({"role": "analytics", "image": st.session_state.session.session_analytics_folder_path + files["similarity_plot_file"]})
                                                        _ctx_turn = st.session_state.session.chat_history_dict.get(str(k))
                                                        if _rag_def_here and _rag_def_here.get("RETRIEVER") == "AgentSearch":
                                                            _render_agent_search_context(v2, rag_category, _rag_def_here, _ctx_turn)
                                                        elif not _rag_def_here:
                                                            # Not in KNOWLEDGE/BOOK: a query generator's block (ADD_TO_CONTEXT)
                                                            _render_query_generator_context(v2, rag_category, _ctx_turn)
                                                        _ak_lines = []
                                                        for ak_dict in analytics_dict["knowledge_utility"]["similarity_rank"][rag_category]:
                                                            st.markdown(ak_line(ak_dict))
                                                            _ak_lines.append(ak_line(ak_dict))
                                                        if _ak_lines:
                                                            download_data.append({"role": "analytics",
                                                                                  "content": "\n\n".join(_ak_lines)})
                                                        # Per-DB "Interpret with LLM" button + existing result
                                                        _ki_col1, _ki_col2 = st.columns([1, 3])
                                                        if _ki_col1.button(f"Interpret '{rag_category}' with LLM",
                                                                            key=f"ki_btn_{rag_category}_{k}_{k2}",
                                                                            disabled=bool(st.session_state._bg_task)):
                                                            _section = _ki_build_section(rag_category, files)
                                                            _ki_run_interpret(rag_category, [_section])
                                                        if rag_category in _ki_interp:
                                                            with st.expander(f"LLM Interpretation ({rag_category}) — model: {_ki_interp[rag_category].get('model','')}", expanded=True):
                                                                st.markdown(_ki_interp[rag_category].get("text", ""))
                                                                st.caption(f"generated: {_ki_interp[rag_category].get('timestamp','')}")

            # Chat-history logical-delete setting
            if st.checkbox(f"Delete(seq:{k})", key="del_chat_seq"+k):
                st.session_state.seq_memory.append(k)

            # Exclude from memory references only (display remains). Persist on toggle change.
            _seq_setting = v.get("SETTING", {})
            _mem_off_now = (_seq_setting.get("MEMORY_FLG", "Y") == "N")
            _mem_off_new = st.checkbox(f"Memory Off(seq:{k})", value=_mem_off_now,
                                       key="mem_off_chat_seq"+k,
                                       help="When ON, this seq stays visible but is excluded from the LLM's conversation memory")
            if _mem_off_new != _mem_off_now:
                st.session_state.session.chg_seq_memory_flg(k, "N" if _mem_off_new else "Y")
                st.rerun()

    if _t_baton is not None:
        _perf_add("t_analytics", _t_baton)
    _perf_mark("history")
    if st.session_state.session_user_id == st.session_state.user_id:
        # File uploader (after run completion, increment the key to re-instantiate the widget -> clear attachments)
        uploaded_files = st.file_uploader(
            "Attached Files:",
            type=["txt", "vtt", "csv", "json", "pdf", "md", "html", "htm", "docx", "xlsx", "pptx", "jpg", "jpeg", "png", "mp3"]
                 + [e.lstrip(".") for e in dmu.CODE_FILE_EXTS],
            accept_multiple_files=True,
            key=f"file_upload_{st.session_state.file_uploader_key}",
        )
        st.session_state.uploaded_files = uploaded_files
        show_uploaded_files_widget(st.session_state.uploaded_files)

        # Include Query: shown only when the previous seq ran multi-persona.
        # Kept outside the settings expander since it's a conditional toggle
        # that appears only when relevant.
        def _prev_seq_is_multi_persona():
            try:
                _hist = st.session_state.session.chat_history_active_dict or {}
                if not _hist:
                    return False
                _max_seq = max(_hist.keys(), key=int)
                _seq_block = _hist.get(_max_seq, {})
                if _seq_block.get("SETTING", {}).get("MEMORY_FLG") == "N":
                    return True
                _sub_seqs = [k for k in _seq_block.keys() if k != "SETTING"]
                if len(_sub_seqs) >= 2:
                    _persona_count = sum(
                        1 for k in _sub_seqs
                        if _seq_block.get(k, {}).get("setting", {}).get("persona_id")
                    )
                    if _persona_count >= 2:
                        return True
                return False
            except Exception:
                return False

        if _prev_seq_is_multi_persona():
            st.session_state.include_query = st.checkbox(
                "Include Query (include previous personas' responses)",
                value=st.session_state.get("include_query", False),
                help="When ON, embed each persona's full response from the previous seq at the head of the next turn's input.",
            )
        else:
            st.session_state.include_query = False

        # ==== Consolidated Conversation Settings expander ==================
        # Everything that used to live scattered across the top (Time / Exec /
        # RAG) and the middle section (Web Search / Book / output toggles /
        # Personality Override / User Memory / Session Summary / Situation /
        # Skills) collapses into a single expander so the chat log dominates
        # the viewport by default.
        if st.session_state.get("allowed_conversation_settings", True):
            with st.expander("Conversation Settings", expanded=False):
                # --- Row 1: Streaming / Memory Use / Save Digest / Private Mode ---
                _r1 = st.columns(4)
                st.session_state.stream_mode  = _r1[0].checkbox("Streaming Mode", value=st.session_state.stream_mode)
                st.session_state.memory_use   = _r1[1].checkbox("Memory Use",     value=st.session_state.memory_use)
                st.session_state.save_digest  = _r1[2].checkbox("Save Digest",    value=st.session_state.save_digest)
                st.session_state.private_mode = _r1[3].checkbox("Private Mode",   value=st.session_state.private_mode)
                # Memory Similarity is intentionally disabled — expensive per-turn
                # cosine vs every memory entry; kept as commented-out reference:
                # st.session_state.memory_similarity = st.checkbox("Memory Similarity", value=st.session_state.memory_similarity)

                # --- Row 2: RAG Query Gen / Meta Search ---
                _r2 = st.columns(2)
                st.session_state.RAG_query_gene = _r2[0].checkbox("RAG Query Gen", value=st.session_state.RAG_query_gene)
                st.session_state.meta_search    = _r2[1].checkbox("Meta Search",   value=st.session_state.meta_search)

                # --- Row 3: Thinking Mode / Magic Word (+ Thinking subsettings) ---
                _r3 = st.columns(2)
                st.session_state.thinking_mode   = _r3[0].checkbox("Thinking Mode", value=st.session_state.thinking_mode)
                st.session_state.magic_word_use  = _r3[1].checkbox("Magic Word",    value=st.session_state.magic_word_use)
                if st.session_state.thinking_mode:
                    # Options are filtered by the currently-loaded agent's
                    # capability: hide Books when the agent has no BOOK,
                    # hide Skills when the agent declares none. Habit /
                    # RAG Query / Web Search are always relevant.
                    _thinking_options = ["Habit", "Web Search", "RAG Query"]
                    _ad = st.session_state.agent_data or {}
                    if _ad.get("BOOK"):
                        _thinking_options.append("Books")
                    _skill_raw = _ad.get("SKILL") or {}
                    if (_skill_raw.get("TOOL_LIST")
                            or (isinstance(_skill_raw.get("TOOLS"), dict) and _skill_raw["TOOLS"])):
                        _thinking_options.append("Skills")
                    _agent_orgs = _ad.get("ORG") or []
                    if isinstance(_agent_orgs, list) and _agent_orgs:
                        _thinking_options.append("Personas")
                    _saved_targets = [t for t in st.session_state.thinking_targets if t in _thinking_options]
                    st.session_state.thinking_targets = st.multiselect(
                        "Thinking Targets", _thinking_options,
                        default=_saved_targets, label_visibility="collapsed",
                    )
                    st.session_state.max_thinking_turns = st.number_input(
                        "Max Thinking Turns",
                        min_value=1, max_value=5,
                        value=int(st.session_state.get("max_thinking_turns", 1)),
                        step=1,
                        help=(
                            "How many Thinking turns to run at most (default 1 = legacy behavior)."
                            " With 2+ turns, if Thinking returns sufficient=false a reserve web search"
                            " runs and its result is fed to the next Thinking turn, up to N times."
                        ),
                    )

                # Resolves the engine list for the Skills picker's web-search
                # controls below. Defined here because it reads setting.yaml.
                def _resolve_ws_engines():
                    _ws_setting = dmu.read_yaml_file("setting.yaml")
                    _ws_default = _ws_setting.get("WEB_SEARCH_DEFAULT", "Perplexity")
                    # The engine table lives in the web_search tool plugin and
                    # reaches us through DigiM_Tool's __getattr__ shim. Degrade
                    # to the known engine names rather than taking the whole
                    # app down if that plugin is unavailable this run.
                    try:
                        _ws_all = list(dmt.WEB_SEARCH_ENGINES.keys())
                    except AttributeError:
                        _ws_all = ["Perplexity", "OpenAI", "AzureOpenAI", "Bedrock", "Google", "Claude"]
                    _ws_allow = _ws_setting.get("WEB_SEARCH_ENGINES_AVAILABLE") or []
                    _ws_engines = [e for e in _ws_allow if e in _ws_all] or _ws_all
                    if ("web_search_engine" not in st.session_state
                            or st.session_state.web_search_engine not in _ws_engines):
                        st.session_state.web_search_engine = _ws_default if _ws_default in _ws_engines else _ws_engines[0]
                    return _ws_engines
                # --- Row 4: Skills -------------------------------------
                # Every agent capability is a SKILL.TOOLS entry, picked here by
                # the PHASE it runs in. This replaced the WEB Search row, the
                # old SKILL multiselect, and the Reference Knowledge / Diagrams
                # / Emphasis / Match-input-language checkboxes. Flag skills
                # (dma.FLAG_SKILLS) have no registry function — selecting one
                # sets the execution flag it stands for.
                _skill_active = _session_active_skills(st.session_state.agent_data)
                with st.expander(f"Skills ({len(_skill_active)})", expanded=False):
                    if not _skill_active:
                        st.session_state.skill_selected = []
                        st.session_state.skill_candidates = []
                        st.caption(
                            "This agent has no `SKILL.TOOLS` configured, so there is nothing to "
                            "run this turn. Add entries to the agent JSON to offer them here."
                        )
                    else:
                        # Seed from the agent's DEFAULT flags once per agent. A
                        # flag skill without DEFAULT inherits whatever the
                        # user's Defaults already put in state, so existing
                        # per-user defaults keep working.
                        _seed_key = f"_skills_seeded::{st.session_state.get('agent_file', '')}"
                        if not st.session_state.get(_seed_key):
                            _seeded = []
                            for _n, _c in _skill_active.items():
                                _d = _c.get("DEFAULT")
                                if _d is None:
                                    # Not declared: a skill that replaced a
                                    # Conversation Setting keeps whatever the
                                    # user's Defaults set; any other tool stays
                                    # off until asked for.
                                    _d = _flag_skill_session_value(_n)
                                if _d:
                                    _seeded.append(_n)
                            st.session_state.skill_selected = _seeded
                            st.session_state[_seed_key] = True
                            st.session_state[_seed_key + "::names"] = list(_seeded)
                        _PHASE_HELP = {
                            "BEFORE": "Run before the answer is generated; shapes the request "
                                      "or feeds reference material into it.",
                            "AFTER": "Run on the finished answer.",
                        }
                        _picked = []
                        _sk_cols = st.columns(2)
                        for _pi, _phase in enumerate(("BEFORE", "AFTER")):
                            _opts = dma.sort_skill_names(
                                [_n for _n, _c in _skill_active.items()
                                  if dma.normalize_skill_phase(_c.get("PHASE")) == _phase],
                                _skill_active)
                            if not _opts:
                                _sk_cols[_pi].caption(f"**{_phase}** — none")
                                continue
                            _saved = [_s for _s in (st.session_state.get("skill_selected") or [])
                                       if _s in _opts]
                            _picked += _sk_cols[_pi].multiselect(
                                _phase, _opts, default=_saved,
                                format_func=_skill_option_label,
                                help=_PHASE_HELP[_phase],
                            )
                        st.session_state.skill_selected = _picked
                        # A skill that is only on because of its DEFAULT is a
                        # suggestion Thinking may decline; one the user ticked
                        # is an order. Dropping a seeded name once it has been
                        # deselected is what makes re-ticking it an order.
                        st.session_state.skill_candidates = [
                            _s for _s in (st.session_state.get(_seed_key + "::names") or [])
                            if _s in _picked]
                        st.session_state[_seed_key + "::names"] = list(
                            st.session_state.skill_candidates)
                        for _sn in _picked:
                            _sd = _skill_description(_sn)
                            if _sd:
                                st.caption(f"**{_skill_option_label(_sn)}** — {_sd}")

                    # A flag skill's selection IS its toggle. Only flags the
                    # agent actually declares are driven from here; one it does
                    # not declare keeps whatever the user's Defaults or an
                    # API caller set, so those paths are unaffected.
                    for _fn in dma.FLAG_SKILLS:
                        if _fn not in _skill_active:
                            continue
                        _fon = _fn in (st.session_state.skill_selected or [])
                        if _fn == "match_input_language":
                            st.session_state.po_LANG_AUTO = _fon
                        else:
                            setattr(st.session_state, _fn, _fon)

                    # Web-search settings belong to the WebSearch skill, so they
                    # appear once it is picked. Thinking Mode runs its own
                    # internal search, so the engine stays reachable then too.
                    _ws_picked = [_n for _n in (st.session_state.skill_selected or [])
                                   if _n == "WebSearch" or _n.startswith("WebSearch_")]
                    st.session_state.web_search = bool(_ws_picked)
                    if st.session_state.allowed_web_search and (_ws_picked or st.session_state.thinking_mode):
                        st.markdown("---")
                        # An engine-specific skill (WebSearch_Google etc.) names
                        # its own backend, so the picker would be a no-op there.
                        if "WebSearch" in _ws_picked or not _ws_picked:
                            _ws_engines = _resolve_ws_engines()
                            _ws_col1, _ws_col2 = st.columns([1, 2])
                            _ws_col1.markdown("**WEB Search Engine**"
                                               + (" (Thinking)" if not _ws_picked else ""))
                            _ws_col2.selectbox(
                                "Engine:", _ws_engines,
                                key="web_search_engine",
                                label_visibility="collapsed",
                                help="Backend used by the generic WebSearch skill and by Thinking Mode's internal search.",
                            )
                        # Only Thinking splits a broad question into themes;
                        # without it every turn searches once.
                        st.session_state.web_search_max_queries = int(st.number_input(
                            "Max searches (broad questions)",
                            min_value=1, max_value=max(1, _ws_max_queries_limit()),
                            value=min(max(1, int(st.session_state.get("web_search_max_queries") or 1)),
                                      max(1, _ws_max_queries_limit())),
                            step=1,
                            disabled=not st.session_state.thinking_mode,
                            help="With Thinking Mode on, a broad question (an evaluation, an overview, a trend, "
                                 "a comparison) runs one overview search plus searches by theme, in parallel, "
                                 "up to this many in total. A pointed question always runs one search. "
                                 "1 = always one search.",
                        ))
                        st.session_state.web_search_guardrail = st.checkbox(
                            "Web Search Guardrail",
                            value=st.session_state.get("web_search_guardrail", True),
                            help="When ON, the web-search result is wrapped in an instruction telling the LLM to keep persona/context in charge and use the snippet only as reference. When OFF, the raw snippet is passed through unwrapped.",
                        )

                # --- Row 5: BOOK multiselect (hidden when Thinking Mode ON;
                # Thinking auto-selects Books based on PURPOSE in that case) ---
                if not st.session_state.thinking_mode and st.session_state.allowed_book:
                    _book_list = st.session_state.agent_data.get("BOOK") or []
                    if isinstance(_book_list, list) and len(_book_list) > 0:
                        _active_books = set(_session_active_book_names(
                            st.session_state.agent_data))
                        _book_opts = [item["RAG_NAME"] for item in _book_list
                                       if item.get("RAG_NAME") in _active_books]
                        st.session_state.book_selected = st.multiselect(
                            "BOOK", _book_opts,
                        )

                # --- Row 6: URL fetch subpages (kept with fetch-related controls) ---
                st.session_state.url_fetch_subpages = st.checkbox(
                    "Include URL Subpages", value=st.session_state.url_fetch_subpages,
                    help="If the input contains a URL, it is fetched automatically. When ON, also fetches in-domain links (caps in setting.yaml URL_FETCH).",
                )

                # --- Language / Speaking Style (elevated from Personality
                # Override for quick access — both drive the LLM's response
                # voice more visibly than the other PERSONALITY fields).
                _cur_pers = (st.session_state.get("agent_data") or {}).get("PERSONALITY") or {}
                _lang_options = ["Japanese", "English", "Chinese", "Korean",
                                  "Spanish", "French", "German",
                                  "Italian", "Portuguese", "Dutch",
                                  "Russian", "Arabic", "Hindi"]
                _cur_lang = str(_cur_pers.get("LANGUAGE", "") or "")
                # "Auto" is a UI-only sentinel; when checked, the LANGUAGE
                # selectbox is disabled and the override sends "__AUTO__" so
                # DigiM_Agent emits an instruction to mirror the user's input
                # language (while still honoring an explicit in-prompt request
                # for a different language).
                if _cur_lang and _cur_lang not in _lang_options and _cur_lang != "__AUTO__":
                    _lang_options = [_cur_lang] + _lang_options
                _lidx = _lang_options.index(_cur_lang) if _cur_lang in _lang_options else 0
                try:
                    _speaking_options = list(dmms.load("prompt_templates").get("SPEAKING_STYLE", {}).keys())
                except Exception:
                    _speaking_options = []
                _cur_style = str(_cur_pers.get("SPEAKING_STYLE", "") or "")
                if _speaking_options and _cur_style and _cur_style not in _speaking_options:
                    _speaking_options = [_cur_style] + _speaking_options
                # Driven by the `match_input_language` skill in the Skills
                # picker above; only the resulting value is read here.
                _lang_auto = bool(st.session_state.get("po_LANG_AUTO", _cur_lang == "__AUTO__"))
                if _lang_auto:
                    st.caption("Language is set by the **Match input language** skill.")
                _lang_cols = st.columns(2)
                _lang_cols[0].selectbox(
                    "Language", _lang_options, index=_lidx,
                    key="po_LANGUAGE", disabled=_lang_auto,
                    help="Response language. Defaults to PERSONALITY.LANGUAGE in the agent JSON. Ignored when 'Match input language' is on.",
                )
                if _speaking_options:
                    _sidx = _speaking_options.index(_cur_style) if _cur_style in _speaking_options else 0
                    _lang_cols[1].selectbox("Speaking style", _speaking_options,
                                              index=_sidx, key="po_SPEAKING_STYLE")
                else:
                    _lang_cols[1].text_input("Speaking style",
                                                value=_cur_style, key="po_SPEAKING_STYLE")

                # --- Nested: Personality Override (LANGUAGE / SPEAKING_STYLE
                # moved out to the row above; the rest still lives here)
                _PERSONALITY_STR_UI = [
                    ("SEX", "Sex"), ("BIRTHDAY", "Birthday"), ("NATIONALITY", "Nationality"),
                    ("BLOOD_TYPE", "Blood type"), ("RESIDENCE", "Residence"),
                    ("HEIGHT", "Height"), ("WEIGHT", "Weight"), ("FOOT_SIZE", "Foot size"),
                    ("DOMINANT_HAND", "Dominant hand"), ("DOMINANT_FOOT", "Dominant foot"),
                    ("HAIRSTYLE", "Hairstyle"), ("GLASSES", "Glasses"),
                    ("PERSONAL_COLOR", "Personal color"),
                ]
                _BIG5_KEYS = ["Openness", "Conscientiousness", "Extraversion", "Agreeableness", "Neuroticism"]
                with st.expander("Personality Override", expanded=False):
                    st.caption(
                        "PERSONALITY overrides effective for this session only (agent JSON stays unchanged)."
                        " Family accepts multiple entries separated by `/`. BIG5 is 5 traits in 0.00-1.00."
                    )
                    # Off unless explicitly switched on, and reset whenever the
                    # agent or session changes: the fields below are seeded from
                    # the current agent, so an override left on from a previous
                    # agent would silently rewrite this one's personality.
                    _po_on = st.checkbox(
                        "Enable Personality Override",
                        value=bool(st.session_state.get("personality_override_on", False)),
                        key="personality_override_on",
                        help="Off = use the agent JSON as-is. Turning this off discards the edits below.",
                    )
                    if not _po_on:
                        st.caption(f"Using **{st.session_state.get('display_name', '')}**'s personality as defined in its agent JSON.")
                    st.checkbox("Alive", value=bool(_cur_pers.get("IS_ALIVE", True)),
                                key="po_IS_ALIVE", disabled=not _po_on)
                    _po_cols = st.columns(2)
                    for _i, (_k, _label) in enumerate(_PERSONALITY_STR_UI):
                        _default = str(_cur_pers.get(_k, "") or "")
                        _po_cols[_i % 2].text_input(_label, value=_default, key=f"po_{_k}", disabled=not _po_on)
                    _fam_default = _cur_pers.get("FAMILY") or []
                    _fam_str = " / ".join(str(x) for x in _fam_default) if isinstance(_fam_default, list) else str(_fam_default)
                    st.text_input("Family (`/` separated)", value=_fam_str, key="po_FAMILY_STR", disabled=not _po_on)
                    st.markdown("**BIG5**")
                    _big5_default = _cur_pers.get("BIG5") or {}
                    _big5_cols = st.columns(5)
                    for _i, _bk in enumerate(_BIG5_KEYS):
                        _bv = _big5_default.get(_bk, 0.5)
                        try: _bv = float(_bv)
                        except (TypeError, ValueError): _bv = 0.5
                        _big5_cols[_i].number_input(_bk, min_value=0.0, max_value=1.0, step=0.05,
                                                      value=_bv, format="%.2f", key=f"po_BIG5_{_bk}",
                                                      disabled=not _po_on)
                    st.text_area(
                        "Character (CHARACTER) — inline text or a filename under `character/`",
                        value=str(_cur_pers.get("CHARACTER", "") or ""), height=100, key="po_CHARACTER",
                        disabled=not _po_on,
                    )

                # --- Nested: Temporary Override (HABIT / KNOWLEDGE / BOOK /
                # SKILL entries can be flipped active/inactive for this
                # session only. Agent JSON is not modified.)
                _render_temporary_override()

                # --- Nested: User Memory ---
                if st.session_state.allowed_user_memory:
                    import DigiM_UserMemorySetting as _dmus
                    _uid_for_um = st.session_state.user_id
                    with st.expander("User Memory", expanded=False):
                        _user_setting = _dmus.load_user_setting(_uid_for_um)
                        _active_layers = _dmus.resolve_active_layers(_uid_for_um)
                        st.caption(f"Active layers: {', '.join(_active_layers) if _active_layers else '(all off)'}")
                        _checked_layers = _user_setting.get("layers", [])
                        _layer_cols = st.columns(3)
                        _new_layers = []
                        for _i, _l in enumerate(("persona", "nowaday", "history")):
                            _val = _layer_cols[_i].checkbox(_l, value=(_l in _checked_layers), key=f"um_layer_{_l}")
                            if _val:
                                _new_layers.append(_l)
                        st.session_state.user_memory_layers_now = _new_layers
                        if st.button("Save Layer Setting", key="um_save_layers"):
                            _dmus.save_user_setting(_uid_for_um, _new_layers)
                            st.session_state.sidebar_message = "Layer setting saved."
                            st.rerun()

                # --- Nested: Session Summary Setting ---
                _render_session_summary_settings()

                # --- Time Mode + custom date/time ---
                st.markdown("**Time Setting**")
                _time_modes = ["Real Date", "Custom Date", "No Date"]
                _time_mode_idx = _time_modes.index(st.session_state.time_mode) if st.session_state.time_mode in _time_modes else 0
                time_mode = st.radio("Time Mode:", _time_modes, index=_time_mode_idx,
                                       label_visibility="collapsed", horizontal=True)
                st.session_state.time_mode = time_mode
                if time_mode == "Real Date":
                    selected_time_setting = now_time.strftime("%Y/%m/%d %H:%M:%S")
                elif time_mode == "No Date":
                    selected_time_setting = ""
                else:
                    from datetime import date as _date
                    _cd_tab1, _cd_tab2 = st.tabs(["Calendar", "Free Text"])
                    with _cd_tab1:
                        _cd_date = st.date_input("Date:", value=now_time.date(),
                                                    min_value=_date(1, 1, 1), max_value=_date(9999, 12, 31),
                                                    key="custom_date_cal")
                        _cd_time = st.time_input("Time:", value=now_time.time(), key="custom_time_cal")
                        selected_time_setting = datetime.combine(_cd_date, _cd_time).strftime("%Y/%m/%d %H:%M:%S")
                    with _cd_tab2:
                        if "custom_time_input" not in st.session_state:
                            st.session_state.custom_time_input = ""
                        selected_time_setting = st.text_input("Situation Date:", key="custom_time_input",
                                                                 placeholder="e.g. 500 BC, Tenpo 3 Edo, AD 30000")
                        if not selected_time_setting:
                            selected_time_setting = datetime.combine(_cd_date, _cd_time).strftime("%Y/%m/%d %H:%M:%S")
                time_setting = str(selected_time_setting)
                st.session_state.time_setting = time_setting

                # --- Situation text ---
                situation_setting = st.text_input("Situation Setting:",
                                                     value=st.session_state.situation_setting)

    _perf_mark("settings")
    _perf_history = _time.perf_counter() - _perf_t0

    # File downloader
    if st.session_state.allowed_download_md:
        footer_col1, footer_col2, footer_col3 = st.columns(3)
        st.session_state.dl_type = footer_col1.radio("Download Mode:", ("Chats Only", "ALL"))
        dl_file_id = st.session_state.session.session_id +"_"+ st.session_state.session.session_name[:20]
        # Both exports were rebuilt from scratch on every rerun even though
        # the transcript rarely moves — the HTML one alone costs ~1s on a long
        # session and far more once Analytics images are embedded. Keep the
        # built payloads and rebuild only when their content changes.
        _dl_sig = _dl_signature(download_data, st.session_state.dl_type,
                                 dl_file_id, st.session_state.session.session_name)
        if st.session_state.get("_dl_payload_sig") != _dl_sig:
            st.session_state._dl_payload = (
                set_dl_file(download_data, st.session_state.dl_type, file_id=dl_file_id),
                set_dl_html(download_data, "Full", file_id=dl_file_id,
                             title=st.session_state.session.session_name))
            st.session_state._dl_payload_sig = _dl_sig
        (dl_data, dl_file_name, dl_mime), (html_data, html_file_name) = \
            st.session_state._dl_payload
        _perf_mark("dl_build")
        footer_col2.download_button(label="Download(.md)", data=dl_data, file_name=dl_file_name, mime=dl_mime)
        # PDF export is hidden in favour of the HTML one, which keeps diagrams,
        # wide tables and Analytics images readable (the PDF flattened and
        # cropped them). `set_dl_pdf` stays in place so it can be restored.
        # Always the full page. The HTML export exists to snapshot what is on
        # screen, so it ignores the Chats Only / ALL radio (which stays in
        # effect for the Markdown export) and keeps Detail / Analytics.
        footer_col3.download_button(
            label="Download(.html)", data=html_data, file_name=html_file_name,
            mime="text/html",
            help="Self-contained snapshot of this page — chat, Detail Information and "
                 "Analytics Results, with scrollable tables and live diagrams. "
                 "Always full, regardless of Download Mode.")

    _perf_mark("dl_widgets")
    _perf_flush("turns=%d dl_md=%dKB dl_html=%dKB" % (
        len(download_data),
        len(locals().get("dl_data") or "") // 1024,
        len(locals().get("html_data") or "") // 1024))

    # User query input
    if st.session_state.session_user_id == st.session_state.user_id:

        # Chat input (while locked or background-running, poll to monitor)
        _status_locked = st.session_state.session.get_status() == "LOCKED"
        _bg_running = bool(st.session_state._bg_user_input)
        is_locked = _status_locked or _bg_running
        if is_locked:
            # Display the in-flight user input
            if st.session_state._bg_user_input:
                with st.chat_message("user"):
                    st.markdown(st.session_state._bg_user_input.replace("\n", "<br>"), unsafe_allow_html=True)
            @st.fragment(run_every=2)
            def _lock_monitor():
                _still_locked = st.session_state.session.get_status() == "LOCKED"
                if not _still_locked:
                    # Background completed: clean up and full reload
                    st.session_state._bg_user_input = ""
                    st.session_state.is_processing = False
                    # The run wrote its turn straight to the store, so the session
                    # object in hand is a turn behind. Flag it and let the app
                    # rerun below do the reload: store I/O inside a `run_every`
                    # fragment holds it open across the rerun it is requesting.
                    st.session_state._history_stale = True
                    st.session_state._session_name_stale = True
                    # The generated name is saved after the turn unlocks, so it
                    # may not be there yet; _session_name_monitor waits for it.
                    if st.session_state.session.session_name in ("", "New Chat"):
                        st.session_state._await_session_name_until = _time.time() + 90
                    refresh_session_list(st.session_state.service_id, st.session_state.user_id, st.session_state.user_admin_flg)
                    st.rerun(scope="app")
                _partial = st.session_state.session.get_status_response()
                if _partial:
                    st.markdown(_partial)
                _msg = st.session_state.session.get_status_message()
                st.info("⏳ " + (_msg or dmmsg.render("running", st.session_state.get("service_id", ""))))
            with st.chat_message("ai"):
                _lock_monitor()

        if not is_locked and st.session_state.get("_await_session_name_until"):
            @st.fragment(run_every=2)
            def _session_name_monitor():
                if _time.time() > st.session_state.get("_await_session_name_until", 0):
                    st.session_state.pop("_await_session_name_until", None)
                    return
                # status.yaml only: get_session_name() reads the whole history
                # when the name is not there yet.
                _saved = (dmu.read_yaml_file(st.session_state.session.session_status_path) or {}).get("name") or ""
                if _saved not in ("", "New Chat"):
                    st.session_state.pop("_await_session_name_until", None)
                    st.session_state._session_name_stale = True
                    # The rename rewrote the rows' session_name too.
                    st.session_state._history_stale = True
                    st.rerun(scope="app")
            _session_name_monitor()

        # Show background-execution errors (read from status.yaml and clear immediately)
        if not is_locked:
            _bg_error = st.session_state.session.get_status_error()
            if _bg_error:
                st.session_state.session.save_status("UNLOCKED")
                st.error(f"Error during execution: {_bg_error}")

        _chat_disabled = is_locked or st.session_state.is_processing
        # ---- Slash-command (SKILL) helpers -----------------------------------
        # Pattern matches `/<skill_name>` optionally followed by whitespace +
        # arbitrary text (multiline allowed). The captured "rest" is passed
        # verbatim as the tool's `input` arg.
        import re as _re_slash
        _SLASH_RE = _re_slash.compile(r"^/([A-Za-z_][A-Za-z0-9_]*)\s*(.*)$", _re_slash.DOTALL)

        def _parse_slash_command(text):
            """Return (skill_name, skill_input) or None if not a slash command.
            Special meta-command '/skills' (or '/help') -> ('_LIST_SKILLS', '')."""
            if not text:
                return None
            m = _SLASH_RE.match(text.strip())
            if not m:
                return None
            name, rest = m.group(1), (m.group(2) or "").strip()
            if name in ("skills", "help"):
                return ("_LIST_SKILLS", "")
            return (name, rest)

        def _execute_skill_command(svc, usr, session, agent_file, agent_data,
                                    raw_text, skill_name, skill_input):
            """Execute a SKILL tool, persist as a chat turn, and refresh history.

            * Validates skill_name against the agent's SKILL.TOOLS.
            * Calls dmt.call_function_by_name and normalises the return shape.
            * Saves a TOOL-type entry into chat_memory.json so the session sees
              it (digest pipeline, next-turn memory loading, Detail Info).
            """
            import inspect as _inspect
            ts_begin = str(datetime.now())
            # SKILL.TOOLS is the live declaration; TOOL_LIST stays accepted for
            # agent JSONs written before it. Flag skills are excluded by the
            # normalizer because they have no registry function to call.
            tool_list = dma.skill_tool_list_from_normalized(
                dma.normalize_skill_tools((agent_data or {}).get("SKILL") or {}))
            _agent_name = (agent_data or {}).get("NAME") or (agent_data or {}).get("DISPLAY_NAME") or ""

            # Meta: list available skills for this agent
            if skill_name == "_LIST_SKILLS":
                if tool_list:
                    # PHASE/MERGE say what the skill does to a normal turn; run
                    # by slash it is a turn of its own, so show them as context
                    # rather than as a promise about this command.
                    _norm_list = dma.normalize_skill_tools(
                        (agent_data or {}).get("SKILL") or {})
                    response_text = "[Available skills for this agent]\n" + "\n".join(
                        f"- /{n}  <input>"
                        f"  ({(_norm_list.get(n) or {}).get('PHASE', '?')}"
                        f"/{(_norm_list.get(n) or {}).get('MERGE', '?')})"
                        for n in dma.sort_skill_names(tool_list, _norm_list)
                    ) + "\n\nType `/<skill_name> <text>` to run."
                else:
                    response_text = (
                        "This agent has no SKILL.TOOLS configured. "
                        "Add entries to SKILL.TOOLS in the agent JSON to expose them here."
                    )
                _save_skill_turn(session, svc, usr, agent_file,
                                 raw_text, response_text, ts_begin, tool_name="_LIST_SKILLS",
                                 export_contents=[], is_error=False, agent_name=_agent_name)
                return

            # Validate skill is allowed for this agent
            if skill_name not in tool_list:
                response_text = (
                    f"Skill `{skill_name}` is not registered in this agent's SKILL.TOOLS. "
                    f"Available: {', '.join(tool_list) if tool_list else '(none)'}.\n"
                    f"Type `/skills` to list."
                )
                _save_skill_turn(session, svc, usr, agent_file,
                                 raw_text, response_text, ts_begin, tool_name=skill_name,
                                 export_contents=[], is_error=True, agent_name=_agent_name)
                return

            # Dispatch via the registry
            if not dms.acquire_session_lock(session.session_id, status_path=session.session_status_path):
                st.warning("This session is running a turn (another window or the API). Try again when it finishes.")
                return
            try:
                result = dmt.call_function_by_name(
                    svc, usr, skill_name,
                    session.session_id, session.session_name, agent_file,
                    skill_input, [], {})
            except Exception as e:
                _ctx = {"where": "skill_slash", "skill": skill_name,
                        "session_id": session.session_id, "agent_file": agent_file}
                try:
                    dms.save_global_error_log(e, context=_ctx)
                except Exception:
                    pass
                try:
                    session.save_error_log(e, context=_ctx)
                except Exception:
                    pass
                _save_skill_turn(session, svc, usr, agent_file, raw_text,
                                 f"[Skill error] {type(e).__name__}: {e}", ts_begin,
                                 tool_name=skill_name, export_contents=[], is_error=True, agent_name=_agent_name)
                session.save_status("UNLOCKED")
                return

            # Normalise the return shape (generator | 4-tuple | 6-tuple)
            output = ""
            export_contents = []
            if _inspect.isgenerator(result):
                _last_svc, _last_usr = svc, usr
                for chunk_pack in result:
                    if not isinstance(chunk_pack, (tuple, list)) or len(chunk_pack) < 3:
                        continue
                    _last_svc, _last_usr, chunk = chunk_pack[0], chunk_pack[1], chunk_pack[2]
                    if chunk:
                        output += str(chunk)
                    if len(chunk_pack) >= 4 and chunk_pack[3] is not None:
                        export_contents = chunk_pack[3]
            else:
                # 4-tuple: (svc, usr, response, export_contents/urls)
                # 6-tuple: (svc, usr, response, model_name, prompt_tokens, response_tokens)
                output = result[2] if len(result) > 2 else ""
                if len(result) == 4 and isinstance(result[3], list):
                    export_contents = result[3]
            # Append a `## Reference Info` block when the skill returned URL-shaped
            # export_contents (e.g. WebSearch). Perplexity/Claude already bake
            # [N] markers into the body, but no source list — surface it here.
            if output and "## Reference Info" not in output and "## References" not in output:
                _seen_urls = set()
                _ref_labels = []
                for _e in export_contents or []:
                    if not isinstance(_e, dict):
                        continue
                    _u = (_e.get("url") or "").strip()
                    if not _u or _u in _seen_urls:
                        continue
                    _seen_urls.add(_u)
                    _t = (_e.get("title") or "").strip()
                    _ref_labels.append(f"(web) {_u}" + (f" - {_t}" if _t else ""))
                if _ref_labels:
                    _refs_block = "\n".join(f"[{_i}] {_lbl}" for _i, _lbl in enumerate(_ref_labels, 1))
                    output = f"{output.rstrip()}\n\n## Reference Info\n{_refs_block}"
            _save_skill_turn(session, svc, usr, agent_file, raw_text, output, ts_begin,
                             tool_name=skill_name, export_contents=export_contents, is_error=False, agent_name=_agent_name)
            session.save_status("UNLOCKED")

        def _save_skill_turn(session, svc, usr, agent_file, prompt_text, response_text,
                              ts_begin, tool_name, export_contents=None, is_error=False,
                              agent_name=""):
            """Persist a slash-skill execution as a normal user/assistant turn.
            Mirrors the TOOL chain shape from DigiMatsuExecute_Practice so the
            entry shows up in the chat thread + digest pipeline."""
            seq = session.get_seq_history() + 1
            ts_end = str(datetime.now())
            session.save_history_batch(
                str(seq),
                sub_seq_data={"1": {
                    "setting": {
                        "response_service_info": svc,
                        "response_user_info": usr,
                        "session_name": session.session_name,
                        "situation": {},
                        "type": "TOOL",
                        "agent_file": agent_file,
                        "name": agent_name or "Skill (slash command)",
                        "tool": tool_name,
                        "is_error": bool(is_error),
                    },
                    "prompt": {
                        "role": "user",
                        "timestamp": ts_begin,
                        "text": prompt_text,
                        "query": {"token": 0, "input": prompt_text, "text": prompt_text,
                                  "contents": [], "situation": {}},
                    },
                    "response": {
                        "role": "assistant",
                        "timestamp": ts_end,
                        "token": 0,
                        "text": response_text,
                        "export_contents": export_contents or [],
                    },
                }},
                seq_setting_data={
                    "service_info": svc,
                    "user_info": usr,
                    "practice": {"NAME": "Skill (slash command)"},
                },
            )
        # ----------------------------------------------------------------------

        # Batch Test panel: upload an Excel (with `Question` column and optional
        # `Ground Truth` column) → each row is run as one chat turn on the
        # CURRENT session with the CURRENT chat settings → completed Excel with
        # filled `Answer` (and `Compare` when Ground Truth is present) is saved
        # to the session folder and downloadable from this panel.
        def _run_batch_bg(params):
            """Background runner for batch Q&A. Reads xlsx → runs each Question
            as a chat turn → captures the response from the generator stream →
            optionally diffs against `Ground Truth` via `compare_texts` →
            writes the completed xlsx to the session folder.

            Settings are taken verbatim from the WebUI execution dict — including
            MEMORY_USE / MEMORY_SAVE / SAVE_DIGEST. Turning `Memory Use` off in
            the WebUI only suppresses prior-history loading into the LLM context;
            the row is still persisted to chat_memory and the digest is still
            generated if those toggles are on. Between rows the runner waits for
            any background digest from the previous turn to release the session
            lock before kicking off the next one.
            """
            import time as _time
            xlsx_path = params["xlsx_path"]
            target_sheet = params.get("target_sheet") or "__ALL__"
            svc = params["service_info"]
            usr = params["user_info"]
            sid = params["session_id"]
            sname = params["session_name"]
            ag_file = params["agent_file"]
            execution = dict(params["execution"])
            bg_status_path = params.get("bg_status_path")
            bt_personas = params.get("personas") or []
            bt_org = params.get("org")
            # Eval-only mode: skip the agent invocation entirely and just re-run
            # `eval_answer_vs_groundtruth` on the pre-filled Answer + Ground
            # Truth columns of the uploaded xlsx. Cheap and fast when the user
            # only wants to refresh the Verdict / Score / Match / Eval columns.
            eval_only = bool(params.get("eval_only"))

            def _status_label():
                return "Re-evaluating Answer vs GT" if eval_only else "Running batch Q&A"

            def _bump_status(_done, _total):
                """Update the bg-task status file the sidebar monitor polls."""
                if not bg_status_path:
                    return
                try:
                    _write_bg_task_status_to(bg_status_path, {
                        "status": "running",
                        "message": f"({_done}/{_total}) {_status_label()}...",
                        "error": "",
                    })
                except Exception:
                    pass

            # Discover sheets to process. In normal mode we need a `Question`
            # column (the agent has to be given something to answer). In
            # Eval-only mode we only need `Answer` + `Ground Truth` — Question
            # isn't required because nothing is generated.
            xls = pd.ExcelFile(xlsx_path)
            sheets_to_run = []
            for _sn in xls.sheet_names:
                try:
                    _head = pd.read_excel(xlsx_path, sheet_name=_sn, nrows=0)
                    if eval_only:
                        if "Answer" in _head.columns and "Ground Truth" in _head.columns:
                            sheets_to_run.append(_sn)
                    else:
                        if "Question" in _head.columns:
                            sheets_to_run.append(_sn)
                except Exception:
                    continue
            if not sheets_to_run:
                if eval_only:
                    raise ValueError(
                        "No sheet with both 'Answer' and 'Ground Truth' columns found "
                        "in the uploaded xlsx (Eval-only mode requires both)."
                    )
                raise ValueError("No sheet with a 'Question' column found in the uploaded xlsx")
            if target_sheet != "__ALL__":
                if target_sheet not in sheets_to_run:
                    raise ValueError(
                        f"Sheet '{target_sheet}' has no 'Question' column "
                        f"(candidates: {', '.join(sheets_to_run)})"
                    )
                sheets_to_run = [target_sheet]

            exec_agent_name = dma.get_agent_item(ag_file, "DISPLAY_NAME") or "Agent"

            # Only wait for the lock when there's actually something that
            # could be holding it. SAVE_DIGEST=True spawns a digest worker
            # that releases the lock when done; SAVE_DIGEST=False means
            # Practice releases at end of its finally and there's nothing
            # to wait for. Polling longer than the typical digest finish
            # time just inflates between-row latency for nothing.
            _will_digest = bool(execution.get("SAVE_DIGEST"))
            _wait_timeout = 15 if _will_digest else 1  # seconds

            def _wait_for_unlock(_sess, timeout_sec=_wait_timeout):
                """Single status check when no digest is expected; short poll
                (default 15s) when a background digest could still be working.
                Returns True if unlocked (or no wait needed), False on timeout."""
                _t0 = _time.time()
                while _time.time() - _t0 < timeout_sec:
                    try:
                        if _sess.get_status() != "LOCKED":
                            return True
                    except Exception:
                        return True
                    _time.sleep(0.3)
                return False

            # Pre-read every sheet once so we can compute the total processable
            # rows and tick the bg-task status from `(0/total)` to
            # `(total/total)` as work completes.
            # - Normal mode: count rows where `Question` is non-empty; each is
            #   expanded by N (number of selected personas) when in multi-
            #   persona mode (bg-task counter ticks once per persona-completion).
            # - Eval-only mode: count rows where BOTH `Answer` and `Ground
            #   Truth` are non-empty (only those get re-evaluated).
            n_personas_eff = max(1, len(bt_personas))
            sheet_dfs = {}
            total_processable = 0
            for _sn in sheets_to_run:
                _pre_df = pd.read_excel(xlsx_path, sheet_name=_sn)
                sheet_dfs[_sn] = _pre_df
                if eval_only:
                    for _pi in _pre_df.index:
                        _pa = str(_pre_df.at[_pi, "Answer"]).strip()
                        _pg = str(_pre_df.at[_pi, "Ground Truth"]).strip()
                        if (_pa and _pa.lower() != "nan"
                                and _pg and _pg.lower() != "nan"):
                            total_processable += 1
                else:
                    for _pi in _pre_df.index:
                        _pq = str(_pre_df.at[_pi, "Question"]).strip()
                        if _pq and _pq.lower() != "nan":
                            total_processable += n_personas_eff
            _bump_status(0, total_processable)

            # Multi-persona (2+) only streams [STATUS] chunks; the real per-persona
            # responses are saved into chat_memory under the latest seq, one
            # sub_seq per persona. Force MEMORY_SAVE=True for that case so we
            # can read them back, regardless of the user's BatchTest toggle.
            if len(bt_personas) >= 2:
                execution["MEMORY_SAVE"] = True

            # If any sheet has a `Memory No` / `MemoryNo` column, force
            # MEMORY_SAVE=True so later rows can selectively refer back to
            # prior rows by their `No` value (the seq → No map below depends
            # on persistence). Both spaced and unspaced variants are accepted.
            def _has_col_any(_d, *_names):
                return any(_n in _d.columns for _n in _names)
            _has_memno = any(
                _has_col_any(_d, "Memory No", "MemoryNo")
                for _d in sheet_dfs.values()
            )
            if _has_memno:
                execution["MEMORY_SAVE"] = True

            # batch No (string) → list of seq keys created when that row ran.
            # Used to translate `MemoryNo` cell values into a visibility filter
            # over chat_memory (toggling SETTING.MEMORY_FLG=N on prior seqs the
            # current row should not see).
            _no_to_seqs: dict[str, list[str]] = {}

            import re as _re_no_to_seqs

            _eval_cols = ("Verdict", "Score", "Match", "Seq Ratio", "Token F1", "Eval")
            # Columns that are preserved from the input Excel verbatim and are
            # NEVER overwritten or evaluated per row. Baseline / BaselineModel
            # carry a benchmark-model reference answer + its model name that
            # downstream evaluators (e.g. Personal Evaluation) consume in
            # aggregate — running a per-row LLM Verdict on them here is
            # deliberately skipped to avoid double-billing.
            _preserved_cols = ("Baseline", "BaselineModel")
            result_dfs = {}
            _done = 0

            def _write_output_xlsx(src_xlsx: str, sheet_dfs_input: dict,
                                    result_dfs_out: dict, out_path) -> None:
                """Write result_dfs_out to out_path while preserving the source
                xlsx's cell formatting (column widths, fills, fonts, freeze
                panes, non-touched sheets like Category) whenever possible.

                Strategy:
                  1. If every result-sheet has row-count parity with its input
                     sheet, copy the source file byte-for-byte and overlay just
                     the changed / added cell values via openpyxl. All existing
                     formatting stays intact.
                  2. Otherwise (row expansion or shrinkage on any sheet), fall
                     back to a fresh pandas write for correctness — the
                     one-to-one row mapping openpyxl needs would be lost.
                """
                import shutil
                # Eval-only runs no chat turn, so a new chat's session folder
                # may not exist yet (it is made when a turn is saved).
                Path(out_path).parent.mkdir(parents=True, exist_ok=True)
                try:
                    from openpyxl import load_workbook
                except Exception:
                    load_workbook = None

                _can_overlay = load_workbook is not None
                _src_sheets: set = set()
                if _can_overlay:
                    try:
                        _wb_probe = load_workbook(src_xlsx, read_only=True,
                                                    data_only=True)
                        _src_sheets = set(_wb_probe.sheetnames)
                        _wb_probe.close()
                    except Exception:
                        _can_overlay = False
                if _can_overlay:
                    for _sn, _df_out in result_dfs_out.items():
                        _df_in = sheet_dfs_input.get(_sn)
                        if (_df_in is None or _sn not in _src_sheets
                                or len(_df_out) != len(_df_in)):
                            _can_overlay = False
                            break

                if not _can_overlay:
                    with pd.ExcelWriter(out_path) as _w:
                        for _sn, _df in result_dfs_out.items():
                            _df.to_excel(_w, sheet_name=_sn, index=False)
                    return

                shutil.copy(src_xlsx, out_path)
                try:
                    wb = load_workbook(out_path)
                except Exception:
                    with pd.ExcelWriter(out_path) as _w:
                        for _sn, _df in result_dfs_out.items():
                            _df.to_excel(_w, sheet_name=_sn, index=False)
                    return

                for sheet_name, df_out in result_dfs_out.items():
                    ws = wb[sheet_name]
                    _existing: dict = {}
                    for c in range(1, ws.max_column + 1):
                        v = ws.cell(row=1, column=c).value
                        if v is not None:
                            _existing[str(v).strip()] = c
                    _next_col = ws.max_column + 1
                    for col_name in df_out.columns:
                        if col_name not in _existing:
                            ws.cell(row=1, column=_next_col, value=col_name)
                            _existing[col_name] = _next_col
                            _next_col += 1
                    for r_i, (_, row) in enumerate(df_out.iterrows(), start=2):
                        for col_name, val in row.items():
                            c_i = _existing.get(col_name)
                            if c_i is None:
                                continue
                            _cell = ws.cell(row=r_i, column=c_i)
                            if pd.isna(val):
                                _cell.value = None
                            else:
                                _cell.value = val
                try:
                    wb.save(out_path)
                except Exception:
                    with pd.ExcelWriter(out_path) as _w:
                        for _sn, _df in result_dfs_out.items():
                            _df.to_excel(_w, sheet_name=_sn, index=False)

            # -----------------------------------------------------------------
            # Eval-only branch: skip the whole agent-run pipeline and just
            # re-evaluate every row's existing (Answer, Ground Truth) pair.
            # Runs `eval_answer_vs_groundtruth` per row and writes fresh
            # Verdict / Score / Match / Seq Ratio / Token F1 / Eval values
            # back into a new xlsx. All non-eval columns (including Answer,
            # Ground Truth, Baseline, BaselineModel, Persona) pass through
            # unchanged. Uses Question when present as evaluation context,
            # falls back to empty string when the sheet has no Question column.
            # -----------------------------------------------------------------
            if eval_only:
                for sheet_name, df_in in sheet_dfs.items():
                    input_cols = list(df_in.columns)
                    _out_cols = list(input_cols)
                    for _c in _eval_cols:
                        if _c not in _out_cols:
                            _out_cols.append(_c)
                    output_rows = []
                    for idx in df_in.index:
                        row = {c: df_in.at[idx, c] for c in input_cols}
                        _a  = df_in.at[idx, "Answer"]
                        _g  = df_in.at[idx, "Ground Truth"]
                        _a_str = "" if pd.isna(_a) else str(_a).strip()
                        _g_str = "" if pd.isna(_g) else str(_g).strip()
                        # Question is optional context for the LLM verdict —
                        # eval-only mode intentionally does not require it.
                        _q_str = ""
                        if "Question" in df_in.columns:
                            _q_raw = df_in.at[idx, "Question"]
                            if not pd.isna(_q_raw):
                                _q_str = str(_q_raw).strip()
                                if _q_str.lower() == "nan":
                                    _q_str = ""
                        # Skip rows missing either side — nothing to evaluate.
                        # Preserve the row's other columns as-is so the user
                        # doesn't lose data; blank out just the eval columns.
                        if not _a_str or not _g_str or _a_str.lower() == "nan" or _g_str.lower() == "nan":
                            for _c in _eval_cols:
                                if _c not in row:
                                    row[_c] = ""
                            output_rows.append(row)
                            continue
                        verdict = score = match = seq_ratio = token_f1 = ""
                        eval_summary = ""
                        try:
                            _, _, _ev, _, _, _ = dmt.eval_answer_vs_groundtruth(
                                svc, usr, _q_str, _a_str, _g_str
                            )
                            verdict      = _ev.get("verdict", "")
                            score        = _ev.get("score", "")
                            match        = "Y" if _ev.get("exact_match") else "N"
                            seq_ratio    = _ev.get("seq_ratio", "")
                            token_f1     = _ev.get("token_f1", "")
                            eval_summary = _ev.get("summary", "")
                        except Exception as e:
                            eval_summary = f"[Eval error] {type(e).__name__}: {e}"
                        row["Verdict"]   = verdict
                        row["Score"]     = score
                        row["Match"]     = match
                        row["Seq Ratio"] = seq_ratio
                        row["Token F1"]  = token_f1
                        row["Eval"]      = eval_summary
                        output_rows.append(row)
                        _done += 1
                        _bump_status(_done, total_processable)
                    result_dfs[sheet_name] = pd.DataFrame(output_rows, columns=_out_cols)

                # Persist and return early — the agent-run loop below is
                # skipped entirely in eval-only mode. Preserve the source
                # xlsx's cell formatting via openpyxl overlay.
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                sess = dms.DigiMSession(sid, sname)
                out_path = Path(sess.session_folder_path) / f"batch_results_evalonly_{ts}.xlsx"
                _write_output_xlsx(xlsx_path, sheet_dfs, result_dfs, out_path)
                return

            for sheet_name, df_in in sheet_dfs.items():
                input_cols = list(df_in.columns)
                has_gt = "Ground Truth" in input_cols
                n_total = len(df_in)

                # Final output column order — input cols first (which includes
                # Baseline / BaselineModel when supplied by the user), then
                # Persona / Answer / eval cols (each appended only if not
                # already in input).
                _out_cols = list(input_cols)
                for _c in ("Persona", "Answer") + _eval_cols:
                    if _c not in _out_cols:
                        _out_cols.append(_c)
                output_rows = []

                for idx in df_in.index:
                    q = str(df_in.at[idx, "Question"]).strip()
                    if not q or q.lower() == "nan":
                        continue
                    # Optional Question Style column — prepended to the query
                    # only when present and non-empty (the raw Question stays
                    # unmodified, including for Ground Truth evaluation).
                    # Accept both "Question Style" (with space) and the legacy
                    # camelCase "QuestionStyle" variant.
                    _qstyle = ""
                    _qs_col = next(
                        (_c for _c in ("Question Style", "QuestionStyle")
                         if _c in df_in.columns),
                        None,
                    )
                    if _qs_col:
                        _qs_raw = df_in.at[idx, _qs_col]
                        if not pd.isna(_qs_raw):
                            _qstyle = str(_qs_raw).strip()
                            if _qstyle.lower() in ("nan", "none"):
                                _qstyle = ""
                    q_agent = (_qstyle + "\n" + q) if _qstyle else q

                    # ---- Per-row memory policy (No / MemoryNo columns) -----
                    # row_no: this row's identifier (any non-empty string).
                    # mem_policy:
                    #   "off"      -> no history loaded
                    #   "all"      -> default memory pipeline (full history)
                    #   "specific" -> only seqs created by rows whose `No`
                    #                 appears in `allowed_nos`
                    _row_no = ""
                    if "No" in df_in.columns:
                        _raw_no = df_in.at[idx, "No"]
                        if not pd.isna(_raw_no):
                            _row_no = str(_raw_no).strip()
                            # Normalize "1.0" → "1" for int-y values
                            if _row_no.endswith(".0"):
                                _row_no = _row_no[:-2]
                    _mem_policy = "off"
                    _allowed_nos: set[str] = set()
                    # Accept "Memory No" (with space, sample format) and
                    # "MemoryNo" (legacy camelCase).
                    _mn_col = next(
                        (_c for _c in ("Memory No", "MemoryNo")
                         if _c in df_in.columns),
                        None,
                    )
                    if _mn_col:
                        _raw_mn = df_in.at[idx, _mn_col]
                        if not pd.isna(_raw_mn):
                            _mn_str = str(_raw_mn).strip()
                            if _mn_str.lower() == "all":
                                _mem_policy = "all"
                            elif _mn_str and _mn_str.lower() not in ("nan", "none"):
                                _mem_policy = "specific"
                                _allowed_nos = {
                                    _s.strip()
                                    for _s in _re_no_to_seqs.split(r"[,;\s]+", _mn_str)
                                    if _s.strip()
                                }
                                # Normalize "1.0" → "1"
                                _allowed_nos = {
                                    (_n[:-2] if _n.endswith(".0") else _n)
                                    for _n in _allowed_nos
                                }

                    sess = dms.DigiMSession(sid, sname)
                    dmmsg.status(sess, "batch_qa", st.session_state.get("web_service"),
                                 sheet=sheet_name, index=idx + 1, count=n_total)

                    # Wait for any background digest from the prior row to release
                    # the session lock. Force-unlock as a last resort.
                    if not _wait_for_unlock(sess):
                        try:
                            sess.save_status("UNLOCKED")
                        except Exception:
                            pass

                    # ---- For "specific" mode, hide non-allowed prior seqs by
                    # toggling SETTING.MEMORY_FLG=N. We track which seqs we
                    # flipped so we can restore them after the row runs.
                    _flipped_off: list[str] = []
                    if _mem_policy == "specific":
                        _allowed_seqs = set()
                        for _n in _allowed_nos:
                            _allowed_seqs.update(_no_to_seqs.get(_n, []))
                        try:
                            _pre_hist = sess.get_history()
                            for _sk in _pre_hist:
                                if not _sk.isdigit():
                                    continue
                                if _sk in _allowed_seqs:
                                    continue
                                _curr_flg = ((_pre_hist[_sk].get("SETTING") or {})
                                              .get("MEMORY_FLG") or "Y")
                                if _curr_flg == "Y":
                                    try:
                                        sess.chg_seq_memory_flg(_sk, "N")
                                        _flipped_off.append(_sk)
                                    except Exception:
                                        pass
                        except Exception:
                            pass

                    # Per-row execution: only override MEMORY_USE; everything
                    # else (MEMORY_SAVE, SAVE_DIGEST, WEB_SEARCH, ...) flows
                    # through from the WebUI snapshot.
                    _row_execution = dict(execution)
                    _row_execution["MEMORY_USE"] = (_mem_policy != "off")

                    # Only snapshot existing seqs when we actually need to
                    # track per-row provenance for future MemoryNo lookups
                    # (= we have a No on this row AND any sheet exposes a
                    # MemoryNo column). Skip the heavy `get_history()` call
                    # entirely for the common "no per-row memory" case.
                    _need_seq_track = bool(_row_no and _has_memno)
                    if _need_seq_track:
                        try:
                            _seqs_before = {
                                _k for _k in sess.get_history() if _k.isdigit()
                            }
                        except Exception:
                            _seqs_before = set()
                    else:
                        _seqs_before = set()

                    last_resp_stream = ""
                    try:
                        _captured = []
                        for _y in dme.DigiMatsuExecute_MultiPersona(
                            svc, usr, sid, sname, ag_file, q_agent,
                            [], {"TIME": "", "SITUATION": ""}, {}, [],
                            _row_execution, bt_personas,
                            in_rag_query_text="", in_org=bt_org,
                        ):
                            if isinstance(_y, tuple) and len(_y) >= 3:
                                _chunk = _y[2]
                                if _chunk and not str(_chunk).startswith("[STATUS]"):
                                    _captured.append(str(_chunk))
                        last_resp_stream = "".join(_captured).strip()
                    except Exception as e:
                        last_resp_stream = f"[Error] {type(e).__name__}: {e}"

                    # Restore any MEMORY_FLG we toggled off for this row.
                    if _flipped_off:
                        try:
                            _sess_restore = dms.DigiMSession(sid, sname)
                            for _sk in _flipped_off:
                                try:
                                    _sess_restore.chg_seq_memory_flg(_sk, "Y")
                                except Exception:
                                    pass
                        except Exception:
                            pass

                    # Record the seqs created by this row so future rows
                    # can reference them via `MemoryNo`. Skip the
                    # `get_history()` call when seq tracking is disabled
                    # (no MemoryNo column anywhere) — saves a chat_memory
                    # full-file read per row, which dominates wall-clock as
                    # the session grows.
                    if _need_seq_track:
                        try:
                            _sess_after = dms.DigiMSession(sid, sname)
                            _seqs_after = {
                                _k for _k in _sess_after.get_history() if _k.isdigit()
                            }
                            _new_seqs = sorted(_seqs_after - _seqs_before, key=int)
                            if _new_seqs:
                                _no_to_seqs.setdefault(_row_no, []).extend(
                                    [str(_s) for _s in _new_seqs]
                                )
                        except Exception:
                            pass

                    # Build the list of (persona_name, response_text) for this row.
                    persona_responses = []
                    if len(bt_personas) >= 2:
                        # Read all sub_seqs of the latest seq from chat_memory.
                        try:
                            sess2 = dms.DigiMSession(sid, sname)
                            hist = sess2.get_history()
                            seq_keys = sorted(
                                [k for k in hist if k.isdigit()], key=int)
                            if seq_keys:
                                _last_seq = seq_keys[-1]
                                for _ssk in sorted(
                                    [k for k in hist[_last_seq] if k.isdigit()],
                                    key=int,
                                ):
                                    _sub = hist[_last_seq][_ssk]
                                    _pname = (
                                        (_sub.get("setting") or {}).get("persona_name")
                                        or (_sub.get("setting") or {}).get("name")
                                        or f"persona{_ssk}"
                                    )
                                    _rtext = ((_sub.get("response") or {})
                                              .get("text", "") or "")
                                    persona_responses.append((_pname, _rtext))
                        except Exception:
                            persona_responses = []
                        if not persona_responses:
                            persona_responses = [(
                                "", last_resp_stream or "[No response found]"
                            )]
                    elif len(bt_personas) == 1:
                        _pname = (bt_personas[0].get("name")
                                  or bt_personas[0].get("persona_id", ""))
                        persona_responses = [(_pname, last_resp_stream or "")]
                    else:
                        persona_responses = [("", last_resp_stream or "")]

                    # Fallback to chat_memory when stream + persona-loop both empty.
                    if not any((r[1] or "").strip() for r in persona_responses):
                        try:
                            sess2 = dms.DigiMSession(sid, sname)
                            hist = sess2.get_history()
                            seq_keys = sorted(
                                [k for k in hist if k.isdigit()], key=int)
                            if seq_keys:
                                _last_seq = seq_keys[-1]
                                sub_keys = sorted(
                                    [k for k in hist[_last_seq] if k.isdigit()],
                                    key=int,
                                )
                                if sub_keys:
                                    _fb = ((hist[_last_seq][sub_keys[-1]]
                                            .get("response") or {})
                                           .get("text", "") or "")
                                    persona_responses = [(persona_responses[0][0], _fb)]
                        except Exception:
                            pass

                    for _pname, _resp_text in persona_responses:
                        # Every input column (including Baseline / BaselineModel
                        # in `_preserved_cols`) is copied verbatim; only
                        # Persona / Answer / eval cols below are overwritten.
                        row = {c: df_in.at[idx, c] for c in input_cols}
                        row["Persona"] = _pname
                        row["Answer"] = _resp_text

                        # Evaluation vs Ground Truth (per persona).
                        verdict = score = match = seq_ratio = token_f1 = ""
                        eval_summary = ""
                        if has_gt:
                            gt = str(df_in.at[idx, "Ground Truth"]).strip()
                            if gt and gt.lower() != "nan":
                                try:
                                    _, _, _ev, _, _, _ = dmt.eval_answer_vs_groundtruth(
                                        svc, usr, q, _resp_text, gt
                                    )
                                    verdict      = _ev.get("verdict", "")
                                    score        = _ev.get("score", "")
                                    match        = "Y" if _ev.get("exact_match") else "N"
                                    seq_ratio    = _ev.get("seq_ratio", "")
                                    token_f1     = _ev.get("token_f1", "")
                                    eval_summary = _ev.get("summary", "")
                                except Exception as e:
                                    eval_summary = f"[Eval error] {type(e).__name__}: {e}"
                        row["Verdict"]   = verdict
                        row["Score"]     = score
                        row["Match"]     = match
                        row["Seq Ratio"] = seq_ratio
                        row["Token F1"]  = token_f1
                        row["Eval"]      = eval_summary

                        output_rows.append(row)
                        _done += 1
                        _bump_status(_done, total_processable)

                result_dfs[sheet_name] = pd.DataFrame(output_rows, columns=_out_cols)

            # Save completed xlsx into the session folder. One sheet per input
            # sheet, preserving the original sheet name AND (best-effort) the
            # source xlsx's cell formatting — falls back to a fresh pandas
            # write when row counts don't match (e.g. multi-persona expansion).
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            sess = dms.DigiMSession(sid, sname)
            out_path = Path(sess.session_folder_path) / f"batch_results_{ts}.xlsx"
            _write_output_xlsx(xlsx_path, sheet_dfs, result_dfs, out_path)

        with st.expander("Batch Test (upload Q&A xlsx)", expanded=False):
            st.markdown(
                "Upload an Excel with a `Question` column (required) and an optional "
                "`Ground Truth` column. **Multi-sheet xlsx** is supported — every "
                "sheet with a `Question` column is auto-detected; the dropdown "
                "lets you target a specific sheet or run them all. Each row is run as one chat turn on the "
                "**current session** using the **current chat settings** (Web Search, "
                "Memory, Thinking, Books, etc.). If `Ground Truth` is set, the answer "
                "is evaluated against it via `eval_answer_vs_groundtruth`, which "
                "produces a deterministic match (exact / SequenceMatcher / token-F1) "
                "plus an LLM-judged verdict (○ / △ / ✕) and a 0–100 score. The "
                "completed Excel (with `Answer`, `Verdict`, `Score`, `Match`, "
                "`Seq Ratio`, `Token F1`, `Eval` columns filled) is saved to the "
                "session folder and downloadable below.\n\n"
                "**`Baseline` / `BaselineModel` columns** — if present in the input, "
                "they are preserved verbatim in the output. No per-row evaluation is "
                "run on the Baseline text (downstream evaluators such as Personal "
                "Evaluation consume them in aggregate).\n\n"
                "**Eval only mode** — check `Eval only (re-evaluate Answer(AI) ↔ Ground Truth)` "
                "to skip the agent invocation and just re-run `eval_answer_vs_groundtruth` on "
                "the existing `Answer` + `Ground Truth` columns. Requires both columns to be "
                "filled; the `Question` column is used as evaluation context when present but "
                "isn't required. Fast/cheap when you only want to refresh Verdict / Score / Match / Eval.\n\n"
                "**Memory control (per-row)** — add an optional `No` column (row id) and "
                "`MemoryNo` column to drive memory access per row: `All` = full history (default "
                "memory pipeline), comma-separated ids (e.g. `1,3`) = load ONLY the prior rows with "
                "those `No` values, empty cell or column missing = NO history. "
                "`Save Digest (BatchTest only)` (OFF = skip digest generation) is independent of the "
                "chat header toggle."
            )
            st.download_button(
                "Download sample (.xlsx)",
                data=_batch_test_sample_xlsx(),
                file_name="Sample_BatchTest.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="batch_test_sample_dl",
                help="Template with the input columns filled in as examples. The `_Columns` sheet lists what each column does.",
            )
            _batch_uploader_key = f"batch_test_uploader_{st.session_state.get('batch_test_uploader_counter', 0)}"
            _batch_file = st.file_uploader(
                "Upload Q&A Excel (.xlsx)",
                type=["xlsx"],
                key=_batch_uploader_key,
                label_visibility="collapsed",
            )

            # Eval-only toggle — decided BEFORE we pick sheets so the sheet
            # detector can look for the correct required columns.
            st.checkbox(
                "Eval only (re-evaluate Answer(AI) ↔ Ground Truth)",
                value=False,
                key="batch_eval_only",
                help=(
                    "When ON, only the existing `Answer` and `Ground Truth` columns in the uploaded "
                    "Excel are used to re-run `eval_answer_vs_groundtruth`, overwriting the "
                    "Verdict / Score / Match / Seq Ratio / Token F1 / Eval columns."
                    "The agent call is skipped, so the `Question` column is used as "
                    "reference context during evaluation (optional)."
                ),
            )
            _eval_only = bool(st.session_state.get("batch_eval_only"))

            # Sheet picker: when a file is uploaded, list every sheet that has
            # the required columns for the chosen mode.
            #   - Normal:    requires Question
            #   - Eval only: requires Answer + Ground Truth
            _target_sheet = "__ALL__"
            _q_sheets = []
            if _batch_file is not None:
                try:
                    import io as _io
                    _bytes = _batch_file.getvalue()
                    _xls = pd.ExcelFile(_io.BytesIO(_bytes))
                    for _sn in _xls.sheet_names:
                        try:
                            _head = pd.read_excel(
                                _io.BytesIO(_bytes), sheet_name=_sn, nrows=0
                            )
                            if _eval_only:
                                if ("Answer" in _head.columns
                                        and "Ground Truth" in _head.columns):
                                    _q_sheets.append(_sn)
                            else:
                                if "Question" in _head.columns:
                                    _q_sheets.append(_sn)
                        except Exception:
                            continue
                except Exception as _e:
                    st.warning(f"Failed to load sheet list: {_e}")
                if _q_sheets:
                    _opts = ["(All sheets)"] + _q_sheets
                    _picker_label = (
f"Target sheet (sheets with Answer + Ground Truth: {len(_q_sheets)})"
                        if _eval_only else
f"Target sheet (sheets with Question: {len(_q_sheets)})"
                    )
                    _picked = st.selectbox(
                        _picker_label,
                        options=_opts,
                        key=f"batch_sheet_pick_{_batch_uploader_key}",
                    )
                    _target_sheet = "__ALL__" if _picked == "(All sheets)" else _picked
                else:
                    st.warning(
                        "No sheet with both `Answer` and `Ground Truth` columns was found."
                        if _eval_only else
                        "No sheet with a `Question` column was found."
                    )
            _bc1, _bc2 = st.columns([1, 1])
            _bc2.checkbox(
                "Save Digest (BatchTest only)",
                value=False,
                key="batch_save_digest",
                disabled=_eval_only,
                help=(
                    "Independent toggle for batch testing only. When OFF, per-row digest "
                    "generation is suppressed to save cost/time on large runs. Independent "
                    "of the Chat-header Save Digest."
                    " (Disabled under Eval only mode — digest is never generated then.)"
                ),
            )
            _can_run_batch = (
                bool(_batch_file) and bool(_q_sheets)
                and not bool(st.session_state._bg_task)
            )
            _run_label = (
                "Run Eval Only (Re-evaluate)" if _eval_only else "Run Batch Test"
            )
            if _bc1.button(_run_label, key="batch_test_run", disabled=not _can_run_batch):
                # Persist the uploaded file to temp so the bg thread can re-read it
                _ts_in = datetime.now().strftime("%Y%m%d_%H%M%S")
                _saved_path = Path(temp_folder_path) / f"batch_input_{_ts_in}_{_batch_file.name}"
                _saved_path.write_bytes(_batch_file.getbuffer())

                # Snapshot current chat settings exactly like the normal chat handler does,
                # except force STREAM_MODE=False (batch runs sequential, no streaming UI).
                _bt_execution = {
                    # MEMORY_USE is decided per-row inside _run_batch_bg
                    # from the `MemoryNo` column. MEMORY_SAVE follows the
                    # chat header `Memory Save` (so the user keeps control
                    # of whether batch rows land in chat_memory.json);
                    # when the input has a `MemoryNo` column, _run_batch_bg
                    # auto-promotes MEMORY_SAVE to True so the seq map can
                    # resolve later rows that reference earlier ones.
                    "MEMORY_USE":        False,
                    "MEMORY_SAVE":       st.session_state.memory_save,
                    "MEMORY_SIMILARITY": st.session_state.memory_similarity,
                    "MAGIC_WORD_USE":    st.session_state.magic_word_use,
                    "STREAM_MODE":       False,
                    "SAVE_DIGEST":       st.session_state.batch_save_digest,
                    "META_SEARCH":       st.session_state.meta_search,
                    "RAG_QUERY_GENE":    st.session_state.RAG_query_gene,
                    "WEB_SEARCH":        st.session_state.web_search,
                    "WEB_SEARCH_ENGINE": st.session_state.get("web_search_engine", ""),
                    "WEB_SEARCH_GUARDRAIL": st.session_state.get("web_search_guardrail", True),
                    "WEB_SEARCH_MAX_QUERIES": st.session_state.get("web_search_max_queries"),
                    "CITE_KNOWLEDGE":    st.session_state.cite_knowledge,
                    "DIAGRAM_MODE":      st.session_state.diagram_mode,
                    "EMPHASIS_MODE":     st.session_state.emphasis_mode,
                    "PRIVATE_MODE":      st.session_state.private_mode,
                    "THINKING_MODE":     st.session_state.thinking_mode,
                    "MAX_PERSONAS":      int(st.session_state.get("max_personas", 3)),
                    "PERSONAS_ALL":      bool(st.session_state.get("personas_all", False)),
                    "PERSONAS_SELECTED_ONLY": True,
                    "PERSONAS_MODE":     st.session_state.get("personas_mode", "INDEPENDENT"),
                    "DISCUSSION_MAX_ROUNDS": int(st.session_state.get("discussion_max_rounds", 2)),
                    "DISCUSSION_MAX_TOKENS": int(st.session_state.get("discussion_max_tokens", 0)),
                    "DISCUSSION_MAX_REMARKS": int(st.session_state.get("discussion_max_remarks", 6)),
                    "DISCUSSION_SPEAKER_BIAS": float(st.session_state.get("discussion_speaker_bias", 1.0)),
                }
                if st.session_state.get("discussion_rules") is not None:
                    _bt_execution["DISCUSSION_RULES"] = st.session_state.discussion_rules
                if "user_memory_layers_now" in st.session_state:
                    _bt_execution["USER_MEMORY_LAYERS"] = list(st.session_state.user_memory_layers_now or [])

                # Resolve sidebar-selected personas the same way the chat handler does,
                # so a batch run honors the active multi-persona / ORG selection.
                _bt_resolved_personas = []
                _bt_selected_pids = list(st.session_state.get("selected_persona_ids") or [])
                _bt_selected_org = st.session_state.get("selected_org")
                if _bt_selected_pids and _bt_selected_org:
                    _bt_persona_files = st.session_state.agent_data.get("PERSONA_FILES") or None
                    _bt_persona_source = st.session_state.agent_data.get("PERSONA_SOURCE")
                    try:
                        _bt_candidates = dap.find_personas_by_org(
                            _bt_selected_org,
                            template_agent=st.session_state.agent_file,
                            persona_files=_bt_persona_files,
                            source=_bt_persona_source,
                        )
                        _bt_by_id = {p["persona_id"]: p for p in _bt_candidates}
                        _bt_resolved_personas = [
                            _bt_by_id[pid] for pid in _bt_selected_pids if pid in _bt_by_id
                        ]
                    except Exception:
                        _bt_resolved_personas = []

                _bt_params = {
                    "xlsx_path": str(_saved_path),
                    "target_sheet": _target_sheet,
                    "bg_status_path": _bg_task_path(),
                    "service_info": dict(st.session_state.web_service),
                    "user_info": dict(st.session_state.web_user),
                    "session_id": st.session_state.session.session_id,
                    "session_name": st.session_state.session.session_name,
                    "agent_file": st.session_state.agent_file,
                    "execution": _bt_execution,
                    "personas": _bt_resolved_personas,
                    "org": _bt_selected_org,
                    # Eval-only mode: _run_batch_bg branches early and only
                    # re-evaluates existing Answer/Ground Truth pairs.
                    "eval_only": _eval_only,
                }
                # Reset the uploader so the same file isn't accidentally re-run
                st.session_state["batch_test_uploader_counter"] = (
                    st.session_state.get("batch_test_uploader_counter", 0) + 1
                )
                _bg_label = (
                    "Re-evaluating Answer vs Ground Truth..."
                    if _eval_only else "Running batch Q&A..."
                )
                _run_bg_task("batch_test", _bg_label, _run_batch_bg, _bt_params)
                st.rerun()

            # Results — pick a past run from the session folder (default = newest),
            # download the xlsx, and view summary metrics / charts. The LLM
            # critique is on-demand and cached to a sibling `.critique.md`.
            try:
                _batch_results = sorted(
                    Path(st.session_state.session.session_folder_path).glob("batch_results_*.xlsx")
                )
            except Exception:
                _batch_results = []
            if _batch_results:
                import json as _ra_json
                st.markdown("---")
                st.markdown("### Results")
                _result_options = [_p.name for _p in reversed(_batch_results)]  # newest first
                _rc1, _rc2 = st.columns([3, 1])
                _picked_name = _rc1.selectbox(
                    f"Result file ({len(_batch_results)} files / latest by default)",
                    options=_result_options,
                    index=0,
                    key="batch_result_pick",
                )
                _selected = next(_p for _p in _batch_results if _p.name == _picked_name)
                try:
                    _rc2.markdown(" ")  # spacer to align with the selectbox label
                    _rc2.download_button(
                        "Download",
                        data=_selected.read_bytes(),
                        file_name=_selected.name,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"batch_test_dl_{_selected.name}",
                    )
                except Exception:
                    pass

                try:
                    _ra_sheets = pd.read_excel(_selected, sheet_name=None)
                except Exception as _ra_e:
                    st.warning(f"Failed to load result Excel: {_ra_e}")
                    _ra_sheets = {}

                # Cross-sheet summary
                _ra_agg_rows = []
                for _ra_sn, _ra_df in _ra_sheets.items():
                    if "Score" not in _ra_df.columns:
                        continue
                    _ra_scores = pd.to_numeric(_ra_df["Score"], errors="coerce").dropna()
                    _ra_verdicts = _ra_df.get("Verdict", pd.Series(dtype=str)).fillna("").astype(str)
                    _ra_matches = _ra_df.get("Match", pd.Series(dtype=str)).fillna("").astype(str)
                    _ra_agg_rows.append({
                        "Sheet": _ra_sn,
                        "Rows": int(len(_ra_df)),
                        "Evaluated": int(len(_ra_scores)),
                        "Score Avg": round(float(_ra_scores.mean()), 1) if len(_ra_scores) else None,
                        "Score Median": round(float(_ra_scores.median()), 1) if len(_ra_scores) else None,
                        "○": int((_ra_verdicts == "○").sum()),
                        "△": int((_ra_verdicts == "△").sum()),
                        "✕": int((_ra_verdicts == "✕").sum()),
                        "Exact Match": int((_ra_matches == "Y").sum()),
                    })
                _ra_agg_df = pd.DataFrame(_ra_agg_rows)

                if _ra_agg_df.empty:
                    st.info(
                        "No sheet has a `Score` column. Re-run with Ground Truth attached to see aggregates here."
                    )
                else:
                    st.markdown("**Cross-sheet summary**")
                    st.dataframe(_ra_agg_df, hide_index=True, use_container_width=True)

                    for _ra_sn, _ra_df in _ra_sheets.items():
                        if "Score" not in _ra_df.columns:
                            continue
                        _ra_scores = pd.to_numeric(_ra_df["Score"], errors="coerce").dropna()
                        _ra_verdicts = _ra_df.get("Verdict", pd.Series(dtype=str)).fillna("").astype(str)
                        _ra_matches = _ra_df.get("Match", pd.Series(dtype=str)).fillna("").astype(str)

                        st.markdown(f"#### {_ra_sn}")
                        _ra_c1, _ra_c2, _ra_c3, _ra_c4 = st.columns(4)
                        _ra_c1.metric("Rows", int(len(_ra_df)))
                        _ra_c2.metric(
                            "Score mean",
                            f"{_ra_scores.mean():.1f}" if len(_ra_scores) else "—",
                        )
                        if len(_ra_verdicts):
                            _ra_c3.metric("Pass rate", f"{(_ra_verdicts == '○').mean() * 100:.0f}%")
                        else:
                            _ra_c3.metric("Pass rate", "—")
                        _ra_c4.metric(
                            "Exact Match",
                            f"{int((_ra_matches == 'Y').sum())}/{int(len(_ra_df))}",
                        )

                        _ra_cc1, _ra_cc2 = st.columns(2)
                        _ra_vc = (
                            _ra_verdicts.value_counts()
                            .reindex(["○", "△", "✕"], fill_value=0)
                            .rename("count")
                        )
                        _ra_cc1.markdown("Verdict")
                        _ra_cc1.bar_chart(_ra_vc)
                        if len(_ra_scores):
                            _ra_bins = pd.cut(
                                _ra_scores,
                                bins=list(range(0, 110, 10)),
                                include_lowest=True,
                                right=True,
                            )
                            _ra_hist = _ra_bins.value_counts().sort_index()
                            _ra_hist.index = [str(_i) for _i in _ra_hist.index]
                            _ra_cc2.markdown("Score distribution")
                            _ra_cc2.bar_chart(_ra_hist)

                        _ra_show = _ra_df.copy()
                        _ra_show["__s"] = pd.to_numeric(_ra_show.get("Score"), errors="coerce")
                        _ra_show = _ra_show.dropna(subset=["__s"]).sort_values("__s").head(5)
                        if not _ra_show.empty:
                            _ra_cols = [
                                _c for _c in ("Question", "Answer", "Ground Truth",
                                              "Verdict", "Score", "Eval")
                                if _c in _ra_show.columns
                            ]
                            st.markdown(f"**Low scores ({len(_ra_show)})**")
                            st.dataframe(
                                _ra_show[_ra_cols], hide_index=True, use_container_width=True,
                            )

                    # LLM critique — on-demand, cached next to the selected xlsx
                    _ra_crit_path = _selected.with_suffix(".critique.md")
                    _ra_b1, _ra_b2 = st.columns([1, 2])
                    _ra_busy = bool(st.session_state._bg_task)
                    if _ra_b1.button(
                        "Generate LLM review", key=f"batch_critique_btn_{_selected.name}",
                        disabled=_ra_busy,
                    ):
                        _ra_worst = []
                        for _ra_sn, _ra_df in _ra_sheets.items():
                            if "Score" not in _ra_df.columns:
                                continue
                            _ra_w = _ra_df.copy()
                            _ra_w["__s"] = pd.to_numeric(_ra_w.get("Score"), errors="coerce")
                            _ra_w = _ra_w.dropna(subset=["__s"]).sort_values("__s").head(5)
                            for _, _ra_r in _ra_w.iterrows():
                                _ra_worst.append({
                                    "sheet": _ra_sn,
                                    "question": str(_ra_r.get("Question", ""))[:300],
                                    "answer": str(_ra_r.get("Answer", ""))[:500],
                                    "ground_truth": str(_ra_r.get("Ground Truth", ""))[:300],
                                    "verdict": str(_ra_r.get("Verdict", "")),
                                    "score": float(_ra_r["__s"]),
                                    "eval": str(_ra_r.get("Eval", ""))[:300],
                                })
                        try:
                            _, _, _ra_crit, _, _, _ = dmt.critique_batch_results(
                                dict(st.session_state.web_service),
                                dict(st.session_state.web_user),
                                _ra_json.dumps(
                                    _ra_agg_df.to_dict(orient="records"),
                                    ensure_ascii=False, indent=2,
                                ),
                                _ra_json.dumps(_ra_worst, ensure_ascii=False, indent=2),
                            )
                            _ra_crit_path.write_text(_ra_crit or "", encoding="utf-8")
                            st.rerun()
                        except Exception as _ra_ee:
                            st.error(f"LLM review error: {type(_ra_ee).__name__}: {_ra_ee}")
                    if _ra_crit_path.exists():
                        _ra_b2.markdown(f"_Saved: `{_ra_crit_path.name}`_")
                        try:
                            st.markdown("---")
                            st.markdown(_ra_crit_path.read_text(encoding="utf-8"))
                        except Exception:
                            pass

        # Skills expander has been moved into the "Conversation Settings"
        # expander (last section). This spot is intentionally empty.

        # Draft banner — surfaces a stashed message when the user typed something
        # while a prior turn was still running. Send is gated on the same
        # `_chat_disabled` flag the chat_input itself used to honour.
        if st.session_state.get("draft_input"):
            with st.container():
                _draft_text = st.session_state.draft_input
                # Compact preview — collapse whitespace then hard-cap at 30
                # chars so a long / multi-line draft doesn't eat half the
                # screen while a prior turn is still running. The full text
                # is still re-sent verbatim when "Send draft" is clicked.
                _draft_collapsed = " ".join(_draft_text.split())
                _draft_preview = (_draft_collapsed[:30] + "…") if len(_draft_collapsed) > 30 else _draft_collapsed
                st.info(f"📝 Draft ({len(_draft_text)} chars): {_draft_preview}")
                _dc1, _dc2 = st.columns([1, 1])
                _send_disabled = _chat_disabled or not _draft_text.strip()
                if _dc1.button("Send draft", key="draft_send_btn", disabled=_send_disabled):
                    st.session_state.pending_input = _draft_text
                    st.session_state.draft_input = ""
                    st.session_state.is_processing = True
                    _slash = _parse_slash_command(_draft_text)
                    if _slash is not None:
                        _sk_name, _sk_input = _slash
                        import DigiM_Agent as _dma_local
                        _skill_tools_map = _dma_local.normalize_skill_tools(
                            (st.session_state.get("agent_data") or {}).get("SKILL") or {}
                        )
                        if _sk_name in _skill_tools_map and _sk_input.strip():
                            st.session_state.pending_input = _sk_input
                            st.session_state.pending_slash_pick = _sk_name
                        else:
                            st.session_state.pending_skill = _slash
                    st.rerun()
                if _dc2.button("Discard", key="draft_discard_btn"):
                    st.session_state.draft_input = ""
                    st.rerun()

        # chat_input itself is always enabled — when a prior turn is still
        # running we save the submission as a draft instead of executing,
        # so the user can compose their next message in the meantime.
        if raw_input := st.chat_input("Your Message"):
            if _chat_disabled:
                st.session_state.draft_input = raw_input
                st.toast("Saved as draft while a run is in progress. Use Send draft to submit after it finishes.")
                st.rerun()
            else:
                st.session_state.pending_input = raw_input
                st.session_state.is_processing = True
                # Detect skill slash command up-front so the processing branch can route.
                _slash = _parse_slash_command(raw_input)
                if _slash is not None:
                    _sk_name, _sk_input = _slash
                    # If the picked skill is declared in the agent's new
                    # SKILL.TOOLS block, route through the practice/phase
                    # orchestrator with `_SLASH_SKILL_PICK` — HABIT runs
                    # normally with rest-of-line as user_query, and the
                    # skill fires in its declared PHASE. Fall back to the
                    # direct `_execute_skill_command` path when the skill
                    # is legacy TOOL_LIST-only or the user typed no query.
                    import DigiM_Agent as _dma_local
                    _skill_tools_map = _dma_local.normalize_skill_tools(
                        (st.session_state.get("agent_data") or {}).get("SKILL") or {}
                    )
                    if _sk_name in _skill_tools_map and _sk_input.strip():
                        st.session_state.pending_input = _sk_input
                        st.session_state.pending_slash_pick = _sk_name
                    else:
                        st.session_state.pending_skill = _slash
                st.rerun()

        if st.session_state.is_processing and st.session_state.pending_input:
            user_input = st.session_state.pending_input
            st.session_state.pending_input = ""

            # Slash-command path: run the skill against the current session and skip
            # the LLM chain entirely. Session continuity is preserved because the
            # execution is saved into chat_memory.json as a normal user/assistant turn.
            if st.session_state.get("pending_skill"):
                _skill = st.session_state.pending_skill
                st.session_state.pending_skill = None
                with st.spinner(f"Running skill: /{_skill[0]} ..."):
                    _execute_skill_command(
                        svc=dict(st.session_state.web_service),
                        usr=dict(st.session_state.web_user),
                        session=st.session_state.session,
                        agent_file=st.session_state.agent_file,
                        agent_data=st.session_state.agent_data,
                        raw_text=user_input,
                        skill_name=_skill[0],
                        skill_input=_skill[1],
                    )
                st.session_state.is_processing = False
                # The skill saved a turn of its own; same reason as _lock_monitor.
                st.session_state._history_stale = True
                st.rerun()
            # Attachment settings
            uploaded_contents = []
            if st.session_state.uploaded_files:
                for uploaded_file in st.session_state.uploaded_files:
                    uploaded_file_path = temp_folder_path + uploaded_file.name
                    with open(uploaded_file_path, "wb") as f:
                        f.write(uploaded_file.getbuffer())
                    uploaded_contents.append(uploaded_file_path)
                # Release attachments from the WebUI once consumed by the run (next render re-instantiates an empty uploader)
                st.session_state.uploaded_files = []
                st.session_state.file_uploader_key += 1

            # URL fetch (auto-detect and fetch http(s) links in the input)
            if dmuf.extract_urls(user_input):
                with st.spinner("Fetching URL content..."):
                    try:
                        _uf_result = dmuf.fetch_urls_from_text(
                            user_input,
                            temp_folder_path,
                            include_subpages=st.session_state.url_fetch_subpages,
                        )
                    except Exception as _uf_err:
                        _uf_result = {"saved_paths": [], "summaries": [], "blocked": [],
                                      "error": str(_uf_err)}
                        st.error(f"Exception fetching URL: {_uf_err}")
                for _p in _uf_result.get("saved_paths", []):
                    uploaded_contents.append(_p)
                for _s in _uf_result.get("summaries", []):
                    st.info(f"Fetched: {_s.get('title') or _s['url']} ({_s['pages']} pages) -> {_s['file']}")
                for _b in _uf_result.get("blocked", []):
                    st.warning(f"Blocked / fetch failed: {_b.get('url')} - {_b.get('reason')}")

            # Overwrite-items setup
            overwrite_items = {}
            # Engine switch (LLM)
            if st.session_state.engine_name and st.session_state.engine_name in st.session_state.agent_data.get("ENGINE", {}).get("LLM", {}):
                overwrite_items.setdefault("ENGINE", {})["LLM"] = st.session_state.agent_data["ENGINE"]["LLM"][st.session_state.engine_name]
            # Engine switch (IMAGEGEN)
            if st.session_state.imagegen_engine_name and st.session_state.imagegen_engine_name in st.session_state.agent_data.get("ENGINE", {}).get("IMAGEGEN", {}):
                overwrite_items.setdefault("ENGINE", {})["IMAGEGEN"] = st.session_state.agent_data["ENGINE"]["IMAGEGEN"][st.session_state.imagegen_engine_name]

            # PERSONALITY override (from the Personality Override expander).
            # Only fields that DIFFER from the agent JSON default are packed
            # into overwrite_items, so an unchanged expander leaves the JSON
            # personality untouched. update_dict deep-merges, so partial
            # overrides preserve other PERSONALITY keys not shown in the UI.
            _pers_default = (st.session_state.get("agent_data") or {}).get("PERSONALITY") or {}
            _pers_override = {}
            # Gate on the explicit toggle. The diff-vs-JSON rule below cannot
            # by itself tell "the user edited this" from "a widget still holds
            # the previous agent's value", so an unchecked box sends nothing.
            _po_active = bool(st.session_state.get("personality_override_on", False))
            # LANGUAGE / SPEAKING_STYLE live in their own always-visible row,
            # not inside the Personality Override expander, so they stay
            # effective regardless of the toggle.
            _PO_ALWAYS = ("LANGUAGE", "SPEAKING_STYLE")
            _PO_GATED = ("SEX", "BIRTHDAY", "NATIONALITY",
                         "BLOOD_TYPE", "RESIDENCE", "HEIGHT", "WEIGHT", "FOOT_SIZE",
                         "DOMINANT_HAND", "DOMINANT_FOOT", "HAIRSTYLE", "GLASSES",
                         "PERSONAL_COLOR", "CHARACTER")
            for _k in (_PO_ALWAYS + (_PO_GATED if _po_active else ())):
                _cur = st.session_state.get(f"po_{_k}", "")
                if str(_cur) != str(_pers_default.get(_k, "") or ""):
                    _pers_override[_k] = _cur
            # Auto-language sentinel — overrides whatever the LANGUAGE
            # selectbox says. Only sent when the box is checked, and always
            # sent when it is (regardless of the JSON default).
            if bool(st.session_state.get("po_LANG_AUTO", False)):
                _pers_override["LANGUAGE"] = "__AUTO__"
            _cur_alive = bool(st.session_state.get("po_IS_ALIVE", True))
            if _po_active and _cur_alive != bool(_pers_default.get("IS_ALIVE", True)):
                _pers_override["IS_ALIVE"] = _cur_alive
            _fam_str = st.session_state.get("po_FAMILY_STR", "")
            _fam_list = [x.strip() for x in _fam_str.split("/") if x.strip()]
            _def_fam = _pers_default.get("FAMILY") or []
            if isinstance(_def_fam, list):
                _def_fam_norm = [str(x) for x in _def_fam]
            else:
                _def_fam_norm = [str(_def_fam)] if _def_fam else []
            if _po_active and _fam_list != _def_fam_norm:
                _pers_override["FAMILY"] = _fam_list
            _big5_default = _pers_default.get("BIG5") or {}
            _big5_cur = {}
            _big5_changed = False
            for _bk in ("Openness", "Conscientiousness", "Extraversion", "Agreeableness", "Neuroticism"):
                _bv = st.session_state.get(f"po_BIG5_{_bk}")
                try:
                    _bv = float(_bv) if _bv is not None else float(_big5_default.get(_bk, 0.5))
                except (TypeError, ValueError):
                    _bv = float(_big5_default.get(_bk, 0.5))
                _big5_cur[_bk] = _bv
                try:
                    _big5_changed = _big5_changed or (abs(_bv - float(_big5_default.get(_bk, 0.5))) > 1e-9)
                except (TypeError, ValueError):
                    _big5_changed = True
            if _po_active and _big5_changed:
                _pers_override["BIG5"] = _big5_cur
            if _pers_override:
                overwrite_items["PERSONALITY"] = _pers_override

            # Temporary Override — HABIT / KNOWLEDGE / BOOK / SKILL flips
            # for this session only, deep-merged onto the agent JSON below.
            _tempoverride = _collect_temporary_override(st.session_state.agent_data)
            for _sec, _val in _tempoverride.items():
                if _sec in overwrite_items and isinstance(overwrite_items[_sec], dict) and isinstance(_val, dict):
                    overwrite_items[_sec].update(_val)
                else:
                    overwrite_items[_sec] = _val

            # Knowledge addition
            add_knowledges = []
            # BOOK setup (only include books still effectively active given
            # the Temporary Override widgets)
            if st.session_state.book_selected:
                _active_book_names = set(_session_active_book_names(
                    st.session_state.agent_data))
                for book_data in st.session_state.agent_data["BOOK"]:
                    if book_data["RAG_NAME"] in st.session_state.book_selected \
                            and book_data["RAG_NAME"] in _active_book_names:
                        add_knowledges.append(book_data)

            # Situation setup
            situation = {}
            situation["TIME"] = time_setting
            situation["SITUATION"] = situation_setting
            # Persist the mode, not just the resolved timestamp: a "Real Date"
            # turn stores a concrete time, which on reload is indistinguishable
            # from "Custom Date" and would pin the session to a stale clock.
            situation["TIME_MODE"] = st.session_state.time_mode

            # Execution settings
            execution = {}
            execution["MEMORY_USE"] = st.session_state.memory_use
            execution["MEMORY_SAVE"] = st.session_state.memory_save
            execution["MEMORY_SIMILARITY"] = st.session_state.memory_similarity
            execution["MAGIC_WORD_USE"] = st.session_state.magic_word_use
            execution["STREAM_MODE"] = st.session_state.stream_mode
            execution["SAVE_DIGEST"] = st.session_state.save_digest
            execution["META_SEARCH"] = st.session_state.meta_search
            execution["RAG_QUERY_GENE"] = st.session_state.RAG_query_gene
            execution["WEB_SEARCH"] = st.session_state.web_search
            execution["WEB_SEARCH_ENGINE"] = st.session_state.get("web_search_engine", "")
            execution["WEB_SEARCH_GUARDRAIL"] = st.session_state.get("web_search_guardrail", True)
            execution["WEB_SEARCH_MAX_QUERIES"] = st.session_state.get("web_search_max_queries")
            # INSERT_CITATIONS not set explicitly — defaults to True in
            # DigiM_Execute._parse_execution_settings, so the citation injector
            # fires automatically whenever there are citable sources.
            execution["CITE_KNOWLEDGE"] = st.session_state.cite_knowledge
            execution["DIAGRAM_MODE"] = st.session_state.diagram_mode
            execution["EMPHASIS_MODE"] = st.session_state.emphasis_mode
            execution["PRIVATE_MODE"] = st.session_state.private_mode
            execution["THINKING_MODE"] = st.session_state.thinking_mode
            # User Memory: current checkbox state takes top priority (reflected immediately regardless of Save)
            if "user_memory_layers_now" in st.session_state:
                execution["USER_MEMORY_LAYERS"] = list(st.session_state.user_memory_layers_now or [])
            _targets = st.session_state.thinking_targets if st.session_state.thinking_mode else []
            execution["THINKING_TARGETS"] = dma.thinking_targets_to_flags(_targets)

            # Start execution in the background (pre-locked)
            import threading
            # Checking and taking the lock in one step: the API or another
            # window may have started a turn on this session since the page drew.
            if not dms.acquire_session_lock(st.session_state.session.session_id,
                                            status_path=st.session_state.session.session_status_path):
                # Same outcome as sending while the page already showed LOCKED:
                # keep the text as a draft rather than dropping it.
                st.session_state.draft_input = user_input
                st.session_state.is_processing = False
                st.toast("Saved as draft: this session started a turn in another window or the API. "
                         "Use Send draft after it finishes.")
                st.rerun()
            execution["_PRE_LOCKED"] = True
            # SKILL orchestrator: slash-picked skill flows here so the phased
            # runner in DigiMatsuExecute_Practice can execute it in whatever
            # PHASE the agent JSON declares for that name.
            _pending_slash_pick = st.session_state.pop("pending_slash_pick", None)
            if _pending_slash_pick:
                execution["_SLASH_SKILL_PICK"] = _pending_slash_pick
            # Manual SKILL multiselect (Thinking Mode OFF). Explicit user
            # choice, so it ranks just below a slash command.
            _manual_skills = list(st.session_state.get("skill_selected") or [])
            if _manual_skills:
                execution["_MANUAL_SKILL_PICKS"] = _manual_skills
            # Picks that are only on by DEFAULT travel separately so Thinking
            # can decline them; the executor treats them as orders when
            # Thinking has no say this turn.
            _cand_skills = [_s for _s in (st.session_state.get("skill_candidates") or [])
                             if _s in _manual_skills]
            if _cand_skills:
                execution["_CANDIDATE_SKILL_PICKS"] = _cand_skills
            # Phase 7: inject PersonaSelector cap into execution
            execution["MAX_PERSONAS"] = int(st.session_state.get("max_personas", 3))
            execution["PERSONAS_ALL"] = bool(st.session_state.get("personas_all", False))
            execution["PERSONAS_SELECTED_ONLY"] = True
            execution["PERSONAS_MODE"] = st.session_state.get("personas_mode", "INDEPENDENT")
            execution["DISCUSSION_MAX_ROUNDS"] = int(st.session_state.get("discussion_max_rounds", 2))
            execution["DISCUSSION_MAX_TOKENS"] = int(st.session_state.get("discussion_max_tokens", 0))
            execution["DISCUSSION_MAX_REMARKS"] = int(st.session_state.get("discussion_max_remarks", 6))
            execution["DISCUSSION_SPEAKER_BIAS"] = float(st.session_state.get("discussion_speaker_bias", 1.0))
            if st.session_state.get("discussion_rules") is not None:
                execution["DISCUSSION_RULES"] = st.session_state.discussion_rules
            execution["MAX_THINKING_TURNS"] = int(st.session_state.get("max_thinking_turns", 1))
            # Resolve the selected persona IDs into real persona dicts
            _resolved_personas = []
            _selected_pids = list(st.session_state.get("selected_persona_ids") or [])
            if _selected_pids and st.session_state.get("selected_org"):
                _persona_files = st.session_state.agent_data.get("PERSONA_FILES") or None
                _persona_source = st.session_state.agent_data.get("PERSONA_SOURCE")
                try:
                    _candidates = dap.find_personas_by_org(
                        st.session_state.selected_org,
                        template_agent=st.session_state.agent_file,
                        persona_files=_persona_files,
                        source=_persona_source,
                    )
                    _by_id = {p["persona_id"]: p for p in _candidates}
                    _resolved_personas = [_by_id[pid] for pid in _selected_pids if pid in _by_id]
                except Exception:
                    _resolved_personas = []

            # Include Query: if the previous seq is MEMORY_FLG=N (multi-persona etc.), embed every
            # sub_seq response at the head of the user input. RAG query still uses the original input (rag_query_text).
            _enriched_input = user_input
            _rag_query_text = ""
            if st.session_state.get("include_query"):
                try:
                    _hist = st.session_state.session.chat_history_active_dict or {}
                    if _hist:
                        _max_seq = max(_hist.keys(), key=int)
                        _seq_block = _hist.get(_max_seq, {})
                        _setting = _seq_block.get("SETTING", {})
                        # Parallel personas mark the turn MEMORY_FLG=N; a practice
                        # with chain PERSONAS marks each answer instead, and the
                        # checkbox is offered for both.
                        _n_personas = sum(
                            1 for _k, _v in _seq_block.items()
                            if _k != "SETTING" and ((_v or {}).get("setting") or {}).get("persona_id"))
                        if _setting.get("MEMORY_FLG", "Y") == "N" or _n_personas >= 2:
                            _persona_blobs = []
                            for _ssk in sorted([k for k in _seq_block.keys() if k != "SETTING"], key=int):
                                _sub = _seq_block[_ssk]
                                _resp = (_sub.get("response") or {}).get("text") or ""
                                _pname = (_sub.get("setting") or {}).get("persona_name") or (_sub.get("setting") or {}).get("name") or ""
                                if _resp:
                                    _persona_blobs.append(f"- {_pname}:\n{_resp}")
                            if _persona_blobs:
                                _enriched_input = (
                                    "[Each persona's previous response]\n" + "\n\n".join(_persona_blobs)
                                    + "\n\n[Current question]\n" + user_input
                                )
                                _rag_query_text = user_input
                except Exception:
                    pass

            _bg_params = {
                "service_info": dict(st.session_state.web_service),
                "user_info": dict(st.session_state.web_user),
                "session_id": st.session_state.session.session_id,
                "session_name": st.session_state.session.session_name,
                "agent_file": st.session_state.agent_file,
                "user_input": _enriched_input,
                "rag_query_text": _rag_query_text,
                "uploaded_contents": uploaded_contents,
                "situation": situation,
                "overwrite_items": overwrite_items,
                "add_knowledges": add_knowledges,
                "execution": execution,
                "personas": _resolved_personas,
                "org": st.session_state.get("selected_org"),
            }
            st.session_state._bg_user_input = user_input

            def _run_bg(params):
                _exec_error = ""
                # A tab that has not picked up the generated name yet still says
                # "New Chat"; without this its next turn named the session again.
                _stored_name = dms.get_session_name(params["session_id"])
                if params["session_name"] in ("", "New Chat") and _stored_name not in ("", "New Chat"):
                    params["session_name"] = _stored_name
                # The name needs only the input, so it is made while the turn runs.
                # It is saved after the turn: the rename rewrites every row, and the
                # turn's rows carry the name it started with.
                _name_box, _name_job = {}, None
                if params["session_name"] in ("", "New Chat"):
                    def _gen_name():
                        try:
                            _name_box["name"] = dmt.gene_session_name(
                                params["service_info"], params["user_info"],
                                params["session_id"], params["session_name"], "", params["user_input"])[2]
                        except Exception as _ne:
                            _logging.getLogger(__name__).warning("session name generation failed: %s", _ne)
                    _name_job = threading.Thread(target=_gen_name, daemon=True)
                    _name_job.start()
                try:
                    for _ in dme.DigiMatsuExecute_MultiPersona(
                        params["service_info"], params["user_info"],
                        params["session_id"], params["session_name"],
                        params["agent_file"], params["user_input"],
                        params["uploaded_contents"], params["situation"],
                        params["overwrite_items"], params["add_knowledges"],
                        params["execution"], params.get("personas") or [],
                        in_rag_query_text=params.get("rag_query_text") or "",
                        in_org=params.get("org"),
                    ):
                        pass  # Drain chunks (results are saved to chat_memory.json)
                except Exception as e:
                    _exec_error = str(e)
                    # Persist full traceback + context to <session>/errors.log AND the global log
                    _ctx = {
                        "where": "WebDigiMatsuAgent._run_bg",
                        "session_id": params.get("session_id"),
                        "agent_file": params.get("agent_file"),
                        "user_input_head": (params.get("user_input") or "")[:200],
                        "personas": [
                            p.get("persona_id") for p in (params.get("personas") or [])
                            if isinstance(p, dict)
                        ],
                        "org": params.get("org"),
                    }
                    try:
                        dms.save_global_error_log(e, context=_ctx)
                    except Exception:
                        pass
                    try:
                        dms.DigiMSession(params["session_id"]).save_error_log(e, context=_ctx)
                    except Exception:
                        pass
                # Save the generated session name (don't skip on error either)
                if _name_job is not None:
                    _name_job.join(timeout=120)
                    try:
                        if _name_box.get("name") and dms.get_session_name(params["session_id"]) in ("", "New Chat"):
                            dms.DigiMSession(params["session_id"], params["session_name"]).chg_session_name(_name_box["name"])
                    except Exception:
                        pass
                # Record into status only on error (UNLOCK is handled inside DigiMatsuExecute_Practice)
                if _exec_error:
                    _session = dms.DigiMSession(params["session_id"])
                    # The digest thread may still be running; record the error after UNLOCK completes
                    import time as _time
                    for _ in range(30):
                        if _session.get_status() != "LOCKED":
                            break
                        _time.sleep(1)
                    _session.save_status("UNLOCKED", error=_exec_error)

            thread = threading.Thread(target=_run_bg, args=(_bg_params,), daemon=True)
            thread.start()
            st.rerun()

if __name__ == "__main__":
    main()
