"""Role master: menu permissions (Allowed), login defaults (Defaults) and the
first agent (Agent) shared by a user group.

The `roles` master is keyed by group name — the same names as a user's
`Group` and an agent's `GROUP`:

    {"Admin":   {"Name": "Administrators"},
     "User":    {"Name": "Users", "Allowed": {"RAG Management": false}},
     "Analyst": {"Name": "Analysts", "Allowed": {"Evaluation": true},
                 "Agent": "agent_10Sample.json"}}

Each item is taken from the first of these that has a value:
  1. the user's own Allowed / Defaults / Agent (an Agent of "" or "DEFAULT"
     counts as no value)
  2. the roles of the user's groups, in Group order — a menu is on when any
     of them sets it true; the Admin group has every menu on except those
     the Admin role sets false; Defaults / Agent come from the earliest group
  3. the role of DEFAULT_GROUP (system.env, default "User"), the base for
     everyone, so a role only lists the menus it adds or removes and a group
     without a role is treated like ordinary users
  4. the menu defaults in DigiM_Auth.ALLOWED_MENUS (applied by
     DigiM_Auth.effective_allowed)
An empty roles master leaves every user as before.
"""
import logging
import os

from dotenv import load_dotenv

import DigiM_Auth as dma_auth
import DigiM_MstStore as dmms

logger = logging.getLogger(__name__)

if os.path.exists("system.env"):
    load_dotenv("system.env")

ROLE_KEYS = ("Name", "Allowed", "Defaults", "Agent")


def default_group():
    return (os.getenv("DEFAULT_GROUP") or "").strip() or "User"


def load():
    try:
        data = dmms.load("roles")
    except Exception as e:
        logger.warning("roles master could not be read (%s); roles are not applied", e)
        return {}
    return data if isinstance(data, dict) else {}


def _role_allowed(role):
    """A role's menu values: booleans only, old key names mapped to the
    current ones, per-user settings (User Memory Layers) left out."""
    raw = role.get("Allowed") if isinstance(role, dict) else None
    if not isinstance(raw, dict):
        return {}
    out = {k: v for k, v in raw.items() if k in dma_auth.ALLOWED_MENUS and isinstance(v, bool)}
    for new, old in dma_auth.ALLOWED_OLD_KEYS.items():
        if new not in out and isinstance(raw.get(old), bool):
            out[new] = raw[old]
    return out


def _has_agent(value):
    return isinstance(value, str) and value not in ("", "DEFAULT")


def apply(user_info, roles=None):
    """The user record with its roles filled in under its own Allowed /
    Defaults / Agent. Does not modify `user_info`."""
    roles = load() if roles is None else roles
    if not isinstance(roles, dict) or not roles:
        return user_info
    user = dict(user_info or {})
    groups = dma_auth.user_groups(user)
    chain = [roles[g] for g in groups if isinstance(roles.get(g), dict)]
    base = roles.get(default_group())
    base = base if isinstance(base, dict) else {}

    # Allowed
    own = user.get("Allowed")
    allowed = dict(own) if isinstance(own, dict) else {}
    for new, old in dma_auth.ALLOWED_OLD_KEYS.items():
        if new not in allowed and old in allowed:
            allowed[new] = allowed[old]
    chain_allowed = [_role_allowed(r) for r in chain]
    base_allowed = _role_allowed(base)
    admin_allowed = _role_allowed(roles.get("Admin")) if "Admin" in groups else None
    for k in dma_auth.ALLOWED_MENUS:
        if k in allowed:
            continue
        vals = [a[k] for a in chain_allowed if k in a]
        if admin_allowed is not None:
            vals.append(admin_allowed.get(k) is not False)
        if vals:
            allowed[k] = any(vals)
        elif k in base_allowed:
            allowed[k] = base_allowed[k]
    user["Allowed"] = allowed

    # Defaults: base first, then the groups from last to first, then the user's own
    defaults = {}
    for r in [base] + chain[::-1]:
        if isinstance(r.get("Defaults"), dict):
            defaults.update(r["Defaults"])
    if isinstance(user.get("Defaults"), dict):
        defaults.update(user["Defaults"])
    if defaults or "Defaults" in user:
        user["Defaults"] = defaults

    # Agent
    if not _has_agent(user.get("Agent")):
        for r in chain + [base]:
            if _has_agent(r.get("Agent")):
                user["Agent"] = r["Agent"]
                break
    return user


def validate(data, agent_exists=None):
    """(errors, warnings) for a roles master. `agent_exists(file)` says
    whether an agent file is there; skipped when not given."""
    errors, warns = [], []
    if not isinstance(data, dict):
        return ["roles must be a JSON object of {group: role}"], []
    known = set(dma_auth.ALLOWED_MENUS) | set(dma_auth.ALLOWED_OLD_KEYS.values())
    for g, role in data.items():
        if not isinstance(role, dict):
            errors.append(f"{g}: must be an object")
            continue
        for k in role:
            if k not in ROLE_KEYS:
                warns.append(f"{g}.{k}: not read (a role has {' / '.join(ROLE_KEYS)})")
        if "Name" in role and not isinstance(role["Name"], str):
            errors.append(f"{g}.Name: must be text")
        allowed = role.get("Allowed", {})
        if not isinstance(allowed, dict):
            errors.append(f"{g}.Allowed: must be an object")
        else:
            for k, v in allowed.items():
                if k in dma_auth.ALLOWED_SETTING_KEYS:
                    warns.append(f"{g}.Allowed.{k}: a per-user setting, not read from a role")
                elif k not in known:
                    warns.append(f"{g}.Allowed.{k}: not a known menu")
                elif not isinstance(v, bool):
                    errors.append(f"{g}.Allowed.{k}: must be true or false")
        if not isinstance(role.get("Defaults", {}), dict):
            errors.append(f"{g}.Defaults: must be an object")
        agent = role.get("Agent")
        if agent is not None:
            if not isinstance(agent, str):
                errors.append(f"{g}.Agent: must be an agent file name")
            elif _has_agent(agent) and agent_exists is not None and not agent_exists(agent):
                warns.append(f"{g}.Agent: {agent!r} does not exist")
    if data and default_group() not in data:
        warns.append(f"no role for DEFAULT_GROUP {default_group()!r}: "
                     "groups without a role get the built-in menu defaults")
    return errors, warns
