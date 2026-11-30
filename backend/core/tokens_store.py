# tokens_store.py — load and save a project's tokens.json through the repository.
#
# The document shape (defaults, normalisation, lookups) lives in the pure lib
# flux_naming.tokens; this module only adds the repository I/O.

from __future__ import annotations

from pathlib import Path

from core.logger import get_logger
from core.repository_factory import get_repository
from flux_naming.tokens import TOKEN_SECTIONS, build_default_tokens, normalize_tokens

log = get_logger(__name__)

# Metadata frontier (V5): tokens.json goes through the repository. The document is
# a dict, addressed by its project folder (the resolver appends the file name).
_COLLECTION = "tokens"


def load_tokens(project_path: Path) -> dict:
    """Load tokens.json for *project_path*.

    Falls back to defaults when the file is absent or malformed.
    Ensures all expected sections exist for forward-compatibility.
    """
    tokens = normalize_tokens(get_repository().get(_COLLECTION, str(project_path)))
    if tokens is None:
        log.warning("tokens.json missing or invalid for %s, using defaults", project_path)
        return build_default_tokens()
    return tokens


def save_tokens(project_path: Path, tokens: dict) -> bool:
    """Write *tokens* to tokens.json atomically. Returns True on success."""
    ok = get_repository().set(_COLLECTION, str(project_path), tokens)
    if not ok:
        log.error("Failed to write tokens.json for %s", project_path)
    return ok


def add_token(
    project_path: Path,
    token_type: str,
    token_value: str,
    rel_path: str,
) -> bool:
    """Add or update a single token entry in tokens.json.

    *token_type* : one of CLASS / TYPE / NAME / INSTANCE / SEQ / SHOT / custom
    *rel_path*   : forward-slash relative path from the project root
    Returns True on success.
    """
    if token_type not in TOKEN_SECTIONS:
        log.warning("Unknown token section %r, falling back to 'custom'", token_type)
        token_type = "custom"

    tokens = load_tokens(project_path)
    tokens.setdefault(token_type, {})[token_value] = rel_path
    log.debug("add_token %s/%s → %r", token_type, token_value, rel_path)
    return save_tokens(project_path, tokens)


def remove_token(project_path: Path, token_type: str, token_value: str) -> bool:
    """Remove a token entry. Returns True if it existed and was removed."""
    tokens = load_tokens(project_path)
    section = tokens.get(token_type, {})
    if token_value not in section:
        return False
    del section[token_value]
    return save_tokens(project_path, tokens)
