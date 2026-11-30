# tokens.py — shape of a project's tokens.json document (pure, no I/O).
#
# tokens.json is the single source of truth for token→path resolution. Loading and
# saving it goes through core.tokens_store (repository); this module only builds,
# normalises and queries the dict.

from __future__ import annotations

from pathlib import Path

from .constants import (
    DEFAULT_CLASS_TOKENS,
    DEFAULT_SHOT_TYPE_TOKENS,
    DEFAULT_TYPE_TOKENS,
    LEGACY_SHOT_ROOT_TOKENS,
)

# All recognised token-type section keys in tokens.json
# TYPE_SHOT: department of a shot publish (ADR 0019). Absent from old projects, which
# fall back to their CLASS tokens for the legacy CLASS_SEQ_SHOT names.
TOKEN_SECTIONS = ("CLASS", "TYPE", "TYPE_SHOT", "NAME", "INSTANCE", "SEQ", "SHOT", "custom")


# ── bootstrap ─────────────────────────────────────────────────────────────────

def build_default_tokens() -> dict:
    """Return a fresh tokens dict seeded with the default CLASS, TYPE and INSTANCE entries."""
    return {
        "CLASS":    dict(DEFAULT_CLASS_TOKENS),
        "TYPE":      dict(DEFAULT_TYPE_TOKENS),
        "TYPE_SHOT": dict(DEFAULT_SHOT_TYPE_TOKENS),
        "NAME":     {},
        "INSTANCE": {"null": ""},
        "SEQ":      {},
        "SHOT":     {},
        "custom":   {},
    }


def normalize_tokens(raw: object) -> dict | None:
    """Complete a stored tokens document with the built-in entries and missing sections.

    Returns None when *raw* is not a tokens document (not a dict or no CLASS section);
    the caller then falls back to build_default_tokens(). Mutates and returns *raw*.
    """
    if not isinstance(raw, dict) or "CLASS" not in raw:
        return None

    defaults = build_default_tokens()
    # An existing project keeps LIGHT / COMP at their old roots (ADR 0055).
    for section in ("CLASS", "TYPE_SHOT"):
        own = raw.get(section) if isinstance(raw.get(section), dict) else {}
        for key, legacy in LEGACY_SHOT_ROOT_TOKENS.items():
            if key not in own:
                defaults[section][key] = legacy
    for section in TOKEN_SECTIONS:
        default_section = defaults.get(section, {})
        if section in ("CLASS", "TYPE", "TYPE_SHOT", "INSTANCE") and default_section:
            # Always ensure built-in tokens exist; custom entries take priority on key collision
            raw[section] = {**default_section, **raw.get(section, {})}
        else:
            raw.setdefault(section, default_section)
    return raw


# ── query ─────────────────────────────────────────────────────────────────────

def get_path_for_token(tokens: dict, token_type: str, token_value: str) -> str | None:
    """Return the relative path string for *token_value* in *token_type*, or None."""
    return tokens.get(token_type, {}).get(token_value)


def resolve_path(project_path: Path, tokens: dict, token_type: str, token_value: str) -> Path | None:
    """Return the absolute path for a token, joining *project_path* + relative path.

    Returns None if the token is not defined.
    """
    rel = get_path_for_token(tokens, token_type, token_value)
    if rel is None:
        return None
    return project_path / rel
