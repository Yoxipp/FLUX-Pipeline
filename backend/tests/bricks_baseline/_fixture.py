# Bricks milestone 1, step 1 (ADR 0096): a temp FLUX root with one project, shared by the
# golden route tests. The asset browser read path must answer the same JSON before and
# after the contracts refactor, so the fixture only uses public writers (tokens, USD
# light publish, component, production store), never hand-written internal files.

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from flux_naming import tokens as naming_tokens

PROJECT = "BRICKS"
NAME_REL = "assets/chara/UTAH"
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
# Set to 1 to rewrite the golden files (only when a response change is intended).
REGEN_ENV = "FLUX_REGEN_GOLDEN"

_ID = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)


def _light_asset():
    from features.usd_export import LightAsset, MeshData, SkeletonData

    return LightAsset(
        asset="tmp",
        skeleton=SkeletonData(joints=["Root"], bind_transforms=[_ID], rest_transforms=[_ID]),
        meshes=[MeshData(name="body", points=[(0, 0, 0), (1, 0, 0), (1, 1, 0)],
                         face_vertex_counts=[3], face_vertex_indices=[0, 1, 2])],
    )


def _production() -> dict:
    return {
        "version": 1,
        "sequences": [{"id": "q_1", "name": "SQ010"}],
        "shots": [{"id": "s_1", "seq_id": "q_1", "name": "SH010",
                   "task_details": {"ANIM": {"assignee": "ALICE", "status": "WIP"}}}],
        "assets": [{"id": "a_1", "class": "CHAR", "name": "UTAH", "tasks": [
            {"id": "t_1", "name": "MODEL", "order": 0, "type_tokens": ["GEO"], "known_subtasks": [],
             "origin": "user"},
            {"id": "t_2", "name": "RIG", "order": 1, "type_tokens": ["RIG"], "known_subtasks": [],
             "origin": "user"},
        ]}],
        "asset_groups": [],
    }


class BaselineProject:
    """Temp FLUX root + project; start() patches the root and the metadata backend."""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="flux_bricks_", ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name).resolve()
        self.project = self.root / "DOSSIER_PROJETS" / PROJECT
        self._patches: list = []

    def start(self) -> None:
        from core import repository_factory as rf
        from features.production import scan_cache

        (self.root / "CONFIG").mkdir(parents=True)
        self.project.mkdir(parents=True)
        self._patches = [
            mock.patch("core.paths.get_flux_root", return_value=self.root),
            # Always the JSON backend, whatever this machine's config.json says.
            mock.patch.object(rf, "_repository", rf.JsonFileRepository(rf._locate)),
            mock.patch("core.config.get_last_project", return_value=PROJECT),
        ]
        # One feed per fixture: run_tests.py shares a single feed for the whole run, so
        # the publish events of earlier setUps would leak into the production golden.
        feed = self.root / "CONFIG" / "activite.json"
        for target in ("core.paths", "features.activity.activity_writer",
                       "features.activity.activity_reader"):
            self._patches.append(mock.patch(f"{target}.get_activity_path", return_value=feed))
        for p in self._patches:
            p.start()
        scan_cache.invalidate_all()
        self._populate()

    def stop(self) -> None:
        from features.production import scan_cache

        scan_cache.invalidate_all()
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _populate(self) -> None:
        from core import tokens_store as tok
        from features.production import production_store as store
        from features.usd_assembler import component_auto as ca
        from features.usd_export import publish_light_asset

        tokens = naming_tokens.build_default_tokens()
        tokens["NAME"]["UTAH"] = NAME_REL
        tokens["NAME"]["EMPTY"] = "assets/chara/EMPTY"
        tok.save_tokens(self.project, tokens)
        publish_light_asset(_light_asset(), self.project, fmt="usd",
                            dest_dir=self.project / NAME_REL / "model" / "null",
                            base_name="CHAR_GEO_UTAH_null")
        ca.add_proposed(self.project, "UTAH", ["GEO", "RIG"])
        assert store.save_production(PROJECT, _production())

    def client(self) -> TestClient:
        from routers import files, production, usd_assembler

        app = FastAPI()
        # Same prefixes as main.py.
        app.include_router(files.router, prefix="/files")
        app.include_router(usd_assembler.router, prefix="/usd")
        app.include_router(production.router, prefix="/production")
        return TestClient(app)


# Values that change on every run: they are replaced by placeholders, the keys stay.
_VOLATILE_KEYS = {"mtime", "modified", "date", "time", "timestamp", "created", "updated",
                  "production_version", "size"}
# Activity event ids: <yyyymmdd>T<hhmmss>_<user>_<random>.
_EVENT_ID = re.compile(r"^\d{8}T\d{6}_.+_[0-9a-f]+$")


def normalize(data, root: Path):
    """Replace the temp root by <ROOT> (both slash styles) and blank volatile values."""
    roots = {str(root), root.as_posix(), str(root).replace("\\", "\\\\")}

    def walk(v, key=None):
        if isinstance(v, dict):
            return {k: walk(x, k) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if key in _VOLATILE_KEYS and v not in (None, "", 0):
            return "<VOLATILE>"
        if isinstance(v, str):
            if key == "id" and _EVENT_ID.match(v):
                return "<EVENT_ID>"
            for r in sorted(roots, key=len, reverse=True):
                v = v.replace(r, "<ROOT>")
            return v.replace("\\", "/")
        return v

    return walk(data)


def check_golden(test, name: str, data) -> None:
    path = GOLDEN_DIR / f"{name}.json"
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if os.environ.get(REGEN_ENV) == "1" or not path.exists():
        GOLDEN_DIR.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        if os.environ.get(REGEN_ENV) != "1":
            test.fail(f"golden file created, review and rerun: {path.name}")
        return
    test.assertEqual(json.loads(path.read_text(encoding="utf-8")), json.loads(text),
                     f"{name}: response changed (golden {path.name})")
