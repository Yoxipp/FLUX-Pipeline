"""
FLUX - "Copy Path Relative" of the Folder Manager.

Turns a project path into a Houdini path built on the scene variables set by the
FLUX Work HDA: ``$FLUX/DOSSIER_PROJETS/$PROD/shots/$SEQ/$SHOT/fx/...`` (ADR 0097 layout).

* $PROD  = the project folder.
* $SEQ   = the sequence segment under shots/ (after the optional episode), $SHOT = the
  next one when it is a shot of that sequence.
* $ASSET = the folder of a character (assets/char/<name>), the only kind of asset a
  Work points at.

A whole segment becomes ``$VAR``; the same value inside a later segment (a file name
like ``seq010_sh020_fx_...``) becomes ``${VAR}``, only on ``_ . -`` boundaries.
"""

from __future__ import annotations

import re
from pathlib import Path

from core.tokens_store import load_tokens
from flux_naming.constants import ASSETS_DIR, SHOTS_DIR
from flux_naming.tokens import shot_key

CHAR_TYPE = "char"

ROOT = "$FLUX/DOSSIER_PROJETS"


def _split(path: str) -> list[str]:
    return [p for p in path.replace("\\", "/").split("/") if p]


def _seq_shot(tokens: dict, parts: list[str]) -> tuple[int, int]:
    """Index of the sequence segment and of its shot segment (-1 when absent)."""
    if not parts or parts[0].lower() != SHOTS_DIR:
        return -1, -1
    seqs = {str(k).lower() for k in (tokens.get("seq") or {})}
    shots = {str(k).lower() for k in (tokens.get("shot") or {})}
    for i in (1, 2):                                      # shots/<seq> or shots/<ep>/<seq>
        if i < len(parts) and parts[i].lower() in seqs:
            nxt = parts[i + 1].lower() if i + 1 < len(parts) else ""
            return i, (i + 1 if nxt and shot_key(parts[i].lower(), nxt) in shots else -1)
    return -1, -1


def _asset(parts: list[str]) -> int:
    """Index of the character folder segment (-1 when the path is not under one)."""
    if len(parts) > 2 and parts[0].lower() == ASSETS_DIR and parts[1].lower() == CHAR_TYPE:
        return 2
    return -1


def relative_path(project_path: Path, project: str, rel_path: str) -> str:
    """Houdini path of *rel_path* (relative to the project root) with $PROD/$SEQ/$SHOT/$ASSET."""
    parts = _split(rel_path)
    tokens = load_tokens(project_path) or {}
    seq_i, shot_i = _seq_shot(tokens, parts)
    asset_i = _asset(parts)

    found: list[tuple[str, str]] = [("PROD", project)]       # (variable, value) seen so far
    out: list[str] = []
    for i, part in enumerate(parts):
        var = {seq_i: "SEQ", shot_i: "SHOT", asset_i: "ASSET"}.get(i)
        if var:
            out.append("$" + var)
            found.append((var, part))
            continue
        for name, value in found:
            # Boundaries keep "seq01" from matching inside "seq010".
            part = re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(value),
                          "${%s}" % name, part, flags=re.IGNORECASE)
        out.append(part)
    return "/".join([ROOT, "$PROD", *out])
