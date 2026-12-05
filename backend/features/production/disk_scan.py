# disk_scan.py — surface on-disk assets and shots that were never published (yet).
#
# reconcile() ingests activity events; that's enough for what the artist has
# already published. But an asset or a shot can exist on disk (folders scaffolded
# by the folder manager) with no publish yet — the artist still expects it in the
# Production tab. This module walks the ADR 0097 trees and returns what reconcile()
# then materializes:
#   assets/{type}/{name}/{step}/{task}/...
#   shots/[{ep}/]{seq}/{shot}/{step}/{task}/...
#
# Rules:
#   * A step is included only when its folder has at least one child (folder or
#     file) — the artist's "task apparaît quand le dossier est non vide" rule.
#   * Its tasks are its child directories.
#   * Reserved folders (usd/, work/, last/, and ref/ below a step) are never read
#     as a step or a task (flux_naming.constants).

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.logger import get_logger
from flux_naming.constants import ASSETS_DIR, RESERVED_DIRS, RESERVED_TASK_DIRS, SHOTS_DIR

log = get_logger(__name__)


def scan_project_assets(project_path: Path, tokens: dict) -> list[dict]:
    """Every asset folder under assets/{type}/ for the project's type tokens.

    Returns one dict per asset:
        {"type": "char", "name": "utah",
         "steps": [{"step": "geo", "tasks": ["modeling", "sculpt"]}, …]}
    """
    out: list[dict] = []
    for type_ in tokens.get("type", []):
        type_dir = Path(project_path) / ASSETS_DIR / type_
        asset_dirs = [d for d in _sorted_subdirs(type_dir) if d.name not in RESERVED_DIRS]
        for asset_dir, steps in zip(asset_dirs, _POOL.map(_walk_entity, asset_dirs)):
            out.append({"type": type_, "name": asset_dir.name, "steps": steps})
    return out


def scan_project_shots(project_path: Path, tokens: dict) -> list[dict]:
    """Every sequence and shot folder under shots/[{ep}/].

    A folder directly under shots/ is an episode when it is an ``ep`` token, else a
    sequence. Returns one dict per sequence (shot None, surfaced even without shots)
    and one per shot:
        {"seq": "010", "shot": "0020", "steps": [{"step": "anim", "tasks": ["blocking"]}]}
    """
    episodes = set(tokens.get("ep", []))
    seq_dirs: list[Path] = []
    for top in _sorted_subdirs(Path(project_path) / SHOTS_DIR):
        if top.name in RESERVED_DIRS:
            continue
        if top.name in episodes:
            seq_dirs += [d for d in _sorted_subdirs(top) if d.name.isdigit()]
        elif top.name.isdigit():
            seq_dirs.append(top)

    out: list[dict] = []
    for seq_dir in seq_dirs:
        out.append({"seq": seq_dir.name, "shot": None, "steps": []})
        shot_dirs = [d for d in _sorted_subdirs(seq_dir) if d.name.isdigit()]
        for shot_dir, steps in zip(shot_dirs, _POOL.map(_walk_entity, shot_dirs)):
            out.append({"seq": seq_dir.name, "shot": shot_dir.name, "steps": steps})
    return out


# ── helpers ──────────────────────────────────────────────────────────────────

# Asset / shot folders are listed concurrently: on the share each listing waits a
# network round trip, so a few threads cut the scan time without more requests.
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="flux-disk-scan")


def _walk_entity(entity_dir: Path) -> list[dict]:
    """The non-empty step folders of an asset / shot folder, with their task folders."""
    steps: list[dict] = []
    for step_dir in _sorted_subdirs(entity_dir):
        if step_dir.name in RESERVED_DIRS:
            continue
        has_child, task_dirs = _list_dir(step_dir)
        if not has_child:
            continue
        steps.append({"step": step_dir.name,
                      "tasks": [d.name for d in task_dirs if d.name not in RESERVED_TASK_DIRS]})
    return steps


# os.scandir, not Path.iterdir + is_dir: on Windows the directory listing already
# carries the entry type, so a folder costs one network round trip on the share
# instead of one per child (2026-10-22: scan ~850 ms -> see school_opti_prompt).

def _list_dir(root: Path) -> tuple[bool, list[Path]]:
    """(has any child, sorted child directories) of *root*, in one listing."""
    try:
        with os.scandir(root) as it:
            entries = list(it)
    except OSError:
        return False, []
    dirs = []
    for e in entries:
        try:
            if e.is_dir():
                dirs.append(Path(e.path))
        except OSError:
            continue
    return bool(entries), sorted(dirs, key=lambda p: p.name.lower())


def _sorted_subdirs(root: Path) -> list[Path]:
    return _list_dir(root)[1]
