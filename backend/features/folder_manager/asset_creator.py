# asset_creator.py — create asset folders (ADR 0097) and register name tokens.
#
#   assets/{type}/{name}/        asset root
#   assets/{type}/{name}/usd/    the asset's USD (component, ADR 0018)
# {step} / {task} / ... folders come from a declared task or a publish.

from __future__ import annotations

from pathlib import Path

from core.logger import get_logger
from core.paths import ensure_dir
from core.tokens_store import add_token, load_tokens, save_tokens
from flux_naming import layout
from flux_naming.constants import ASSETS_DIR, SHOTS_DIR
from flux_naming.naming import format_token, validate_token
from flux_naming.tokens import names_of_type, shot_key, type_of_name

log = get_logger(__name__)


def create_asset(project_path: Path, type_: str, asset_name: str) -> Path:
    """Create assets/{type}/{name}/ (+ usd/) and register the name token.

    *type_* must be a type token of the project; *asset_name* is formatted (camelCase).
    Returns the asset root. Raises ValueError (bad token, unknown type, name of another
    type) or FileExistsError (asset already there).
    """
    type_ = format_token(type_)
    name = format_token(asset_name)
    for label, value in (("type", type_), ("asset name", name)):
        err = validate_token(value)
        if err:
            raise ValueError(f"Invalid {label} {value!r}: {err}")

    tokens = load_tokens(project_path)
    if type_ not in tokens.get("type", []):
        raise ValueError(f"Type '{type_}' is not a type token of the project")
    known = type_of_name(tokens, name)
    if known is not None and known != type_:
        raise ValueError(f"Asset '{name}' already exists with type '{known}'")
    # Windows disks are case-insensitive: 'oldTree' and 'oldtree' would be one folder.
    clash = next((n for n in tokens.get("name", {}) if n.lower() == name.lower() and n != name), None)
    if clash:
        raise ValueError(f"Asset '{name}' clashes with existing asset '{clash}' (case only)")

    asset_path = layout.asset_root(project_path, type_, name)
    if asset_path.exists():
        raise FileExistsError(f"Asset '{name}' already exists at {asset_path}")
    ensure_dir(layout.asset_usd_dir(project_path, type_, name))
    add_token(project_path, "name", name, type_)
    log.info("Asset created: %s", asset_path)
    return asset_path


def _subdirs(folder: Path) -> list[Path]:
    try:
        return [d for d in folder.iterdir() if d.is_dir() and not d.name.startswith(".")]
    except OSError:
        return []


def heal_tokens_from_disk(project_path: Path) -> int:
    """Register on-disk assets / sequences / shots that have no token yet.

    Scans assets/{type}/{name} and shots/[{ep}/]{seq}/{shot} (the episode level is read when
    the project has ep tokens). Only folders whose names are valid token values are taken.
    Idempotent and non-destructive: existing entries are never overwritten. Returns the
    number of tokens added.
    """
    tokens = load_tokens(project_path)
    names = tokens.setdefault("name", {})
    seqs = tokens.setdefault("seq", {})
    shots = tokens.setdefault("shot", {})
    added = 0

    for type_dir in _subdirs(project_path / ASSETS_DIR):
        if type_dir.name not in tokens.get("type", []):
            continue
        for d in _subdirs(type_dir):
            if d.name not in names and validate_token(d.name) is None:
                names[d.name] = type_dir.name
                added += 1

    shots_root = project_path / SHOTS_DIR
    if tokens.get("ep"):
        seq_dirs = [(ep_dir.name, s) for ep_dir in _subdirs(shots_root) for s in _subdirs(ep_dir)]
    else:
        seq_dirs = [(None, s) for s in _subdirs(shots_root)]
    for ep, sd in seq_dirs:
        if not sd.name.isdigit():
            continue
        if sd.name not in seqs:
            seqs[sd.name] = ep
            added += 1
        for shd in _subdirs(sd):
            key = shot_key(sd.name, shd.name)
            if shd.name.isdigit() and key not in shots:
                shots[key] = {}
                added += 1

    if added:
        save_tokens(project_path, tokens)
        log.info("Token auto-heal: added %d name/seq/shot token(s) for %s", added, project_path)
    return added


def list_assets(project_path: Path, type_: str | None = None) -> list[str]:
    """Sorted asset names, of one type when *type_* is given."""
    tokens = load_tokens(project_path)
    if type_:
        return names_of_type(tokens, format_token(type_))
    return sorted(tokens.get("name", {}))
