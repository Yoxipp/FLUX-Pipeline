# tokens.py — shape of a project's tokens.json document (pure, no I/O, ADR 0097).
#
# tokens.json lists the values a project uses; it holds no paths (the path always comes from
# the layout template, flux_naming.layout). Loading and saving goes through core.tokens_store.
#
#   type:      [char, props, ...]
#   name:      {jerome: char, ...}                 name -> type
#   step:      [geo, rig, ...]                     asset steps
#   step_shot: [layout, anim, ...]                 shot steps
#   task:      {rig: {default: rigging, values: [rigging, ...]}, ...}
#   task_shot: {anim: {default: blocking, values: [...]}, ...}
#   ep:        [010, ...]                          only when the project uses episodes
#   seq:       {010: "010" | null, ...}            seq -> ep (null without episodes)
#   shot:      {"010/0020": {}, ...}               "seq/shot" -> extra data
#   custom:    {}

from __future__ import annotations

from .constants import DEFAULT_ASSET_TASKS, DEFAULT_SHOT_TASKS, DEFAULT_TYPES

TOKEN_SECTIONS = ("type", "name", "step", "step_shot", "task", "task_shot", "ep", "seq", "shot", "custom")
_LIST_SECTIONS = ("type", "step", "step_shot", "ep")
_DICT_SECTIONS = ("name", "task", "task_shot", "seq", "shot", "custom")


def _task_table(defaults: dict[str, str]) -> dict:
    return {step: {"default": task, "values": [task]} for step, task in defaults.items()}


# ── bootstrap ─────────────────────────────────────────────────────────────────

def build_default_tokens() -> dict:
    """A fresh tokens document seeded with the default types, steps and tasks."""
    return {
        "type":      list(DEFAULT_TYPES),
        "name":      {},
        "step":      list(DEFAULT_ASSET_TASKS),
        "step_shot": list(DEFAULT_SHOT_TASKS),
        "task":      _task_table(DEFAULT_ASSET_TASKS),
        "task_shot": _task_table(DEFAULT_SHOT_TASKS),
        "ep":        [],
        "seq":       {},
        "shot":      {},
        "custom":    {},
    }


def normalize_tokens(raw: object) -> dict | None:
    """Complete a stored tokens document with missing sections and built-in entries.

    Returns None when *raw* is not a tokens document of this convention (not a dict or no
    "type" list); the caller then falls back to build_default_tokens(). Mutates and returns *raw*.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("type"), list):
        return None
    defaults = build_default_tokens()
    for section in _LIST_SECTIONS:
        own = raw.get(section) if isinstance(raw.get(section), list) else []
        raw[section] = own + [v for v in defaults[section] if v not in own]
    for section in _DICT_SECTIONS:
        own = raw.get(section) if isinstance(raw.get(section), dict) else {}
        raw[section] = {**defaults[section], **own}
    # Every listed step has a task entry with a default.
    for steps, table, fallback in (("step", "task", DEFAULT_ASSET_TASKS),
                                   ("step_shot", "task_shot", DEFAULT_SHOT_TASKS)):
        for step in raw[steps]:
            entry = raw[table].get(step)
            if not isinstance(entry, dict):
                entry = {}
            default = entry.get("default") or fallback.get(step) or step
            values = [v for v in entry.get("values", []) if isinstance(v, str)]
            if default not in values:
                values.insert(0, default)
            raw[table][step] = {"default": default, "values": values}
    return raw


# ── query ─────────────────────────────────────────────────────────────────────

def default_task(tokens: dict, step: str, is_shot: bool = False) -> str:
    """Default task of *step* (falls back to the built-in table, then to the step itself)."""
    table = tokens.get("task_shot" if is_shot else "task", {})
    entry = table.get(step) if isinstance(table, dict) else None
    if isinstance(entry, dict) and entry.get("default"):
        return entry["default"]
    return (DEFAULT_SHOT_TASKS if is_shot else DEFAULT_ASSET_TASKS).get(step, step)


def tasks_of(tokens: dict, step: str, is_shot: bool = False) -> list[str]:
    entry = tokens.get("task_shot" if is_shot else "task", {}).get(step) or {}
    return list(entry.get("values", [])) or [default_task(tokens, step, is_shot)]


def type_of_name(tokens: dict, name: str) -> str | None:
    """Asset type of *name*, or None if the name is unknown."""
    return tokens.get("name", {}).get(name)


def names_of_type(tokens: dict, type_: str) -> list[str]:
    return sorted(n for n, t in tokens.get("name", {}).items() if t == type_)


def ep_of_seq(tokens: dict, seq: str) -> str | None:
    """Episode of *seq* (None for a project without episodes or an unknown seq)."""
    return tokens.get("seq", {}).get(seq) or None


def shots_of_seq(tokens: dict, seq: str) -> list[str]:
    prefix = f"{seq}/"
    return sorted(k[len(prefix):] for k in tokens.get("shot", {}) if k.startswith(prefix))


def shot_key(seq: str, shot: str) -> str:
    return f"{seq}/{shot}"
