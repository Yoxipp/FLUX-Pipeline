# features/production/ref_media.py — reference media (/ref) storage for the
# Production Tab's step / task embed zone.
#
# Layout on disk, at the root of a step or task folder (flux_naming.constants.REF_DIR):
#
#   <step_or_task_root>/ref/
#     ├── v001.mp4        ← every deposit, versioned, zero-padded
#     ├── v002.png
#     └── last.png        ← a copy of the most recent deposit (what the UI shows)
#
# Only images and (silent) videos are accepted — no audio files. The UI shows
# last by default; older versions are listed from the folder's modif log
# (retake 10): every deposit appends one entry (vNNN file, author, date, the
# dropped file's name) to ref/modif_logs.json, the same publication log the
# Publisher and the Folder Manager "LOG JSON" panel use.

from __future__ import annotations

import re
import shutil
from pathlib import Path

from core.paths import is_subpath
from core.project_setup import resolve_project_rel
from core.tokens_store import load_tokens
from flux_naming import layout
from flux_naming.constants import LAST_LABEL, REF_DIR
from flux_naming.naming import format_token
from flux_naming.tokens import ep_of_seq, type_of_name
from features.publisher.modif_log import append_log, read_logs

# Extensions the embed zone understands. Kept broad on the video side; the
# renderer plays whatever Chromium can decode (mp4/webm reliably, mov/m4v often).
# What Chromium plays / shows inline. mov and mkv often carry codecs it cannot
# decode (ProRes, DNxHD): the viewer then offers Keyframe Pro instead.
BROWSER_PLAYABLE_EXTS = {".mp4", ".webm", ".ogv", ".ogg", ".m4v",
                         ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".apng", ".avif", ".svg"}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".apng", ".avif", ".svg"}
VIDEO_EXTS = {".mp4", ".webm", ".ogv", ".ogg", ".m4v", ".mov", ".mkv"}
ALLOWED_EXTS = IMAGE_EXTS | VIDEO_EXTS

# Max deposit size (bytes) — playblasts are usually a few MB; guard against a
# stray multi-GB drop wedging the sidecar.
MAX_BYTES = 500 * 1024 * 1024

_VERSION_RE = re.compile(r"^v(\d+)$", re.IGNORECASE)
_SAFE_NAME_RE = re.compile(rf"^(?:v\d+|{LAST_LABEL})\.[A-Za-z0-9]+$")

REF_DIRNAME = REF_DIR


def _norm(rel: str) -> str:
    """Normalise separators, collapse repeats, strip leading/trailing slashes."""
    rel = (rel or "").replace("\\", "/")
    rel = re.sub(r"/+", "/", rel)
    return rel.strip("/")


def resolve_ref_root(
    project_path: Path,
    kind: str,
    type_: str = "",
    name: str = "",
    seq: str = "",
    shot: str = "",
    step: str = "",
    task: str = "",
) -> str:
    """Project-relative root of a step / task, where /ref lives (ADR 0097 layout):
    {entity}/{step}[/{task}], entity = assets/{type}/{name} or shots/[{ep}/]{seq}[/{shot}].
    A sequence-level step (no shot) sits under the sequence folder."""
    project_path = Path(project_path)
    tokens = load_tokens(project_path)
    step, task = format_token(step), format_token(task)
    if kind in ("shot", "seq"):
        sq, sh = format_token(seq), format_token(shot)
        ep = ep_of_seq(tokens, sq)
        root = layout.shot_root(project_path, sq, sh, ep) if sh else layout.seq_root(project_path, sq, ep)
    else:
        nm = format_token(name)
        typ = format_token(type_) or type_of_name(tokens, nm) or ""
        root = layout.asset_root(project_path, typ, nm)
    if step:
        root = root / step
        if task:
            root = root / task
    return layout.rel_posix(project_path, root)


def kind_for_ext(ext: str) -> str:
    e = ext.lower()
    if e in VIDEO_EXTS:
        return "video"
    if e in IMAGE_EXTS:
        return "image"
    return "other"


def _safe_ref_dir(project_path: Path, rel_path: str) -> Path:
    """Resolve <project>/<rel_path>/ref, refusing any escape from the project."""
    rel = (rel_path or "").strip().strip("/").replace("\\", "/")
    # resolve_project_rel: the Production thumbnails ("_production/...") live in _flux_setup/.
    base = resolve_project_rel(project_path, rel) if rel else project_path
    ref_dir = (base / REF_DIRNAME).resolve()
    if not is_subpath(ref_dir, project_path.resolve()) and ref_dir != project_path.resolve():
        raise ValueError("Chemin non autorisé")
    return ref_dir


def _next_version(ref_dir: Path) -> int:
    """Next vNNN number (1-based) given what already exists in the ref dir."""
    if not ref_dir.exists():
        return 1
    highest = 0
    for f in ref_dir.iterdir():
        if not f.is_file():
            continue
        m = _VERSION_RE.match(f.stem)
        if m:
            highest = max(highest, int(m.group(1)))
    return highest + 1


def _drop_last(ref_dir: Path) -> None:
    for old in ref_dir.glob(f"{LAST_LABEL}.*"):
        try:
            old.unlink()
        except OSError:
            pass


def deposit(project_path: Path, rel_path: str, filename: str, data: bytes, user: str = "") -> dict:
    """Store *data* as the next version, refresh last and log it. Returns the last info."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise ValueError(f"Format non supporté : {ext or '(aucune extension)'}")
    if not data:
        raise ValueError("Fichier vide")
    if len(data) > MAX_BYTES:
        raise ValueError("Fichier trop volumineux (max 500 Mo)")

    ref_dir = _safe_ref_dir(project_path, rel_path)
    ref_dir.mkdir(parents=True, exist_ok=True)

    num = _next_version(ref_dir)
    version = f"v{num:03d}"
    (ref_dir / f"{version}{ext}").write_bytes(data)

    # last is a single file — drop any previous last.* (extension may change).
    _drop_last(ref_dir)
    last_name = f"{LAST_LABEL}{ext}"
    (ref_dir / last_name).write_bytes(data)

    # The publication relation the version list reads (never the file names alone).
    append_log(ref_dir, f"{version}{ext}", version, Path(filename).name, user or "unknown")

    return {"ok": True, "version": version, "file": last_name, "ext": ext, "kind": kind_for_ext(ext)}


def versions(project_path: Path, rel_path: str) -> list[dict]:
    """Every deposited version of a /ref zone, newest first.

    Source of truth = the ref folder's modif log (one entry per deposit). Each
    entry says whether its file is still on disk (`available`) and whether the
    renderer can play it (`playable`). Files on disk that predate the log (old
    deposits) are listed too, flagged `logged: False`, so nothing silently
    disappears. `latest` marks the version last is a copy of.
    """
    ref_dir = _safe_ref_dir(project_path, rel_path)
    if not ref_dir.exists():
        return []
    on_disk: dict[str, Path] = {}
    for f in ref_dir.iterdir():
        if f.is_file() and _VERSION_RE.match(f.stem) and f.suffix.lower() in ALLOWED_EXTS:
            on_disk[f.name.lower()] = f

    rows: dict[str, dict] = {}
    for entry in read_logs(ref_dir):
        name = str(entry.get("name") or "")
        m = _VERSION_RE.match(Path(name).stem)
        if not m or name.lower() in rows:
            continue                       # newest entry wins for a reused name
        ext = Path(name).suffix.lower()
        rows[name.lower()] = {
            "version": f"v{int(m.group(1)):03d}", "num": int(m.group(1)), "file": name,
            "ext": ext, "kind": kind_for_ext(ext),
            "user": entry.get("user", ""), "date": entry.get("date", ""), "time": entry.get("time", ""),
            "source_name": entry.get("modification", ""), "logged": True,
            "available": name.lower() in on_disk,
            "playable": ext in BROWSER_PLAYABLE_EXTS,
        }
    for key, f in on_disk.items():
        if key in rows:
            continue
        num = int(_VERSION_RE.match(f.stem).group(1))
        ext = f.suffix.lower()
        rows[key] = {
            "version": f"v{num:03d}", "num": num, "file": f.name, "ext": ext, "kind": kind_for_ext(ext),
            "user": "", "date": "", "time": "", "source_name": "", "logged": False,
            "available": True, "playable": ext in BROWSER_PLAYABLE_EXTS,
        }
    result = sorted(rows.values(), key=lambda r: r["num"], reverse=True)
    newest = next((r for r in result if r["available"]), None)
    for r in result:
        r["latest"] = r is newest
        del r["num"]
    return result


# Published files (ADR 0097): {variant}/last/<base>_last.ext and {variant}/vNNN/<base>_vNNN.ext.
_PUBLISH_LAST_RE = re.compile(rf"^(?P<prefix>.+)_{LAST_LABEL}$")
_PUBLISH_VERSION_RE = re.compile(r"^(?P<prefix>.+)_v(?P<num>\d+)$")
_VERSION_DIR_RE = re.compile(r"^v\d+$")


def _subdirs(folder: Path) -> list[Path]:
    try:
        return sorted(d for d in folder.iterdir() if d.is_dir())
    except OSError:
        return []


def _last_dirs(root: Path) -> list[Path]:
    """The last/ folders below a step or task folder ({task}/{variant}/last or {variant}/last)."""
    out: list[Path] = []
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        for d in _subdirs(folder):
            if d.name == REF_DIRNAME or _VERSION_DIR_RE.match(d.name):
                continue
            if d.name == LAST_LABEL:
                out.append(d)
            elif depth < 2:
                stack.append((d, depth + 1))
    return out


def _latest_publish_media(project_path: Path, root_rel: str) -> dict | None:
    """Newest published image/video (`last/<base>_last.<ext>`) below a step / task folder.

    Returns the shot_previews fields, with `source: "publish"`, `rel_path` = the variant
    folder and every file name relative to it (`last/<f>`, `vNNN/<f>`): what
    /ref/file?scope=publish streams.
    """
    root = _safe_ref_dir(project_path, root_rel).parent
    if not root.is_dir():
        return None
    best: Path | None = None
    best_mtime = -1.0
    for folder in _last_dirs(root):
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for f in entries:
            if not f.is_file() or f.suffix.lower() not in ALLOWED_EXTS or not _PUBLISH_LAST_RE.match(f.stem):
                continue
            mtime = f.stat().st_mtime
            if mtime > best_mtime:
                best, best_mtime = f, mtime
    if best is None:
        return None
    variant = best.parent.parent
    prefix = _PUBLISH_LAST_RE.match(best.stem).group("prefix")
    ext = best.suffix.lower()
    by_num: dict[int, str] = {}
    for vdir in _subdirs(variant):
        if not _VERSION_DIR_RE.match(vdir.name):
            continue
        for f in vdir.iterdir():
            m = _PUBLISH_VERSION_RE.match(f.stem)
            if f.is_file() and m and m.group("prefix") == prefix and f.suffix.lower() == ext:
                by_num.setdefault(int(m.group("num")), f"{vdir.name}/{f.name}")
    top = max(by_num) if by_num else 0
    return {
        "rel_path": variant.resolve().relative_to(project_path.resolve()).as_posix(),
        "file": f"{LAST_LABEL}/{best.name}", "ext": ext, "kind": kind_for_ext(ext),
        "version": f"v{top:03d}" if top else "",
        "version_file": by_num.get(top, ""),
        "version_count": len(by_num),
        "abs_path": str(best),
        "source": "publish",
        "versions": [{"version": f"v{n:03d}", "file": by_num[n]} for n in sorted(by_num, reverse=True)],
    }


def resolve_publish_file(project_path: Path, rel_dir: str, name: str) -> Path:
    """Resolve a published image/video for streaming: *rel_dir* is the variant folder,
    *name* ``last/<base>_last.ext`` or ``vNNN/<base>_vNNN.ext``."""
    folder_name, _, file_name = (name or "").partition("/")
    if not file_name or "/" in file_name or "\\" in name:
        raise ValueError("Nom de fichier invalide")
    stem, ext = Path(file_name).stem, Path(file_name).suffix.lower()
    if folder_name == LAST_LABEL:
        ok = bool(_PUBLISH_LAST_RE.match(stem))
    else:
        m = _PUBLISH_VERSION_RE.match(stem)
        ok = bool(_VERSION_DIR_RE.match(folder_name) and m and f"v{m.group('num')}" == folder_name)
    if ext not in ALLOWED_EXTS or not ok:
        raise ValueError("Nom de fichier invalide")
    root = project_path.resolve()
    folder = (project_path / _norm(rel_dir) / folder_name).resolve()
    if not is_subpath(folder, root):
        raise ValueError("Chemin non autorisé")
    target = (folder / file_name).resolve()
    if target.parent != folder:
        raise ValueError("Chemin non autorisé")
    if not target.is_file():
        raise FileNotFoundError(name)
    return target


def shot_previews(project_path: Path, seq: str, shot: str, steps: list[str]) -> list[dict]:
    """The last media of each step of a shot, in the order of *steps*.

    Used by the Production Timeline (click on a shot) and the auto edit: one
    entry per step that holds an image or a video, with its project-relative
    root (to stream it) and its absolute path (for Keyframe Pro). Per step the
    /ref entry (`source: "ref"`) comes first, then the newest published
    image/video (`source: "publish"`) when both exist; the front picks the
    origin. Each entry lists its `versions` ({version, file}, newest first).
    """
    out: list[dict] = []
    seen: set[str] = set()
    for step in steps:
        step = format_token(step)
        if not step or step in seen:
            continue
        seen.add(step)
        rel = resolve_ref_root(project_path, "shot", seq=seq, shot=shot, step=step)
        try:
            info = latest(project_path, rel)
        except ValueError:
            continue
        if info:
            vers = versions(project_path, rel)
            top = next((v for v in vers if v["latest"]), None)
            out.append({
                "step": step, "rel_path": rel, **info,
                "version": top["version"] if top else "",
                "version_file": top["file"] if top else "",
                "version_count": len(vers),
                "abs_path": str(_safe_ref_dir(project_path, rel) / info["file"]),
                "source": "ref",
                "versions": [{"version": v["version"], "file": v["file"]} for v in vers if v["available"]],
            })
        try:
            published = _latest_publish_media(project_path, rel)
        except (ValueError, OSError):
            published = None
        if published:
            out.append({"step": step, **published})
    return out


def latest(project_path: Path, rel_path: str) -> dict | None:
    """Return the current last file info, or None if the ref dir has none yet."""
    ref_dir = _safe_ref_dir(project_path, rel_path)
    if not ref_dir.exists():
        return None
    for f in sorted(ref_dir.glob(f"{LAST_LABEL}.*")):
        if f.is_file():
            ext = f.suffix.lower()
            return {"file": f.name, "ext": ext, "kind": kind_for_ext(ext)}
    return None


def resolve_file(project_path: Path, rel_path: str, name: str) -> Path:
    """Resolve a specific ref file (last.* or vNNN.*) safely, for streaming/export."""
    if not name or not _SAFE_NAME_RE.match(name):
        raise ValueError("Nom de fichier invalide")
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise ValueError("Format non supporté")
    ref_dir = _safe_ref_dir(project_path, rel_path)
    target = (ref_dir / name).resolve()
    if target.parent != ref_dir:
        raise ValueError("Chemin non autorisé")
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(name)
    return target


def _repoint_last(ref_dir: Path) -> str:
    """Make last a copy of the newest remaining vNNN file, or clear it. Returns the last file name ('' = none)."""
    _drop_last(ref_dir)
    best: tuple[int, Path] | None = None
    for f in ref_dir.iterdir():
        m = _VERSION_RE.match(f.stem)
        if f.is_file() and m and f.suffix.lower() in ALLOWED_EXTS and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), f)
    if best is None:
        return ""
    last = ref_dir / f"{LAST_LABEL}{best[1].suffix.lower()}"
    shutil.copy2(best[1], last)
    return last.name


def delete_version(project_path: Path, rel_path: str, name: str) -> dict:
    """Delete one vNNN file of a /ref zone (never last by name, never outside /ref).

    last is then re-pointed to the newest remaining version, or cleared when none
    is left. The modif log is kept (the row stays listed as unavailable).
    """
    if not _VERSION_RE.match(Path(name or "").stem):
        raise ValueError("Seules les versions vNNN peuvent être supprimées")
    target = resolve_file(project_path, rel_path, name)
    target.unlink()
    last = _repoint_last(target.parent)
    return {"ok": True, "deleted": name, "last": last}


def restore_version(project_path: Path, rel_path: str, name: str, user: str = "") -> dict:
    """Make an older version the last one by depositing a copy of it as the next version."""
    if not _VERSION_RE.match(Path(name or "").stem):
        raise ValueError("Seules les versions vNNN peuvent être restaurées")
    src = resolve_file(project_path, rel_path, name)
    return deposit(project_path, rel_path, src.name, src.read_bytes(), user)


def export_to(project_path: Path, rel_path: str, name: str, dest_path: str) -> Path:
    """Copy a ref file to an arbitrary user-chosen destination (download button)."""
    src = resolve_file(project_path, rel_path, name)
    dest = Path(dest_path)
    if not dest.suffix:
        dest = dest.with_suffix(src.suffix)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest
