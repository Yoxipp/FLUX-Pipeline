# version_resolver.py — LAST file and next version number of a publish folder (ADR 0097 layout).

from __future__ import annotations

from pathlib import Path

from core.constants import DEFAULT_PADDING
from core.logger import get_logger

log = get_logger(__name__)


def get_last_file(folder_path: Path, base_name: str) -> Path | None:
    """The file to load for the LAST of *base_name* in *folder_path* (the {variant} folder)."""
    if not folder_path.exists():
        return None
    from features.publisher.publish_layout import find_last_file
    return find_last_file(folder_path, base_name)


def get_next_version(folder_path: Path, base_name: str, padding: int = DEFAULT_PADDING) -> int:
    """Next version number of *base_name* (all formats), 1 when nothing is published."""
    from features.publisher.publish_layout import highest_version_any
    return highest_version_any(folder_path, base_name) + 1
