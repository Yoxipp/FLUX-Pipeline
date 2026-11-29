# Native Profile provider: display data of the FLUX keys (entity kinds, asset classes,
# steps, statuses).
#
# Keys come from core/constants.py (default CLASS / TYPE / TYPE_SHOT tokens) and, for a
# project, from its tokens.json (custom classes and steps). Labels, colors and order are
# the ones the front hardcodes today (Production/util.ts, tracking.ts, i18n.tsx), moved
# here so step 5 can drop the TS copies. A key with no display data shows its own value.
# CLASS tokens whose folder is a shot template ({seq}/{shot}) are legacy shot departments
# (ADR 0019): they are steps, not asset classes.

from __future__ import annotations

from flux_contracts import Profile, ProfileEntry, make_key

from core.constants import DEFAULT_CLASS_TOKENS, DEFAULT_SHOT_TYPE_TOKENS, DEFAULT_TYPE_TOKENS
from core.paths import get_project_path
from features.folder_manager.tokens import load_tokens

# Unknown keys sort after the known ones, by key.
_UNKNOWN_ORDER = 1000

_ENTITY = (
    ("asset", "Asset", "Assets"),
    ("sequence", "Sequence", "Sequences"),
    ("shot", "Shot", "Shots"),
)

# (value, label, plural, color, order). Order = Production CATEGORY_ORDER, then the rest.
_CLASS = (
    ("CHAR", "Chara", "Chara", "var(--prod-chara)", 0),
    ("ENV", "Enviro", "Enviro", "var(--prod-env)", 1),
    ("PROPS", "Props", "Props", "var(--prod-props)", 2),
    ("FXRIG", "FX Rig", "FX Rigs", "var(--prod-fx)", 3),
    ("SET", "Set", "Sets", "", 4),
)

# (value, label, order): department names of tracking.ts DEFAULT_DEPARTMENTS.
_STEP = (
    ("GEO", "Modeling", 0),
    ("RIG", "Rigging", 1),
    ("SHADING", "Look", 2),
    ("GROOM", "Groom", 3),
    ("CFX", "CFX", 4),
    ("ANIM", "Animation", 10),
    ("LAYOUT", "Layout", 11),
    ("FX", "FX", 12),
    ("CROWD", "Crowd", 13),
    ("LIGHT", "Lighting", 14),
    ("RENDER", "Rendering", 15),
    ("COMP", "Compositing", 16),
    ("MULT", "Mult", 90),
    ("REF", "Reference", 91),
)

# tracking.ts STATUS_TOKENS / STATUS_LABELS (UI language is French).
_STATUS = (
    ("TODO", "À faire"),
    ("WIP", "En cours"),
    ("WFA", "En attente de validation"),
    ("RTK", "Retake demandé"),
    ("APPROVED", "Validé"),
)


def _is_shot_template(rel: object) -> bool:
    return isinstance(rel, str) and "{seq}" in rel


def _base_entries() -> dict[str, ProfileEntry]:
    entries: dict[str, ProfileEntry] = {}

    def put(entry: ProfileEntry) -> None:
        entries[entry.key] = entry

    for order, (value, label, plural) in enumerate(_ENTITY):
        put(ProfileEntry(make_key("entity", value), label, plural, order=order))
    for value, label, plural, color, order in _CLASS:
        put(ProfileEntry(make_key("class", value), label, plural, color=color, order=order))
    for value, label, order in _STEP:
        put(ProfileEntry(make_key("step", value), label, order=order))
    for order, (value, label) in enumerate(_STATUS):
        put(ProfileEntry(make_key("status", value), label, order=order))
    _add_tokens(entries, DEFAULT_CLASS_TOKENS, DEFAULT_TYPE_TOKENS, DEFAULT_SHOT_TYPE_TOKENS)
    return entries


def _add_tokens(entries: dict[str, ProfileEntry], classes: dict, types: dict,
                shot_types: dict) -> None:
    """Add a bare entry for every token key that has no display data yet."""
    def bare(domain: str, value: str) -> None:
        value = str(value).strip().upper()
        if not value:
            return
        key = make_key(domain, value)
        if key not in entries:
            entries[key] = ProfileEntry(key, value, order=_UNKNOWN_ORDER)

    for value, rel in classes.items():
        bare("step" if _is_shot_template(rel) else "class", value)
    for value in (*types, *shot_types):
        bare("step", value)


class NativeProfile:
    """ProfileProvider over core/constants.py + the project's tokens.json."""

    def get_profile(self, project: str | None = None) -> Profile:
        entries = _base_entries()
        if project:
            tokens = load_tokens(get_project_path(project))
            _add_tokens(entries, tokens.get("CLASS") or {}, tokens.get("TYPE") or {},
                        tokens.get("TYPE_SHOT") or {})
        return Profile(entries)
