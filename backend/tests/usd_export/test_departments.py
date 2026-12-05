# ADR 0019: one department table, shared by the backend and the Publisher; keys are the
# asset step tokens (ADR 0097).

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core import tokens_store as tok
from features.usd_export import departments as dp
from flux_naming import tokens as naming_tokens


class DepartmentTable(unittest.TestCase):
    def test_publisher_table_matches_the_backend_rules(self) -> None:
        table = dp.publisher_table()
        self.assertEqual(sorted(table), sorted(dp.LIGHT_EXPORT_STEPS | dp.LOOK_EXPORT_STEPS))
        for step, info in table.items():
            self.assertEqual(info["department"], dp.ASSET_DEPARTMENTS.get(step, "clip"))
            self.assertEqual(sorted(info["include"]), ["anim", "geo", "skel", "uv", "weights"])
            self.assertTrue(info["what"])
            self.assertIn(info["writer"], ("light", "look"))
        # A clip is not an asset department; every asset department has an order.
        self.assertEqual(table["anim"]["department"], "clip")
        # The Publisher shows the presets model / rig / anim / look (2026-09-26).
        self.assertEqual({s: i["label"] for s, i in table.items()},
                         {"geo": "model", "rig": "rig", "anim": "anim", "shading": "look"})
        # ADR 0034: geo is geometry only, rig carries the skeleton and the weights.
        self.assertFalse(table["geo"]["include"]["skel"] or table["geo"]["include"]["weights"])
        self.assertTrue(table["rig"]["include"]["skel"] and table["rig"]["include"]["weights"])
        for dept in dp.ASSET_DEPARTMENTS.values():
            self.assertIn(dept, dp.DEPARTMENT_ORDER)

    def test_light_export_content_covers_what_it_accepts(self) -> None:
        for step in dp.LIGHT_EXPORT_STEPS | dp.LOOK_EXPORT_STEPS:
            self.assertIn(step, dp.LIGHT_EXPORT_CONTENT)

    def test_look_is_its_own_writer_and_department(self) -> None:
        table = dp.publisher_table()
        self.assertEqual(table["shading"]["writer"], "look")
        self.assertEqual(table["shading"]["department"], "look")
        # The light export still refuses shading: a look is not skinned geometry.
        self.assertNotIn("shading", dp.LIGHT_EXPORT_STEPS)


class Contribution(unittest.TestCase):
    def test_asset_clip_and_shot(self) -> None:
        self.assertEqual(dp.contribution("proj_char_utah_geo_modeling_main"),
                         {"kind": "asset", "department": "model", "name": "utah",
                          "step": "geo", "task": "modeling", "variant": "main"})
        self.assertEqual(dp.contribution("proj_char_utah_anim_animation_walk")["kind"], "clip")
        # Shot anim: the task slot is the character (2026-12-03).
        shot = dp.contribution("proj_sq010_sh0010_anim_dingo2_main")
        self.assertEqual((shot["kind"], shot["name"], shot["step"]), ("shot", "dingo2", "anim"))
        self.assertTrue(dp.is_motion_only(shot))
        cam = dp.contribution("proj_sq010_sh0010_layout_layout_main")
        self.assertEqual((cam["name"], dp.is_motion_only(cam)), (None, False))
        self.assertIsNone(dp.contribution("CHAR_GEO_UTAH_null"))

    def test_character_name_is_a_project_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            project.mkdir()
            tokens = naming_tokens.build_default_tokens()
            tokens["name"]["dingo"] = "char"
            tok.save_tokens(project, tokens)
            for task, expected in (("dingo", "dingo"), ("dingo2", "dingo"), ("blocking", "")):
                contrib = dp.contribution(f"proj_sq010_sh0010_anim_{task}_main")
                self.assertEqual(dp.character_name(contrib, project), expected, task)

    def test_light_export_refuses_other_steps(self) -> None:
        from features.usd_export import LightAsset, SkeletonData

        asset = LightAsset(asset="x", skeleton=SkeletonData([], [], []))
        with self.assertRaisesRegex(ValueError, "step shading non publiable"):
            dp.restrict_light_asset(asset, dp.contribution("proj_char_utah_shading_lookdev_main"))


if __name__ == "__main__":
    unittest.main()
