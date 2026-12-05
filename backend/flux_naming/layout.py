# layout.py — project folder template (ADR 0097), pure path building, no I/O.
#
#   asset: {root}/assets/{type}/{name}/{step}/{task}/{variant}/{version}/<filename>
#          {root}/assets/{type}/{name}/usd/
#   shot:  {root}/shots/[{ep}/]{seq}/{shot}/{step}/{task}/{variant}/{version}/<filename>
# {version} is vNNN or "last"; {root} is the project folder, whose name is the project token.

from __future__ import annotations

from pathlib import Path

from .constants import ASSETS_DIR, DEFAULT_VARIANT, LAST_LABEL, SHOTS_DIR, USD_DIR
from .naming import build_filename, build_product_filename, parse_filename


def asset_root(root: Path, type_: str, name: str) -> Path:
    return Path(root) / ASSETS_DIR / type_ / name


def asset_usd_dir(root: Path, type_: str, name: str) -> Path:
    return asset_root(root, type_, name) / USD_DIR


def shot_root(root: Path, seq: str, shot: str, ep: str | None = None) -> Path:
    base = Path(root) / SHOTS_DIR
    if ep:
        base = base / ep
    return base / seq / shot


def seq_root(root: Path, seq: str, ep: str | None = None) -> Path:
    base = Path(root) / SHOTS_DIR
    return (base / ep / seq) if ep else (base / seq)


def entity_root(root: Path, tokens: dict) -> Path:
    """Asset or shot root for a parse_filename()-shaped dict."""
    if tokens.get("is_shot") or tokens.get("seq"):
        return shot_root(root, tokens["seq"], tokens["shot"], tokens.get("ep") or None)
    return asset_root(root, tokens["type"], tokens["name"])


def variant_dir(root: Path, tokens: dict) -> Path:
    """.../{step}/{task}/{variant}: the folder that holds the vNNN/ and last/ folders."""
    return (entity_root(root, tokens) / tokens["step"] / tokens["task"]
            / (tokens.get("variant") or DEFAULT_VARIANT))


def version_dir(root: Path, tokens: dict, version: str | None = None) -> Path:
    """.../{variant}/{version}; *version* overrides tokens['version'] (default 'last')."""
    return variant_dir(root, tokens) / (version or tokens.get("version") or LAST_LABEL)


def last_dir(root: Path, tokens: dict) -> Path:
    return variant_dir(root, tokens) / LAST_LABEL


def file_path(root: Path, tokens: dict, extension: str = "", version: str | None = None) -> Path:
    """Full path of a published file: version folder + filename with the same version."""
    toks = dict(tokens)
    if version:
        toks["version"] = version
    toks.setdefault("version", LAST_LABEL)
    toks["version"] = toks["version"] or LAST_LABEL
    return version_dir(root, toks) / build_filename(toks, extension or toks.get("extension", ""))


# ── generated USD products (ADR 0097 point 3) ─────────────────────────────────
#   {entity}/usd/{product}/{vNNN|last}/{project}_{entity}_{product}_{version}.usda
# entity = asset root, shot root, or sequence root (tokens without "shot").

def entity_usd_dir(root: Path, tokens: dict) -> Path:
    """{entity}/usd for an asset ({type, name}), a shot ({seq, shot[, ep]}) or a sequence ({seq[, ep]})."""
    if tokens.get("seq"):
        ep = tokens.get("ep") or None
        base = shot_root(root, tokens["seq"], tokens["shot"], ep) if tokens.get("shot") \
            else seq_root(root, tokens["seq"], ep)
        return base / USD_DIR
    return asset_usd_dir(root, tokens["type"], tokens["name"])


def product_dir(root: Path, tokens: dict, product: str) -> Path:
    """{entity}/usd/{product}: the folder that holds the product's vNNN/ and last/ folders."""
    return entity_usd_dir(root, tokens) / product


def product_version_dir(root: Path, tokens: dict, product: str, version: str | None = None) -> Path:
    return product_dir(root, tokens, product) / (version or LAST_LABEL)


def product_file(root: Path, tokens: dict, product: str, version: str | None = None,
                 extension: str = "usda") -> Path:
    """Full path of a product layer; the last/ file is the ADR 0017 pointer layer."""
    ver = version or LAST_LABEL
    return product_version_dir(root, tokens, product, ver) / build_product_filename(
        tokens, product, ver, extension)


def rel_posix(root: Path, path: Path) -> str:
    """Forward-slash path of *path* relative to *root*."""
    return Path(path).relative_to(Path(root)).as_posix()


def parse_path(path: Path | str) -> dict | None:
    """Tokens of a published file from its filename (the folders repeat the same values)."""
    return parse_filename(Path(path).name)
