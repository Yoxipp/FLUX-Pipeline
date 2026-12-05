# 2026-09-26: one FLUX Anim node applies several characters' animations (shot
# animations and asset clips) with an optional rotation noise.

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pxr import Gf, Sdf, Usd, UsdSkel

from core import tokens_store as tok
from features.importer.anim_apply import anim_file, anim_info, build_anim_layer, list_anims
from features.usd_assembler.component_auto import add_proposed, component_last
from features.usd_export import publish_light_asset
from tests.usd_export.test_shot_anim import _anim, _rig, _skinned_rig
from flux_naming import layout
from flux_naming import tokens as naming_tokens

_SHOT = "proj_sq010_sh0010_anim_dingo_main"
_CLIP = "proj_char_dingo_anim_walk_main"


class AnimApply(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {"FLUX_PROXY_USD": "0"})
        env.start()
        self.addCleanup(env.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name) / "proj"
        self.project.mkdir()
        tokens = naming_tokens.build_default_tokens()
        tokens["name"]["dingo"] = "char"
        tokens["seq"]["010"] = None
        tokens["shot"]["010/0010"] = {}
        tok.save_tokens(self.project, tokens)
        self._publish(_rig(), "proj_char_dingo_geo_modeling_main")
        add_proposed(self.project, "dingo", ["geo", "rig"])
        self._publish(_skinned_rig(), "proj_char_dingo_rig_rigging_main")
        add_proposed(self.project, "dingo")
        self._publish(_rig(_anim()), _SHOT)
        self._publish(_rig(_anim()), _CLIP)

    def _publish(self, asset, base: str) -> None:
        from flux_naming.naming import parse_filename

        publish_light_asset(asset, self.project, fmt="usda", base_name=base,
                            dest_dir=layout.variant_dir(self.project, parse_filename(base)))

    def test_shot_animations_and_asset_clips_are_listed(self) -> None:
        items = {i["key"]: i for i in list_anims(self.project)}
        self.assertEqual((items[_SHOT]["kind"], items[_SHOT]["label"]), ("shot", "PLAN 010/0010  dingo"))
        self.assertEqual((items[_CLIP]["kind"], items[_CLIP]["clip"]), ("clip", "walk"))
        info = anim_info(anim_file(items[_CLIP]))
        self.assertEqual((info["root"], info["joints"], info["start"], info["end"]), ("dingo", 1, 1001.0, 1003.0))
        self.assertEqual(anim_file(items[_CLIP], "v001"), str(next(iter(items[_CLIP]["versions"].values()))))

    def test_a_second_variant_is_its_own_item(self) -> None:
        self._publish(_rig(_anim()), "proj_sq010_sh0010_anim_dingo_polish")
        items = {i["key"]: i for i in list_anims(self.project)}
        self.assertEqual(items["proj_sq010_sh0010_anim_dingo_polish"]["label"], "PLAN 010/0010  dingo  [polish]")
        self.assertIn(_SHOT, items)

    def _stage(self, layer: str) -> Usd.Stage:
        stage = Usd.Stage.CreateInMemory()
        # The scene runs at the animation's fps (FLUX Anim "plage auto" sets it): a 24 fps
        # stage would rescale a 25 fps layer.
        stage.SetTimeCodesPerSecond(25.0)
        stage.SetFramesPerSecond(25.0)
        for prim in ("/assets/dingo", "/assets/dingo_02"):
            stage.DefinePrim(prim).GetReferences().AddReference(str(component_last(self.project, "dingo")))
        stage.GetRootLayer().subLayerPaths.append(layer)
        return stage

    def _hip_rotation(self, stage: Usd.Stage, prim: str, t: float) -> Gf.Quatf:
        anim = UsdSkel.Animation(stage.GetPrimAtPath(prim + "/skel/Anim"))
        return anim.GetRotationsAttr().Get(t)[0]

    def test_two_characters_one_layer_with_noise(self) -> None:
        items = {i["key"]: i for i in list_anims(self.project)}
        out = Path(self._tmp.name) / "hip" / "flux_anim.usda"
        rows = [{"file": anim_file(items[_SHOT]), "target": "/assets/dingo"},
                {"file": anim_file(items[_CLIP]), "target": "/assets/dingo_02"}]
        res = build_anim_layer(out, rows)
        self.assertEqual(res["range"], {"start": 1001.0, "end": 1003.0, "fps": 25.0})
        clean = self._stage(res["layer"])
        q = self._hip_rotation(clean, "/assets/dingo_02", 1002.0)
        self.assertAlmostEqual(q.GetImaginary()[1], 0.3826834, places=5)
        # The skeleton of each character plays its animation.
        for prim in ("/assets/dingo", "/assets/dingo_02"):
            skel = UsdSkel.Skeleton(clean.GetPrimAtPath(prim + "/skel/Skeleton"))
            cache = UsdSkel.Cache()
            cache.Populate(UsdSkel.Root(clean.GetPrimAtPath(prim)), Usd.PrimDefaultPredicate)
            self.assertTrue(cache.GetSkelQuery(skel).GetAnimQuery(), prim)

        noisy = build_anim_layer(out, rows, noise={"amplitude": 10.0, "frequency": 1.0, "seed": 3})
        self.assertTrue(all(r["noise"] for r in noisy["rows"]))
        stage = self._stage(noisy["layer"])
        a = self._hip_rotation(stage, "/assets/dingo", 1002.0)
        b = self._hip_rotation(stage, "/assets/dingo_02", 1002.0)
        self.assertNotEqual(tuple(a.GetImaginary()), tuple(q.GetImaginary()))
        self.assertNotEqual(tuple(a.GetImaginary()), tuple(b.GetImaginary()))   # own noise each

    def test_a_bad_row_is_reported_not_raised(self) -> None:
        res = build_anim_layer(Path(self._tmp.name) / "x.usda",
                               [{"file": "", "target": "/assets/dingo"}, {"file": "a.usd", "target": "oops"}])
        self.assertEqual([bool(r["error"]) for r in res["rows"]], [True, True])
        self.assertIsNone(res["range"])
        self.assertIsNotNone(Sdf.Layer.FindOrOpen(res["layer"]))


if __name__ == "__main__":
    unittest.main()
