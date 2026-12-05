# ADR 0097: a shot publish is {project}[_ep{ep}]_sq{seq}_sh{shot}_{step}_{task}_{variant}_{version},
# its step comes from the step_shot tokens and it lands under shots/[{ep}/]{seq}/{shot}/.
# The pre-0097 forms (SEQ010_SHOT020_ANIM, ANIM_SEQ010_SHOT020) are not read any more.

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core import tokens_store as tok
from flux_naming.naming import build_shot_filename, parse_filename
from features.publisher.publish_core import resolve_publish_path
from flux_naming import tokens as naming_tokens


class ShotNaming(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name) / "proj"
        self.project.mkdir()
        tok.save_tokens(self.project, naming_tokens.build_default_tokens())

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_build_and_parse(self) -> None:
        name = build_shot_filename("proj", "010", "0020", "anim", "anim",
                                   version="v003", extension=".abc")
        parsed = parse_filename(name)
        self.assertTrue(parsed["is_shot"])
        self.assertEqual((parsed["seq"], parsed["shot"], parsed["step"]), ("010", "0020", "anim"))
        self.assertEqual(parsed["version"], "v003")

    def test_pre_0097_forms_are_not_read(self) -> None:
        for name in ("SEQ010_SHOT020_ANIM_null_v001.abc", "ANIM_SEQ010_SHOT020_null_v001.abc"):
            self.assertIsNone(resolve_publish_path(self.project, name), name)

    def test_shot_publishes_under_shots(self) -> None:
        self.assertEqual(resolve_publish_path(self.project, "proj_sq010_sh0020_light_light_main_v001.hip"),
                         self.project / "shots" / "010" / "0020" / "light" / "light" / "main")
        self.assertEqual(resolve_publish_path(self.project, "proj_ep001_sq010_sh0020_comp_comp_main_v001.nk"),
                         self.project / "shots" / "001" / "010" / "0020" / "comp" / "comp" / "main")

    def test_unknown_shot_step_is_refused(self) -> None:
        self.assertIsNone(resolve_publish_path(self.project, "proj_sq010_sh0020_rig_rig_main_v001.ma"))

    def test_an_asset_name_is_not_read_as_a_shot(self) -> None:
        parsed = parse_filename("proj_char_utah_geo_geo_main_v001.usd")
        self.assertFalse(parsed["is_shot"])
        self.assertEqual((parsed["type"], parsed["name"], parsed["step"]), ("char", "utah", "geo"))


if __name__ == "__main__":
    unittest.main()
