#!/usr/bin/env python3
"""Point every agent, embedding, transcription and web search at Azure or AWS
(closed networks) in one go, and list what has to be deployed there.

    python3 scripts/switch_cloud.py azure            # the plan only; nothing is written
    python3 scripts/switch_cloud.py azure --apply    # write it (a snapshot is kept first)
    python3 scripts/switch_cloud.py aws --apply
    python3 scripts/switch_cloud.py restore <snapshot folder>
    python3 scripts/switch_cloud.py status           # which provider each agent runs on now

Run from the app folder, then restart the WebUI / API / scheduler: system.env
and setting.yaml are read at start-up.

Agents: in ENGINE.LLM / ENGINE.IMAGEGEN the provider's engines become ACTIVE
and DEFAULT, every other engine ACTIVE=false. An agent without one gets a copy
of its GPT engine for the provider. Things the provider has no path for here
(AWS: images, embedding, transcription; both: read-aloud) are left as they are
and listed, as are persona Engine settings that point elsewhere.
"""
import argparse
import copy
import json
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

GPT_LLM = {"generate_response_T_gpt", "generate_response_T_gpt_chatcompletion", "generate_response_T_gpt_response"}
GPT_IMAGE = {"generate_image_dalle"}
PROVIDERS = {
    "azure": {
        "label": "Azure (Azure AI Foundry / Azure OpenAI)",
        "suffix": "Azure",
        "llm_funcs": {"generate_response_T_azure_openai", "generate_response_T_azure_openai_chatcompletion",
                      "generate_response_T_azure_foundry"},
        "llm_new": "generate_response_T_azure_openai",
        "llm_model": lambda m: m,                 # deployment name; deploy it under the model's name
        "img_funcs": {"generate_image_azure_dalle"},
        "img_new": "generate_image_azure_dalle",
        "env": {"EMBED_PROVIDER": "azure", "TRANSCRIBE_PROVIDER": "azure"},
        "web_search": "AzureOpenAI",
        "search_model_key": "AZURE_OPENAI_SEARCH_MODEL",
        "env_required": ["AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_API_VERSION",
                         "AZURE_OPENAI_EMBED_MODEL", "AZURE_OPENAI_WHISPER_MODEL"],
        "model_word": "deployment",
    },
    "aws": {
        "label": "AWS (Amazon Bedrock)",
        "suffix": "Bedrock",
        "llm_funcs": {"generate_response_T_bedrock_openai", "generate_response_T_bedrock_openai_chatcompletion"},
        "llm_new": "generate_response_T_bedrock_openai",
        "llm_model": lambda m: "us.openai." + m,  # inference profile on bedrock-runtime
        "img_funcs": set(),
        "img_new": None,
        "env": {},
        "web_search": "Bedrock",
        "search_model_key": "BEDROCK_SEARCH_MODEL",
        "env_required": ["AWS_BEARER_TOKEN_BEDROCK", "BEDROCK_REGION", "BEDROCK_ENDPOINT"],
        "model_word": "model access / inference profile",
    },
}
# Env values that are names, not secrets; everything else is shown as set / not set.
PLAIN_ENV = {"EMBED_PROVIDER", "TRANSCRIBE_PROVIDER", "AZURE_OPENAI_API_VERSION", "AZURE_OPENAI_EMBED_MODEL",
             "AZURE_OPENAI_WHISPER_MODEL", "EMBEDDING_MODEL", "BEDROCK_REGION", "BEDROCK_ENDPOINT",
             "TIKTOKEN_DISABLE", "TIKTOKEN_CACHE_DIR"}


# ------------------------------------------------------------- files ----
def read_env(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
            if m and not line.lstrip().startswith("#"):
                out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def set_env(path, key, value):
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pat = re.compile(r"\s*%s\s*=" % re.escape(key))
    for i, line in enumerate(lines):
        if pat.match(line):
            lines[i] = f'{key}="{value}"'
            break
    else:
        lines.append(f'{key}="{value}"')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def yaml_value(text, key):
    m = re.search(r'^%s:\s*"?([^"\n#]*)"?' % re.escape(key), text, flags=re.M)
    return m.group(1).strip() if m else ""


def switch_web_search(text, engine):
    """WEB_SEARCH_DEFAULT -> engine; in WEB_SEARCH_ENGINES_AVAILABLE only the
    engine stays, the other entries are commented out (comments kept)."""
    text = re.sub(r'^WEB_SEARCH_DEFAULT:.*$', f'WEB_SEARCH_DEFAULT: "{engine}"', text, count=1, flags=re.M)
    lines, out, in_block, seen = text.split("\n"), [], False, False
    for line in lines:
        if line.startswith("WEB_SEARCH_ENGINES_AVAILABLE:"):
            in_block = True
            out.append(line)
            continue
        if in_block:
            m = re.match(r'^#?(\s*)-\s*"([^"]+)"', line)
            if m:
                name = m.group(2)
                out.append(f'  - "{name}"' if name == engine else f'#  - "{name}"')
                seen = seen or name == engine
                continue
            if line and not line.startswith((" ", "#")):
                if not seen:
                    out.append(f'  - "{engine}"')
                    seen = True
                in_block = False
        out.append(line)
    return "\n".join(out)


def agent_files(root, agent_folder):
    return sorted(p for p in (root / agent_folder).glob("agent_*.json") if p.is_file())


def write_engine(path, new_engine):
    """Replace only the ENGINE object, keeping the rest of the file's text."""
    t = path.read_text(encoding="utf-8")
    m = re.search(r'\n(\s*)"ENGINE": ', t)
    if m:
        indent, vs = m.group(1), m.end()
        old, ve = json.JSONDecoder().raw_decode(t, vs)
        if json.dumps(old, indent=4, ensure_ascii=False).replace("\n", "\n" + indent) == t[vs:ve]:
            path.write_text(t[:vs] + json.dumps(new_engine, indent=4, ensure_ascii=False).replace("\n", "\n" + indent)
                            + t[ve:], encoding="utf-8")
            return "text kept"
    d = json.loads(t)
    d["ENGINE"] = new_engine
    path.write_text(json.dumps(d, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    return "whole file re-written"


# ------------------------------------------------------------ engines ----
def provider_of(func):
    for name, p in PROVIDERS.items():
        if func in p["llm_funcs"] or func in p["img_funcs"]:
            return name
    return "direct"


def switch_type(conf, p, funcs, new_func, gpt_funcs, model_fn):
    """(new conf, default name, created engine or "", note). conf is a named
    ENGINE.<type> dict ({"DEFAULT": ..., "<name>": {...}})."""
    if not isinstance(conf, dict) or "FUNC_NAME" in conf:
        return conf, "", "", "single flat engine, not named — left as is"
    conf = copy.deepcopy(conf)
    named = {k: v for k, v in conf.items() if k != "DEFAULT" and isinstance(v, dict)}
    mine = [k for k, v in named.items() if v.get("FUNC_NAME") in funcs]
    created = ""
    if not mine:
        if not new_func:
            return conf, conf.get("DEFAULT", ""), "", "no engine for this provider — left as is"
        gpts = [k for k, v in named.items() if v.get("FUNC_NAME") in gpt_funcs]
        base = conf.get("DEFAULT") if conf.get("DEFAULT") in gpts else (gpts[0] if gpts else None)
        if not base:
            return conf, conf.get("DEFAULT", ""), "", "no GPT engine to copy — left as is"
        created = f"{base}-{p['suffix']}"
        e = copy.deepcopy(named[base])
        e.update({"NAME": created, "FUNC_NAME": new_func, "MODEL": model_fn(named[base]["MODEL"])})
        conf[created] = e
        named[created] = e
        mine = [created]
    cur = conf.get("DEFAULT", "")
    default = (f"{cur}-{p['suffix']}" if f"{cur}-{p['suffix']}" in mine else cur if cur in mine else mine[0])
    for k, v in named.items():
        v["ACTIVE"] = k in mine
    conf["DEFAULT"] = default
    return conf, default, created, ""


def plan_agents(root, agent_folder, provider):
    p = PROVIDERS[provider]
    plans = []
    for path in agent_files(root, agent_folder):
        d = json.loads(path.read_text(encoding="utf-8"))
        eng = d.get("ENGINE") or {}
        new = copy.deepcopy(eng)
        row = {"file": path.name, "path": path, "notes": [], "created": []}
        if "LLM" in eng:
            new["LLM"], dflt, made, note = switch_type(eng["LLM"], p, p["llm_funcs"], p["llm_new"], GPT_LLM, p["llm_model"])
            row["llm_default"] = dflt
            row["llm_active"] = [k for k, v in new["LLM"].items() if k != "DEFAULT" and isinstance(v, dict) and v.get("ACTIVE", True)]
            if made:
                row["created"].append(f"LLM {made}")
            if note:
                row["notes"].append(f"LLM: {note}")
        if "IMAGEGEN" in eng:
            new["IMAGEGEN"], dflt, made, note = switch_type(eng["IMAGEGEN"], p, p["img_funcs"], p["img_new"], GPT_IMAGE, lambda m: m)
            row["img_default"] = dflt
            if made:
                row["created"].append(f"IMAGEGEN {made}")
            if note:
                row["notes"].append(f"IMAGEGEN: {note}")
        if "TTS" in eng:
            row["notes"].append("TTS: read-aloud has no closed-network engine here — it still calls its provider")
        row["engine"] = new
        row["changed"] = new != eng
        row["data"] = d
        plans.append(row)
    return plans


# ------------------------------------------------------------- report ----
def persona_engine_issues(root, plans):
    """Personas whose own Engine is not one of the switched agent's active engines."""
    issues, err = [], ""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # the app's modules
        cwd = os.getcwd()
        os.chdir(root)
        try:
            import DigiM_AgentPersona as dap
            for row in plans:
                d = row["data"]
                if not (d.get("PERSONA_FILES") or d.get("PERSONA_NOTION_DBS") or d.get("PERSONA_SOURCE")):
                    continue
                active = set(row.get("llm_active") or [])
                for per in dap.load_personas(row["file"]):
                    eng = str(per.get("engine") or "").strip()
                    if eng and eng.upper() != "USER" and eng not in active:
                        issues.append((row["file"], per.get("name") or per.get("persona_id"), eng))
        finally:
            os.chdir(cwd)
    except Exception as e:
        err = str(e)
    return issues, err


def report(root, plans, provider, env, setting_text, masked):
    p = PROVIDERS[provider]

    def show(k):
        v = env.get(k, "")
        if not v:
            return "NOT SET"
        return v if (k in PLAIN_ENV and not masked) else "set"

    L = [f"# Switch to {p['label']}", ""]
    deploy = defaultdict(lambda: {"default": [], "selectable": []})
    for row in plans:
        llm = row["engine"].get("LLM") or {}
        for name in row.get("llm_active") or []:
            model = (llm.get(name) or {}).get("MODEL", "")
            deploy[("LLM", model)]["default" if name == row.get("llm_default") else "selectable"].append(row["file"])
        img = row["engine"].get("IMAGEGEN") or {}
        if row.get("img_default") and provider_of((img.get(row["img_default"]) or {}).get("FUNC_NAME", "")) == provider:
            deploy[("IMAGEGEN", img[row["img_default"]].get("MODEL", ""))]["default"].append(row["file"])
    L.append(f"## Models to deploy ({p['model_word']})")
    for (kind, model), use in sorted(deploy.items()):
        L.append(f"- [{kind}] {model}: default in {len(use['default'])} agent(s)"
                 + (f", selectable in {len(use['selectable'])}" if use["selectable"] else ""))
        for f in use["default"]:
            L.append(f"    - {f}")
        for f in use["selectable"]:
            L.append(f"    - {f} (selectable)")
    L.append(f"- [Web search] {yaml_value(setting_text, p['search_model_key'])} (setting.yaml {p['search_model_key']}, engine {p['web_search']})")
    if provider == "azure":
        L.append(f"- [Embedding] AZURE_OPENAI_EMBED_MODEL = {show('AZURE_OPENAI_EMBED_MODEL')} — deploy the same model the RAG "
                 f"vectors were made with (EMBEDDING_MODEL = {show('EMBEDDING_MODEL')}), or every RAG has to be rebuilt")
        L.append(f"- [Transcription] AZURE_OPENAI_WHISPER_MODEL = {show('AZURE_OPENAI_WHISPER_MODEL')}")
    L.append("")
    L.append("## Not on this provider (still calls outside)")
    gaps = []
    if provider == "aws":
        gaps += ["Embedding (RAG vectors, memory): only OpenAI / Azure are supported — EMBED_PROVIDER left as is",
                 "Transcription: only OpenAI / Azure — TRANSCRIBE_PROVIDER left as is"]
    for row in plans:
        for n in row["notes"]:
            gaps.append(f"{row['file']}: {n}")
    L += [f"- {g}" for g in gaps] or ["- (none)"]
    issues, err = persona_engine_issues(root, plans)
    L.append("")
    L.append("## Persona Engine settings to clear (they would stop the turn with an error)")
    if err:
        L.append(f"- could not read personas: {err}")
    L += [f"- {f} / {name}: Engine = {eng} → set it empty (or USER), or to an active {p['suffix']} engine"
          for f, name, eng in issues] or ["- (none)"]
    L.append("")
    L.append("## system.env")
    for k in p["env_required"]:
        L.append(f"- {k}: {show(k)}")
    for k, v in p["env"].items():
        L.append(f"- {k}: {show(k)} → {v}")
    L.append(f"- TIKTOKEN_DISABLE: {show('TIKTOKEN_DISABLE')} / TIKTOKEN_CACHE_DIR: {show('TIKTOKEN_CACHE_DIR')} "
             "(without internet access, tiktoken cannot download its encodings: set one of them)")
    L.append("")
    L.append("## setting.yaml")
    L.append(f"- WEB_SEARCH_DEFAULT: {yaml_value(setting_text, 'WEB_SEARCH_DEFAULT')} → {p['web_search']} "
             f"(the other engines are commented out of WEB_SEARCH_ENGINES_AVAILABLE)")
    L.append("")
    changed = [r for r in plans if r["changed"]]
    L.append(f"## Agents ({len(changed)} of {len(plans)} change)")
    for r in plans:
        made = f" | new: {', '.join(r['created'])}" if r["created"] else ""
        L.append(f"- {r['file']}: LLM → {r.get('llm_default', '-')}"
                 + (f", IMAGEGEN → {r['img_default']}" if r.get("img_default") else "") + made)
    L.append("")
    L.append("Restart the WebUI / API / scheduler afterwards: system.env and setting.yaml are read at start-up.")
    return "\n".join(L)


# --------------------------------------------------------------- main ----
def main():
    ap = argparse.ArgumentParser(description="Switch DigitalMATSUMOTO to Azure or AWS in one go.")
    ap.add_argument("target", choices=["azure", "aws", "restore", "status"])
    ap.add_argument("snapshot", nargs="?", help="restore: the snapshot folder")
    ap.add_argument("--apply", action="store_true", help="write the changes (without it only the plan is shown)")
    ap.add_argument("--root", default=".", help="app folder (default: current folder)")
    ap.add_argument("--mask", action="store_true", help="show no system.env value at all, only set / not set")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    setting_path, env_path = root / "setting.yaml", root / "system.env"
    setting_text = setting_path.read_text(encoding="utf-8")
    agent_folder = yaml_value(setting_text, "AGENT_FOLDER") or "user/common/agent/"

    if a.target == "status":
        for path in agent_files(root, agent_folder):
            eng = (json.loads(path.read_text(encoding="utf-8")).get("ENGINE") or {})
            llm = eng.get("LLM") or {}
            d = llm.get(llm.get("DEFAULT", "")) if isinstance(llm, dict) and "FUNC_NAME" not in llm else llm
            print(f"{path.name:40} {provider_of((d or {}).get('FUNC_NAME', '')):7} {(d or {}).get('MODEL', '')}")
        env = read_env(env_path)
        print(f"\nEMBED_PROVIDER={env.get('EMBED_PROVIDER') or 'openai'}  TRANSCRIBE_PROVIDER={env.get('TRANSCRIBE_PROVIDER') or 'openai'}"
              f"  WEB_SEARCH_DEFAULT={yaml_value(setting_text, 'WEB_SEARCH_DEFAULT')}")
        return

    if a.target == "restore":
        snap = Path(a.snapshot or "")
        manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
        for rel in manifest["files"]:
            src, dst = snap / "files" / rel, root / rel
            print(f"{'restore' if a.apply else 'would restore'}: {rel}")
            if a.apply:
                shutil.copy2(src, dst)
        if not a.apply:
            print("\n(dry run — add --apply to restore)")
        return

    plans = plan_agents(root, agent_folder, a.target)
    env = read_env(env_path)
    print(report(root, plans, a.target, env, setting_text, a.mask))
    if not a.apply:
        print("\n(dry run — nothing was written. Add --apply to switch.)")
        return

    snap = root / agent_folder / "_backup" / f"cloud_switch_{a.target}_{datetime.now():%Y%m%d_%H%M%S}"
    files = [r["path"].relative_to(root).as_posix() for r in plans if r["changed"]] + ["setting.yaml"]
    if env_path.exists():
        files.append("system.env")
    for rel in files:
        (snap / "files" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, snap / "files" / rel)
    if env_path.exists():
        os.chmod(snap / "files" / "system.env", 0o600)   # it holds API keys
    (snap / "manifest.json").write_text(json.dumps({"target": a.target, "files": files}, indent=4) + "\n", encoding="utf-8")

    for r in plans:
        if r["changed"]:
            write_engine(r["path"], r["engine"])
    for k, v in PROVIDERS[a.target]["env"].items():
        set_env(env_path, k, v)
    setting_path.write_text(switch_web_search(setting_text, PROVIDERS[a.target]["web_search"]), encoding="utf-8")
    (snap / "report.md").write_text(report(root, plan_agents(root, agent_folder, a.target), a.target,
                                           read_env(env_path), setting_path.read_text(encoding="utf-8"), True) + "\n",
                                    encoding="utf-8")
    print(f"\nSwitched to {a.target}. Snapshot (restore with: python3 scripts/switch_cloud.py restore {snap.relative_to(root)} --apply):")
    print(f"  {snap.relative_to(root)}")



if __name__ == "__main__":
    main()
