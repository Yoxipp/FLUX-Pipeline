# Native Locations provider: entity ref + traits -> published file, read side only.
#
# Traits: "step" (required, key "step:GEO" or bare "GEO"), "instance" (default "null"),
# "format" (extension without dot, optional: without it the first format found wins,
# like publish_layout.find_last_file). The folder and base name are the ones a publish
# of that entity would use: the FLUX filename is composed with naming_validator and
# resolved by publish_core.resolve_publish_path, which only reads tokens.json.

from __future__ import annotations

import re

from flux_contracts import LAST, EntityRef, Location, Traits, Version, split_key

from core.constants import DEFAULT_INSTANCE, DEFAULT_PADDING
from core.paths import get_project_path
from features.folder_manager import naming_validator as nv
from features.production import production_store
from features.publisher import last_pointer as lp
from features.publisher import publish_layout as pl
from features.publisher.publish_core import resolve_publish_path

from .entities import ASSET, SHOT, _find

_VERSION_SUFFIX = re.compile(r"_[vV](\d+)$")


def _step(traits: Traits) -> str | None:
    raw = traits.get("step")
    if not raw:
        return None
    value = split_key(raw)[1] if ":" in raw else raw
    return value.upper()


class NativeLocations:
    """Locations over tokens + publish_layout + last_pointer."""

    def __init__(self, padding: int = DEFAULT_PADDING) -> None:
        self.padding = padding

    def resolve(self, ref: EntityRef, traits: Traits, version: Version = LAST) -> Location | None:
        target = self._target(ref, traits)
        if target is None:
            return None
        folder, base = target
        fmt = (traits.get("format") or "").lstrip(".").lower() or None
        if version.is_last:
            return self._resolve_last(ref, traits, folder, base, fmt)
        path = self._version_file(folder, base, version, fmt)
        if path is None:
            return None
        return Location(ref, traits, str(path), version)

    def list_versions(self, ref: EntityRef, traits: Traits) -> list[Version]:
        target = self._target(ref, traits)
        if target is None:
            return []
        folder, base = target
        fmt = (traits.get("format") or "").lstrip(".").lower() or None
        numbers = set(_version_folders(folder, base, fmt))
        for path in pl.published_files(folder, base):
            stem, ext, _role = lp.parse_published_name(path.name)
            if fmt and ext.lstrip(".").lower() != fmt:
                continue
            match = _VERSION_SUFFIX.search(stem)
            if match:
                numbers.add(int(match.group(1)))
        return [Version(n) for n in sorted(numbers) if n >= 1]

    # ── internals ─────────────────────────────────────────────────────────────

    def _target(self, ref: EntityRef, traits: Traits):
        """(dest folder, base name) a publish of *ref* + *traits* uses, None if unknown."""
        step = _step(traits)
        if step is None:
            return None
        instance = traits.get("instance") or DEFAULT_INSTANCE
        if ref.kind == ASSET:
            raw = _find(production_store.load_production(ref.project), ref)
            if raw is None or not raw.get("class"):
                return None
            # Instance keeps its case ("null"), like the publisher names it.
            filename = "_".join([nv.format_token(raw["class"]), nv.format_token(step),
                                 nv.format_token(ref.name), instance]) + ".x"
        elif ref.kind == SHOT and ref.parent is not None:
            filename = nv.build_shot_filename(ref.parent.name, ref.name, step, instance,
                                              extension="x")
        else:
            return None
        folder = resolve_publish_path(get_project_path(ref.project), filename)
        if folder is None:
            return None
        return folder, nv.get_base_name(filename)

    @staticmethod
    def _resolve_last(ref, traits, folder, base, fmt) -> Location | None:
        # Flat LAST (pointer layer, .link or copy) first: it records its vNNN.
        exts = [f".{fmt}"] if fmt else pl.last_extensions(folder, base)
        for ext in exts:
            info = lp.read_last(folder, base, ext)
            if info is not None:
                label = info.get("version")
                try:
                    version = Version.parse(label) if label else LAST
                except ValueError:
                    version = LAST
                return Location(ref, traits, str(info["target"]), version)
        # Older layouts: the file is found, its version is not recorded.
        path = pl.find_last_file(folder, base, fmt)
        return Location(ref, traits, str(path), LAST) if path is not None else None

    def _version_file(self, folder, base, version: Version, fmt):
        label = version.label(self.padding)
        path = pl.find_version_file(folder, base, label)
        if path is not None and path.is_file():
            if fmt is None or lp.full_ext(path.name).lstrip(".").lower() == fmt:
                return path
        if fmt is not None:
            # find_version_file returns the first format; look for the asked one explicitly.
            for d in (pl.format_dir(folder, fmt), pl.versions_dir(folder), folder):
                cand = d / f"{base}_{label}.{fmt}"
                if cand.is_file():
                    return cand
        return _in_version_folder(folder, base, version.number, fmt)


def _version_folders(folder, base: str, fmt: str | None) -> dict[int, object]:
    """Version folders <base>_vNNN/ (USD layer publishes, frame sequences) by number.

    With *fmt*, only folders holding a file of that extension count (an empty folder
    counts, like publish_layout.highest_sequence_version).
    """
    found: dict[int, object] = {}
    if not folder.is_dir():
        return found
    rx = re.compile(re.escape(base) + r"_v(\d+)$", re.IGNORECASE)
    for d in folder.iterdir():
        match = rx.match(d.name)
        if not match or not d.is_dir():
            continue
        if fmt is not None:
            names = [p.name.lower() for p in d.iterdir()]
            if names and not any(n.endswith(f".{fmt}") for n in names):
                continue
        number = int(match.group(1))
        if number >= 1:
            found[number] = d
    return found


def _in_version_folder(folder, base: str, number: int, fmt: str | None):
    """File to load in version folder *number*: <base>.<ext> for a layer publish (the
    format asked, else the formats that have a LAST), else the folder itself (frames)."""
    d = _version_folders(folder, base, fmt).get(number)
    if d is None:
        return None
    exts = [f".{fmt}"] if fmt else pl.last_extensions(folder, base)
    for ext in exts:
        cand = d / f"{base}{ext}"
        if cand.is_file():
            return cand
    return d
