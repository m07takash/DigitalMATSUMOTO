"""Text to speech: an answer read aloud in the voice of the agent or persona
that gave it.

ENGINE.TTS in the agent JSON lists the speech engines, as ENGINE.LLM does
(FUNC_NAME is a generate_speech_* function in DigiM_FoundationModel).
PERSONALITY.VOICE names the voice. A persona's personality replaces the
agent's (as in DigiM_Agent._apply_persona), so a persona's VOICE goes in its
own personality (the personality column in Notion / Excel / RDB); a persona
whose personality has no VOICE speaks in the engine's default voice.

    "VOICE": {"VOICE_NAME": "Schedar", "STYLE": "...",
              "BY_ENGINE": {"<engine name>": {"VOICE_NAME": "..."}}}

Audio is made on request and kept: a turn's file lives in the session folder
(speech/), so playing it again costs nothing and it goes when the session goes.
"""
import hashlib
import io
import json
import os
import re
import time
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor

import DigiM_Agent as dma
import DigiM_FoundationModel as dmfm
import DigiM_Util as dmu

# Characters per engine call. Long answers are split at sentence ends and
# made in parallel: one call of 1,160 characters took about 30 seconds, so
# smaller pieces bring a long answer's wait down to that of one piece.
MAX_CHARS_PER_CALL = 400
_PARALLEL = 4

_system_setting = dmu.read_yaml_file("setting.yaml") or {}
_temp_folder = _system_setting.get("TEMP_FOLDER", "user/common/temp/")


# ---------- configuration ----------
def tts_engines(agent_data):
    """{name: engine entry} of ENGINE.TTS, active ones only. Accepts the
    flattened form (one entry with FUNC_NAME) too."""
    conf = ((agent_data or {}).get("ENGINE") or {}).get("TTS") or {}
    if not isinstance(conf, dict):
        return {}
    if "FUNC_NAME" in conf:
        return {conf.get("NAME") or "TTS": conf}
    return {k: v for k, v in conf.items()
            if k != "DEFAULT" and isinstance(v, dict) and dma.is_entry_active(v)}


def default_engine_name(agent_data):
    engines = tts_engines(agent_data)
    conf = ((agent_data or {}).get("ENGINE") or {}).get("TTS") or {}
    default = conf.get("DEFAULT") if isinstance(conf, dict) else None
    return default if default in engines else next(iter(engines), "")


_VOICE_SET = {}
_VOICE_SET_TTL = 60


def voice_configured(agent_file, persona_id=""):
    """Whether the speaker of an answer has a voice set (VOICE in its
    personality, or voice_name on the default TTS engine). The WebUI shows
    Speak only then. Asked per answer bubble on every rerun, so the answer is
    kept until the agent file changes or a minute passes (a persona's voice
    lives in Notion)."""
    try:
        agent_file = dma.resolve_agent_file(agent_file)
        mtime = os.path.getmtime(os.path.join(dma.agent_folder_path, agent_file))
    except Exception:
        return False
    key = (agent_file, persona_id or "")
    hit = _VOICE_SET.get(key)
    if hit and hit[0] == mtime and time.time() - hit[1] < _VOICE_SET_TTL:
        return hit[2]
    ok = False
    try:
        agent_data = dma._read_agent_json(agent_file)
        engines = tts_engines(agent_data)
        if engines:
            name = default_engine_name(agent_data)
            voice = resolve_voice(agent_data, _persona(agent_file, persona_id), name)
            ok = bool(voice.get("VOICE_NAME") or (engines[name].get("PARAMETER") or {}).get("voice_name"))
    except Exception:
        ok = False
    _VOICE_SET[key] = (mtime, time.time(), ok)
    return ok


def resolve_voice(agent_data, persona, engine_name):
    """VOICE of the persona that answered, or of the agent when none did, with
    the entry for this engine in BY_ENGINE laid over it."""
    personality = (persona or {}).get("personality") or (agent_data or {}).get("PERSONALITY")
    voice = dict(((personality or {}) if isinstance(personality, dict) else {}).get("VOICE") or {})
    by_engine = voice.pop("BY_ENGINE", None) or {}
    voice.update((by_engine.get(engine_name) or {}) if isinstance(by_engine, dict) else {})
    return voice


def _persona(agent_file, persona_id):
    if not persona_id:
        return None
    import DigiM_AgentPersona as dap
    return next((p for p in dap.load_personas(template_agent=agent_file)
                 if p.get("persona_id") == persona_id), None)


# ---------- text ----------
_CODE_BLOCK = re.compile(r"```.*?```", re.S)
_CITATION = re.compile(r"\[\d+(?:\s*[,，、\-–]\s*\d+)*\]")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}.*$", re.M)


def speech_text(text):
    """What is read aloud: the answer body without reference sections,
    diagrams, code, citation numbers, links or Markdown marks."""
    text = dmu.answer_body(text or "")
    text = _CODE_BLOCK.sub("", text)
    text = _IMAGE.sub("", text)
    text = _LINK.sub(r"\1", text)
    text = _URL.sub("", text)
    text = _CITATION.sub("", text)
    text = _TABLE_RULE.sub("", text)
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|"):
            line = "、".join(c.strip() for c in line.strip("|").split("|") if c.strip())
        line = re.sub(r"^(#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)", "", line)
        line = re.sub(r"(\*\*|__|\*|`|~~)", "", line)
        if line:
            lines.append(line)
    return "\n".join(lines).strip()


def _chunks(text, limit=MAX_CHARS_PER_CALL):
    sentences = re.findall(r"[^。！？!?\n]*[。！？!?\n]?", text)
    out, cur = [], ""
    for s in sentences:
        if not s:
            continue
        while len(s) > limit:
            if cur:
                out.append(cur); cur = ""
            out.append(s[:limit]); s = s[limit:]
        if len(cur) + len(s) > limit and cur:
            out.append(cur); cur = ""
        cur += s
    if cur.strip():
        out.append(cur)
    return [c.strip() for c in out if c.strip()]


# ---------- audio ----------
def _pcm(data, mime):
    """(channels, sample width, rate, frames) of a WAV or raw 16-bit PCM reply."""
    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data)) as w:
            return w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())
    m = re.search(r"rate=(\d+)", mime or "")
    return 1, 2, int(m.group(1)) if m else 24000, data


def synthesize(text, engine, voice):
    """(WAV bytes, seconds) for `text`, made in pieces and joined."""
    pieces = _chunks(text)
    if not pieces:
        raise ValueError("There is nothing to read aloud.")

    def _one(piece):
        # One retry: a piece that usually takes 15 seconds once hung for four
        # minutes and failed, and the same request went through right after.
        try:
            data, mime = dmfm.call_function_by_name(engine["FUNC_NAME"], piece, engine, voice)
        except Exception:
            data, mime = dmfm.call_function_by_name(engine["FUNC_NAME"], piece, engine, voice)
        return _pcm(data, mime)

    with ThreadPoolExecutor(max_workers=min(_PARALLEL, len(pieces))) as ex:
        parts = list(ex.map(_one, pieces))
    ch, width, rate = parts[0][:3]
    if any(p[:3] != (ch, width, rate) for p in parts):
        raise ValueError("The engine returned pieces in different audio formats.")
    frames = b"".join(p[3] for p in parts)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(width); w.setframerate(rate); w.writeframes(frames)
    return buf.getvalue(), round(len(frames) / (ch * width * rate), 1)


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _speak(agent_file, persona_id, text, engine_name, out_dir, stem):
    agent_file = dma.resolve_agent_file(agent_file)
    agent_data = dma._read_agent_json(agent_file)
    engines = tts_engines(agent_data)
    if not engines:
        raise ValueError(f"{agent_file} has no ENGINE.TTS.")
    name = engine_name or default_engine_name(agent_data)
    if name not in engines:
        raise ValueError(f"TTS engine {name!r} is not in {agent_file} ({', '.join(engines)}).")
    engine = engines[name]
    if not str(engine.get("FUNC_NAME", "")).startswith("generate_speech_") or not hasattr(dmfm, engine["FUNC_NAME"]):
        raise ValueError(f"TTS engine {name!r}: FUNC_NAME {engine.get('FUNC_NAME')!r} is not a speech function.")
    voice = resolve_voice(agent_data, _persona(agent_file, persona_id), name)
    spoken = speech_text(text)
    if not spoken:
        raise ValueError("There is nothing to read aloud.")
    # The file is named by what it holds, so a changed answer, voice or engine
    # makes a new one instead of playing a stale file.
    digest = hashlib.md5(json.dumps([engine.get("FUNC_NAME"), engine.get("MODEL"), engine.get("PARAMETER"),
                                     voice, spoken], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]
    path = os.path.join(out_dir, f"{stem}_{digest}.wav")
    cached = os.path.isfile(path)
    seconds = None
    if not cached:
        data, seconds = synthesize(spoken, engine, voice)
        _write(path, data)
    if seconds is None:
        with wave.open(path) as w:
            seconds = round(w.getnframes() / w.getframerate(), 1)
    return {"path": path, "cached": cached, "engine": name, "model": engine.get("MODEL", ""),
            "voice": voice.get("VOICE_NAME") or (engine.get("PARAMETER") or {}).get("voice_name", ""),
            "chars": len(spoken), "seconds": seconds}


# ---------- entry points ----------
def speak_turn(session_id, seq, sub_seq, engine_name=None, session=None, base_path=""):
    """Read one answer of a session aloud, in the voice of whoever gave it."""
    if session is None:
        import DigiM_Session as dms
        session = dms.DigiMSession(session_id, base_path=base_path)
    entry = ((session.chat_history_dict or {}).get(str(seq)) or {}).get(str(sub_seq))
    if not isinstance(entry, dict):
        raise LookupError(f"Turn {seq}-{sub_seq} is not in session {session_id}.")
    setting = entry.get("setting") or {}
    if setting.get("type") != "LLM":
        raise ValueError(f"Turn {seq}-{sub_seq} is not an answer ({setting.get('type')}).")
    return _speak(setting.get("agent_file") or "", setting.get("persona_id") or "",
                  (entry.get("response") or {}).get("text") or "", engine_name,
                  os.path.join(session.session_folder_path, "speech"), f"{seq}-{sub_seq}")


def speak_text(agent_file, text, persona_id="", engine_name=None):
    """Read any text aloud in an agent's (or persona's) voice. Kept under
    TEMP_FOLDER/speech, so the same request is not paid for twice."""
    return _speak(agent_file, persona_id, text, engine_name,
                  os.path.join(_temp_folder, "speech"), "text")
