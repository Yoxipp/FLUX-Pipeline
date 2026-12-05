# destination_preview.py - read-only preview of where a publish will land (ADR 0017).
#
# Answers the publisher "Destination" card: the token-resolved folder, the vNNN the
# next publish will write, and what already sits in that folder. Never writes.

from __future__ import annotations

from pathlib import Path

from core.constants import LAST_LABEL
from flux_naming.naming import format_version
from features.publisher import publish_layout as pl
from features.publisher.publish_core import resolve_publish_path

# Existing entries shown by name; the rest is only counted.
MAX_SHOWN = 4


def _entries(dest: Path) -> list[str]:
    """Entries of a variant folder as 'last/<file>' and 'vNNN/<file>' (or 'vNNN/' when empty)."""
    out: list[str] = []
    ldir = pl.last_dir(dest)
    if ldir.is_dir():
        out += [f"{LAST_LABEL}/{p.name}" for p in ldir.iterdir() if p.is_file() and pl.is_listed(p.name)]
    for _ver, d in pl.version_dirs(dest):
        files = [p.name for p in d.iterdir() if p.is_file() and pl.is_listed(p.name)]
        out += [f"{d.name}/{n}" for n in files] if files else [f"{d.name}/"]
    return sorted(out, key=str.lower)


def destination_preview(project_path: Path, base: str, ext: str, sequence: bool = False) -> dict | None:
    """Return the Destination card data for *base* + *ext*, or None if unresolvable."""
    ext = ext if ext.startswith(".") else f".{ext}"
    dest = resolve_publish_path(project_path, f"{base}_{LAST_LABEL}{ext}")
    if dest is None:
        return None

    if sequence:
        ver = max(pl.highest_flat_version(dest, base, ext),
                  pl.highest_sequence_version(dest, base, ext)) + 1
    else:
        ver = pl.next_publish_version(dest, base, ext)
    label = format_version(ver)
    entries = _entries(dest)

    # Most telling first: previous version of this format, then other formats' LAST.
    if sequence:
        top = pl.highest_sequence_version(dest, base, ext)
        prev = f"{format_version(top)}/" if top else None
    else:
        top = pl.highest_flat_version(dest, base, ext)
        prev = f"{format_version(top)}/{base}_{format_version(top)}{ext}" if top else None
    picked: list[str] = []
    if prev and prev in entries:
        picked.append(prev)
    for other in pl.last_extensions(dest, base):
        if other.lower() == ext.lower():
            continue
        name = f"{LAST_LABEL}/{base}_{LAST_LABEL}{other}"
        if name in entries and len(picked) < MAX_SHOWN:
            picked.append(name)

    last_name = f"{LAST_LABEL}/{base}_{LAST_LABEL}{ext}"
    written = {f"{label}/{base}_{label}{ext}", f"{label}/", last_name}
    rest = [n for n in entries if n not in picked and n not in written]
    # Fill the preview with the rest, newest versions first (names sort by vNNN).
    rest.sort(key=str.lower, reverse=True)
    while rest and len(picked) < MAX_SHOWN:
        picked.append(rest.pop(0))

    try:
        rel = dest.relative_to(project_path).as_posix()
    except ValueError:
        rel = dest.as_posix()
    last_prefix = f"{LAST_LABEL}/{base}_{LAST_LABEL}"
    return {
        "abs_path": str(dest),
        "rel_path": rel,
        "version": label,
        "sequence": sequence,
        "first": not entries,
        "last_exists": last_name in entries,
        "existing": picked,
        # vNNN each shown LAST points to: makes the per-format lineage readable.
        "existing_versions": {n: pl.last_version_label(dest, base, n[len(last_prefix):])
                              for n in picked if n.startswith(last_prefix + ".")},
        "more": len(rest),
        "others": rest,                      # unfolded by the "+ N" button
    }
