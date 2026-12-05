# test_last_pointer.py - ADR 0017 on the ADR 0097 folders: immutable vNNN/, LAST in last/ as
# USD layer / copy / .link, .bgeo.sc, project storage settings, locked LAST.

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from flux_naming.naming import get_base_name, parse_filename, strip_version
from features.publisher import last_pointer as lp
from features.publisher.publish_layout import (
    archive_flat_last, find_last_file, highest_flat_version, last_version_label,
    next_publish_version, publish_into_layout,
)
from features.publisher.version_resolver import get_last_file

_BASE = "proj_char_hero_geo_modeling_main"

_USDA = """#usda 1.0
(
    defaultPrim = "hero"
    metersPerUnit = 0.01
    upAxis = "Z"
    startTimeCode = 1001
    endTimeCode = 1100
)

def Xform "hero"
{
}
"""


def _src(dir_: Path, name: str, text: str = "x") -> Path:
    p = dir_ / name
    p.write_text(text)
    return p


def _v(dest: Path, n: int, ext: str) -> Path:
    return dest / f"v{n:03d}" / f"{_BASE}_v{n:03d}{ext}"


def _last(dest: Path, ext: str, suffix: str = "") -> Path:
    return dest / "last" / f"{_BASE}_last{ext}{suffix}"


class Classification(unittest.TestCase):
    def test_default_rules(self):
        self.assertEqual(lp.classify(".usd", 10), lp.MODE_LAYER)
        self.assertEqual(lp.classify(".usdc", 10), lp.MODE_LAYER)
        self.assertEqual(lp.classify(".usdz", 10), lp.MODE_COPY)
        self.assertEqual(lp.classify(".abc", 10), lp.MODE_COPY)
        self.assertEqual(lp.classify(".bgeo.sc", 10), lp.MODE_COPY)
        self.assertEqual(lp.classify(".vdb", 10), lp.MODE_LINK)
        self.assertEqual(lp.classify(".exr", 10, is_sequence=True), lp.MODE_LINK)

    def test_size_rule_wins_over_type_except_usd(self):
        big = 3 * 1024 ** 3
        self.assertEqual(lp.classify(".abc", big), lp.MODE_LINK)
        self.assertEqual(lp.classify(".usd", big), lp.MODE_LAYER)
        settings = {"last_mode": {".abc": "copy"}, "last_link_threshold_gb": 5}
        self.assertEqual(lp.classify(".abc", big, settings=settings), lp.MODE_COPY)

    def test_project_override(self):
        settings = {"last_mode": {".abc": "link", ".fbx": "layer"}, "last_link_threshold_gb": 2}
        self.assertEqual(lp.classify(".abc", 10, settings=settings), lp.MODE_LINK)
        # layer is meaningless outside USD: ignored
        self.assertEqual(lp.classify(".fbx", 10, settings=settings), lp.MODE_COPY)

    def test_storage_settings_from_project_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            (proj / "project.json").write_text(json.dumps({"storage": {
                "last_mode": {"abc": "link", ".obj": "bogus"},
                "last_link_threshold_gb": 0.5,
            }}))
            dest = proj / "assets" / "char" / "hero" / "geo" / "modeling" / "main"
            dest.mkdir(parents=True)
            s = lp.load_storage_settings(dest)
            self.assertEqual(s["last_mode"], {".abc": "link"})
            self.assertEqual(s["last_link_threshold_gb"], 0.5)
            _, ver = publish_into_layout(_src(proj, "a.abc"), dest, _BASE)
            self.assertTrue(_last(dest, ".abc", ".link").is_file())
            self.assertFalse(_last(dest, ".abc").exists())
            self.assertEqual(ver, 1)

    def test_storage_settings_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = lp.load_storage_settings(Path(tmp))
            self.assertEqual(s, {"last_mode": {}, "last_link_threshold_gb": 2.0})


class Names(unittest.TestCase):
    def test_parse_published_name(self):
        self.assertEqual(lp.parse_published_name("a_last.bgeo.sc"), ("a_last", ".bgeo.sc", "data"))
        self.assertEqual(lp.parse_published_name("a_last.abc.flux.json"), ("a_last", ".abc", "meta"))
        self.assertEqual(lp.parse_published_name("a_last.abc.link"), ("a_last", ".abc", "link"))
        self.assertEqual(lp.parse_published_name("a_v002.usd"), ("a_v002", ".usd", "data"))

    def test_bgeo_sc_naming(self):
        self.assertEqual(get_base_name(f"{_BASE}_last.bgeo.sc"), _BASE)
        self.assertEqual(get_base_name(f"{_BASE}_v003.bgeo.sc"), _BASE)
        self.assertEqual(strip_version(f"{_BASE}_v003.bgeo.sc"), f"{_BASE}.bgeo.sc")
        parsed = parse_filename(f"{_BASE}_last.bgeo.sc")
        self.assertEqual((parsed["variant"], parsed["version"], parsed["extension"]),
                         ("main", "last", "bgeo.sc"))


class LayerLast(unittest.TestCase):
    def test_usda_pointer_repeats_root_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            path, ver = publish_into_layout(_src(tmp, "a.usda", _USDA), dest, _BASE, user="adam")
            self.assertEqual((path, ver), (_last(dest, ".usda"), 1))
            text = path.read_text()
            self.assertIn(f"@../v001/{_BASE}_v001.usda@", text)
            self.assertIn('defaultPrim = "hero"', text)
            self.assertIn("metersPerUnit = 0.01", text)
            self.assertIn('upAxis = "Z"', text)
            self.assertIn("startTimeCode = 1001.0", text)
            flux = lp.read_layer_flux(path)
            self.assertEqual(flux["version"], "v001")
            self.assertEqual(flux["target"], f"../v001/{_BASE}_v001.usda")
            self.assertEqual(flux["user"], "adam")
            self.assertEqual(_v(dest, 1, ".usda").read_text(), _USDA)
            self.assertFalse(_last(dest, ".usda", ".flux.json").exists())

            publish_into_layout(_src(tmp, "b.usda", _USDA), dest, _BASE)
            self.assertEqual(last_version_label(dest, _BASE, ".usda"), "v002")
            self.assertEqual(highest_flat_version(dest, _BASE, ".usda"), 2)

    def test_pointer_layer_opens_in_usd(self):
        try:
            from pxr import Sdf, Usd
        except ImportError:
            self.skipTest("pxr not available")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            path, _ = publish_into_layout(_src(tmp, "a.usda", _USDA), dest, _BASE)
            stage = Usd.Stage.Open(str(path))
            self.assertTrue(stage.GetPrimAtPath("/hero").IsValid())
            self.assertEqual(stage.GetDefaultPrim().GetName(), "hero")
            del stage
            # crate pointer for .usdc
            crate_src = tmp / "c.usdc"
            Sdf.Layer.OpenAsAnonymous(str(_src(tmp, "c.usda", _USDA))).Export(str(crate_src))
            cpath, _ = publish_into_layout(crate_src, dest, _BASE)
            self.assertEqual(cpath, _last(dest, ".usdc"))
            self.assertFalse(cpath.read_bytes().startswith(b"#usda"))
            self.assertEqual(lp.read_layer_flux(cpath)["version"], "v001")
            stage = Usd.Stage.Open(str(cpath))
            self.assertTrue(stage.GetPrimAtPath("/hero").IsValid())
            del stage

    def test_one_last_per_usd_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            publish_into_layout(_src(tmp, "a.usda", _USDA), dest, _BASE)
            publish_into_layout(_src(tmp, "b.usda", _USDA), dest, _BASE)
            _, ver = publish_into_layout(_src(tmp, "c.usd", _USDA), dest, _BASE)
            self.assertEqual(ver, 1)
            self.assertEqual(last_version_label(dest, _BASE, ".usda"), "v002")
            self.assertEqual(last_version_label(dest, _BASE, ".usd"), "v001")


class LinkLast(unittest.TestCase):
    def test_heavy_file_gets_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            settings = {"last_mode": {}, "last_link_threshold_gb": 1e-9}
            publish_into_layout(_src(tmp, "a.abc", "small-copy"), dest, _BASE,
                                settings={"last_mode": {}, "last_link_threshold_gb": 2})
            self.assertTrue(_last(dest, ".abc").is_file())
            path, ver = publish_into_layout(_src(tmp, "b.abc", "heavy"), dest, _BASE,
                                            settings=settings)
            self.assertEqual((path, ver), (_v(dest, 2, ".abc"), 2))
            data = json.loads(_last(dest, ".abc", ".link").read_text())
            self.assertEqual(data["target"], f"../v002/{_BASE}_v002.abc")
            self.assertEqual(data["version"], "v002")
            # stale copy + sidecar removed, both versions kept
            self.assertFalse(_last(dest, ".abc").exists())
            self.assertFalse(_last(dest, ".abc", ".flux.json").exists())
            self.assertEqual(_v(dest, 1, ".abc").read_text(), "small-copy")
            # readers follow the link
            self.assertEqual(find_last_file(dest, _BASE, "abc").resolve(),
                             _v(dest, 2, ".abc").resolve())
            self.assertEqual(get_last_file(dest, _BASE).read_text(), "heavy")
            self.assertEqual(next_publish_version(dest, _BASE, ".abc"), 3)


class Concurrency(unittest.TestCase):
    def test_existing_target_bumps_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            _v(dest, 1, ".abc").parent.mkdir(parents=True)
            _v(dest, 1, ".abc").write_text("other publisher")
            path, ver = lp.write_version(_src(tmp, "a.abc", "mine"), dest, _BASE, ".abc", 1)
            self.assertEqual((path, ver), (_v(dest, 2, ".abc"), 2))
            self.assertEqual(_v(dest, 1, ".abc").read_text(), "other publisher")
            self.assertEqual([p for p in dest.rglob("*") if lp.is_temp_name(p.name)], [])

    def test_locked_last_keeps_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            publish_into_layout(_src(tmp, "a.abc", "v1"), dest, _BASE)
            real_replace = os.replace

            def locked(src, dst):
                if Path(dst).name == f"{_BASE}_last.abc":
                    raise PermissionError("locked by a DCC")
                return real_replace(src, dst)

            with mock.patch.object(lp.os, "replace", side_effect=locked), \
                    mock.patch.object(lp, "REPLACE_DELAY_S", 0):
                path, ver = publish_into_layout(_src(tmp, "b.abc", "v2"), dest, _BASE)
            self.assertEqual((path, ver), (_v(dest, 2, ".abc"), 2))
            self.assertEqual(_last(dest, ".abc").read_text(), "v1")
            self.assertEqual(last_version_label(dest, _BASE, ".abc"), "v001")
            self.assertEqual([p for p in dest.rglob("*") if lp.is_temp_name(p.name)], [])

    def test_bgeo_sc_single_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            publish_into_layout(_src(tmp, "a.bgeo.sc", "1"), dest, _BASE)
            path, ver = publish_into_layout(_src(tmp, "b.bgeo.sc", "2"), dest, _BASE)
            self.assertEqual((path.name, ver), (f"{_BASE}_last.bgeo.sc", 2))
            self.assertTrue(_v(dest, 2, ".bgeo.sc").is_file())
            self.assertTrue(_last(dest, ".bgeo.sc", ".flux.json").is_file())
            self.assertEqual(highest_flat_version(dest, _BASE, ".bgeo.sc"), 2)
            self.assertEqual(highest_flat_version(dest, _BASE, ".sc"), 0)


class RopWriterCompat(unittest.TestCase):
    def test_archive_flat_last_on_derived_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            dest = tmp / "main"
            publish_into_layout(_src(tmp, "a.abc", "v1"), dest, _BASE)
            self.assertEqual(archive_flat_last(dest, _BASE, ".abc"), 1)
            # metadata dropped, no duplicate version written
            self.assertFalse(_last(dest, ".abc", ".flux.json").exists())
            self.assertFalse((dest / "v002").exists())
            self.assertIsNone(archive_flat_last(dest, _BASE, ".fbx"))


if __name__ == "__main__":
    unittest.main()
