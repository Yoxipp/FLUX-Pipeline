"""Naming and token constants of the FLUX file convention (pure, stdlib only)."""

from __future__ import annotations

TOKEN_TYPES: tuple[str, ...] = ("CLASS", "TYPE", "NAME", "INSTANCE", "VARIANTE", "ITER")
TOKEN_TYPES_SHOT: tuple[str, ...] = ("CLASS", "SEQ", "SHOT", "VARIANTE", "ITER")

ACTIVE_VERSION_LABEL: str = "LAST"   # e.g. CHAR_RIG_JEROME_null_LAST.mb

# Default padding for version numbers (e.g. 3 → v001)
DEFAULT_PADDING: int = 3

# Padding of NEW sequence and shot names (2026-10-01): SEQ0010, SHOT0010, numbered by
# steps of 10 so 0011 or 0015 can be slotted in between. Existing SEQ001 / SHOT010 keep theirs.
SEQ_SHOT_PADDING: int = 4

# Default instance token when user provides none
DEFAULT_INSTANCE: str = "null"

# ── Default project token map (Class → relative folder path) ─────────────────
DEFAULT_CLASS_TOKENS: dict[str, str] = {
    "CHAR":   "assets/chara",
    "PROPS":  "assets/props",
    "ENV":    "assets/enviros",
    # A set (assembly of components) is an asset like any other (ADR 0019): it has a
    # NAME token, a folder, and its USD lives in <NAME>/usd like a component's.
    "SET":    "assets/sets",
    "FXRIG":  "assets/fx_rig",
    # CFX_Rig is no longer a flat CLASS — it lives per-character under
    # assets/chara/<CHARACTER_NAME>/CFX_Rig (scaffolded by asset_creator).
    "LAYOUT": "shot/{seq}/{shot}/layout",
    "ANIM":   "shot/{seq}/{shot}/anim",
    "FX":     "shot/{seq}/{shot}/fx",
    "CFX":    "shot/{seq}/{shot}/cfx",
    "CROWD":  "shot/{seq}/{shot}/crowd",
    # LIGHT, COMP and RENDER live in the shot like the other departments (ADR 0055).
    "LIGHT":  "shot/{seq}/{shot}/lighting",
    "COMP":   "shot/{seq}/{shot}/comp",
    "RENDER": "shot/{seq}/{shot}/render",
}

# Default TYPE token map for a SHOT (ADR 0019: the department of a shot is its TYPE,
# exactly like an asset's). Same folders as the legacy shot CLASS tokens above, which
# stay for the old CLASS_SEQ_SHOT names.
DEFAULT_SHOT_TYPE_TOKENS: dict[str, str] = {
    "LAYOUT": "shot/{seq}/{shot}/layout",
    "ANIM":   "shot/{seq}/{shot}/anim",
    "FX":     "shot/{seq}/{shot}/fx",
    "CFX":    "shot/{seq}/{shot}/cfx",
    "CROWD":  "shot/{seq}/{shot}/crowd",
    "LIGHT":  "shot/{seq}/{shot}/lighting",
    "COMP":   "shot/{seq}/{shot}/comp",
    # Rendered frames of a shot (2026-10-09), inside the shot since ADR 0055.
    "RENDER": "shot/{seq}/{shot}/render",
}

# Where LIGHT, COMP and RENDER lived before ADR 0055. An existing tokens.json missing these keys
# gets these, not the new defaults, so its publishes are not split across two folders.
LEGACY_SHOT_ROOT_TOKENS: dict[str, str] = {
    "LIGHT":  "lighting/{seq}",
    "COMP":   "comp/{seq}/{shot}",
    "RENDER": "render/{seq}/{shot}",
}

# Default TYPE token map (Task → asset-relative top-level sub-folder).
# The Publisher exposes exactly these coarse tasks (fixed order), matching the
# CHAR asset scaffold (model / shading / groom / rig / CFX_Rig). "mult" is a
# catch-all created on demand; "reference" holds reference files (photos, docs…).
DEFAULT_TYPE_TOKENS: dict[str, str] = {
    "GEO":     "model",
    "ANIM":    "anim",
    "SHADING": "shading",
    "GROOM":   "groom",
    "RIG":     "rig",
    "CFX":     "CFX_Rig",
    # Kept so old "mult" publishes still resolve; the Publisher no longer offers it
    # (ADR 0019: one publish = one department).
    "MULT":    "mult",
    "REF":     "reference",
}
