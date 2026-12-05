# Texture maps exported by Painter / Mari: map tokens and UDIM tiles published as
# ONE version (a vNNN/ folder), not one version per tile. The map is the task slot.

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.tokens_store import save_tokens
from dcc import texture_publish as tp
from flux_naming.tokens import build_default_tokens


class MapNames(unittest.TestCase):
    def test_tokens_and_tiles(self) -> None:
        self.assertEqual(tp.split_map_name("HeroBody_BaseColor.png"), ("basecolor", None))
        self.assertEqual(tp.split_map_name("Utah_Skin_BaseColor_ACES - ACEScg.1001.exr"), ("basecolor", 1001))
        self.assertEqual(tp.split_map_name("Body_Roughness.1002.exr"), ("roughness", 1002))
        self.assertEqual(tp.split_map_name("Ambient Occlusion.1001.exr", whole_name=True), ("ambientocclusion", 1001))
        self.assertEqual(tp.split_map_name("B_COL.1003.exr", whole_name=True), ("bcol", 1003))

    def test_one_canonical_token_per_map(self) -> None:
        # 2026-09-25: COL and BCOL, BASECOLOR and BCOL side by side.
        c = tp.canonical_map_token
        self.assertEqual(c("B_COL.1001.tif", whole_name=True), "bcol")
        self.assertEqual(c("Color.1001.tif", whole_name=True), "bcol")
        self.assertEqual(c("Ambient Occlusion.1001.tif", whole_name=True), "ao")
        self.assertEqual(c("Displacement.1001.exr", whole_name=True), "disp")
        self.assertEqual(c("ZDISP.1001.exr", whole_name=True), "zdisp")
        self.assertEqual(c("Curvature.1001.tif", whole_name=True), "curv")
        self.assertEqual(c("HeroBody_BaseColor.png"), "bcol")
        self.assertEqual(c("Body_Height_ACES - ACEScg.1001.exr"), "disp")
        self.assertEqual(c("Body_Normal_OpenGL.png"), "norm")
        self.assertEqual(c("Metal_Armor_Emissive.png"), "emiss")        # not METAL: the set name
        self.assertIsNone(c("Body_OcclusionRoughnessMetallic.png"))       # packed map: its own name

    def test_two_maps_on_one_token_keep_apart(self) -> None:
        # Mari geo with a DISP and a Displacement channel: disp keeps DISP.
        warnings: list[str] = []
        groups = tp.group_maps([Path("Displacement.1001.exr"), Path("DISP.1001.exr"), Path("ZDISP.1001.exr")],
                               whole_name=True, warnings=warnings)
        self.assertEqual(sorted(groups), ["disp", "displacement", "zdisp"])
        self.assertEqual(groups["disp"][0][1].name, "DISP.1001.exr")
        self.assertEqual(len(warnings), 1)
        self.assertIn("displacement", warnings[0])

    def test_group_maps_sorts_tiles(self) -> None:
        files = [Path("a_BaseColor.1002.exr"), Path("a_BaseColor.1001.exr"), Path("a_Normal.png")]
        groups = tp.group_maps(files)
        self.assertEqual([t for t, _ in groups["bcol"]], [1001, 1002])
        self.assertEqual(groups["norm"][0][0], None)


class UdimPublish(unittest.TestCase):
    def test_tiles_become_one_version(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project = root / "proj"
            project.mkdir()
            save_tokens(project, build_default_tokens())
            src = root / "export"
            src.mkdir()
            files = []
            for tile in (1001, 1002, 1003):
                f = src / f"Body_BaseColor_ACES - ACEScg.{tile}.exr"
                f.write_bytes(b"x" * 8)
                files.append(f)
            plain = src / "Body_Normal.exr"
            plain.write_bytes(b"n")
            files.append(plain)
            asset = {"type": "char", "name": "utah", "step": "shading"}

            published, warnings = tp.publish_maps(files, project, "proj", asset, "main", "test", "adam")
            self.assertEqual(warnings, [])
            self.assertEqual(len(published), 2)
            variant_dir = project / "assets" / "char" / "utah" / "shading" / "bcol" / "main"
            folder = Path(next(p for p in published if Path(p).is_dir()))
            self.assertEqual(folder, variant_dir / "v001")
            self.assertEqual(sorted(f.name for f in folder.iterdir()), [
                "proj_char_utah_shading_bcol_main_v001.1001.exr",
                "proj_char_utah_shading_bcol_main_v001.1002.exr",
                "proj_char_utah_shading_bcol_main_v001.1003.exr",
            ])
            normal = Path(next(p for p in published if not Path(p).is_dir()))
            self.assertEqual(normal.parent.parent.parent.name, "norm")
            # A second publish is v002, never one version per tile.
            tp.publish_maps(files[:3], project, "proj", asset, "main", "", "adam")
            self.assertTrue((variant_dir / "v002").is_dir())
            self.assertFalse((variant_dir / "v003").exists())

    def test_texture_target_puts_the_map_in_the_task_slot(self) -> None:
        asset = {"type": "props", "name": "chair", "step": "shading"}
        self.assertEqual(tp.texture_target("proj", asset, "rough", "dirty"), "proj_props_chair_shading_rough_dirty")
        self.assertEqual(tp.texture_target("proj", asset, "sbsar", ""), "proj_props_chair_shading_sbsar_main")


if __name__ == "__main__":
    unittest.main()
