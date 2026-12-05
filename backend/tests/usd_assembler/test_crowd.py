# A6 / A7 (ADR 0022): shared skeletons, animation clips and the shot crowd layer.

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pxr import Gf, Sdf, Usd, UsdGeom, UsdSkel, Vt

from core import tokens_store as tok
from features.usd_assembler import crowd
from features.usd_assembler.component_auto import add_proposed
from features.usd_export import AnimData, LightAsset, MeshData, SkeletonData, publish_light_asset
from flux_naming import layout
from flux_naming import tokens as naming_tokens

_ID = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
_BIPED = ["Root", "Root/Hip", "Root/Hip/Knee"]


def _asset(joints=_BIPED, anim: AnimData | None = None, points=((0, 0, 0), (1, 0, 0), (1, 1, 0))) -> LightAsset:
    return LightAsset(
        asset="tmp",
        skeleton=SkeletonData(joints=list(joints), bind_transforms=[_ID] * len(joints),
                              rest_transforms=[_ID] * len(joints)),
        meshes=[MeshData(name="body", points=list(points), face_vertex_counts=[3],
                         face_vertex_indices=[0, 1, 2])],
        anim=anim,
    )


def _anim(joint="Root/Hip") -> AnimData:
    rots = [[(0, 0, 0, 1)], [(0, 0.3826834, 0, 0.9238795)], [(0, 0.7071068, 0, 0.7071068)]]
    return AnimData(joints=[joint], times=[1.0, 2.0, 3.0], translations=[[(0, 0, 0)]] * 3,
                    rotations=rots, scales=[[(1, 1, 1)]] * 3, fps=24.0)


class Crowd(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {"FLUX_PROXY_USD": "0"})
        env.start()
        self.addCleanup(env.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name) / "proj"
        self.project.mkdir()
        tokens = naming_tokens.build_default_tokens()
        for name in ("bob", "tim", "dog"):
            tokens["name"][name] = "char"
        tokens["seq"]["010"] = None
        tokens["shot"]["010/0010"] = {}
        tok.save_tokens(self.project, tokens)
        self._geo("bob", _asset())
        self._geo("tim", _asset(points=((0, 0, 0), (2, 0, 0), (2, 2, 0))))
        self._geo("dog", _asset(joints=["Root", "Root/Tail"]))
        self._publish("bob", "anim", "walk", _asset(anim=_anim()))

    def _publish(self, name: str, step: str, task: str, asset: LightAsset) -> dict:
        toks = {"project": "proj", "type": "char", "name": name, "step": step, "task": task,
                "variant": "main"}
        return publish_light_asset(asset, self.project, fmt="usda",
                                   dest_dir=layout.variant_dir(self.project, toks),
                                   base_name=f"proj_char_{name}_{step}_{task}_main", user="adam")

    def _last(self, name: str, step: str, task: str) -> Path:
        return next((self.project / f"assets/char/{name}/{step}/{task}/main/last").glob("*_last.usd*"))

    def _geo(self, name: str, asset: LightAsset) -> None:
        # ADR 0034: the geometry is the GEO publish, the skeleton the RIG publish.
        self._publish(name, "geo", "modeling", asset)
        add_proposed(self.project, name, ["geo", "rig"])  # components are created by hand (ADR 0023)
        self._publish(name, "rig", "rigging", asset)
        add_proposed(self.project, name)

    def test_same_joints_same_signature(self) -> None:
        self.assertEqual(crowd.skeleton_signature(_BIPED), crowd.skeleton_signature(list(_BIPED)))
        self.assertNotEqual(crowd.skeleton_signature(_BIPED), crowd.skeleton_signature(_BIPED[:2]))
        self.assertEqual(crowd.skeleton_signature([]), "")

    def test_assets_sharing_a_rig_and_their_clips(self) -> None:
        compat = crowd.compatibility(self.project)
        self.assertEqual(compat["assets"]["bob"]["compatible"], ["tim"])
        self.assertEqual(compat["assets"]["dog"]["compatible"], [])
        self.assertEqual(compat["assets"]["bob"]["joint_count"], 3)
        # The walk clip moves Root/Hip: it fits bob and tim, not dog.
        self.assertEqual(compat["assets"]["tim"]["clips"], ["proj_char_bob_anim_walk_main"])
        self.assertEqual(compat["assets"]["dog"]["clips"], [])
        clip = compat["clips"][0]
        self.assertEqual((clip["asset"], clip["clip"], clip["range"]), ("bob", "walk", [1, 3]))

    def test_the_publish_writes_the_signature(self) -> None:
        root = self.project / "assets/char/bob/rig/rigging/main/v001/proj_char_bob_rig_rigging_main.usda"
        flux = dict(Sdf.Layer.FindOrOpen(str(root)).customLayerData)["flux"]
        self.assertEqual(flux["skeleton_signature"], crowd.skeleton_signature(_BIPED))
        self.assertEqual(flux["joint_count"], 3)
        self.assertEqual(crowd.component_skeleton(self.project, "bob")["signature"], flux["skeleton_signature"])

    def test_weights_draw_more_of_an_asset_and_a_clip(self) -> None:
        # 2026-09-25: "pouvoir choisir si on veut plus de tel asset, plus de telle anim".
        pts = [{"p": [i, 0, 0]} for i in range(400)]
        a = crowd.plan_agents(pts, ["bob", "tim"], ["walk", "run"], seed=3,
                              component_weights={"bob": 3, "tim": 1}, clip_weights={"walk": 1, "run": 0})
        bob = sum(1 for x in a if x["component"] == "bob")
        self.assertTrue(250 < bob < 350, bob)
        self.assertEqual({x["clip"] for x in a}, {"walk"})
        a = crowd.plan_agents(pts, ["bob", "tim"], [], seed=3, component_weights={"bob": 0, "tim": 1})
        self.assertEqual({x["component"] for x in a}, {"tim"})

    def test_an_agent_only_plays_a_clip_of_its_rig(self) -> None:
        pts = [{"p": [i, 0, 0]} for i in range(60)]
        a = crowd.plan_agents(pts, ["bob", "dog"], ["walk", "trot"], seed=1,
                              fits={"bob": {"walk"}, "dog": {"trot"}})
        for x in a:
            self.assertEqual(x["clip"], {"bob": "walk", "dog": "trot"}[x["component"]])
        a = crowd.plan_agents(pts, ["bob"], ["trot"], seed=1, fits={"bob": {"walk"}})
        self.assertEqual({x["clip"] for x in a}, {""})

    def test_agents_are_deterministic_with_a_seed(self) -> None:
        pts = [{"p": [i, 0, 0]} for i in range(20)]
        a = crowd.plan_agents(pts, ["bob", "tim"], ["c"], seed=7, offset=(0, 10), speed=(0.5, 2))
        b = crowd.plan_agents(pts, ["bob", "tim"], ["c"], seed=7, offset=(0, 10), speed=(0.5, 2))
        self.assertEqual(a, b)
        self.assertEqual({x["component"] for x in a}, {"bob", "tim"})
        self.assertTrue(all(0 <= x["offset"] <= 10 and 0.5 <= x["speed"] <= 2 for x in a))
        self.assertNotEqual(a, crowd.plan_agents(pts, ["bob", "tim"], ["c"], seed=8, offset=(0, 10)))
        with self.assertRaises(ValueError):
            crowd.plan_agents(pts, [], [])

    def test_preview_layer_animates_each_agent_with_its_offset(self) -> None:
        pts = [{"p": [0, 0, 0]}, {"p": [5, 0, 0], "ry": 90}]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["tim"],
                                clips=["proj_char_bob_anim_walk_main"], seed=1, offset=(4, 4), speed=(2, 2))
        self.assertEqual(res["agents"], 2)
        layer = Sdf.Layer.FindOrOpen(str(res["path"]))
        ref = layer.GetPrimAtPath("/crowd/crowd/agent_0001").referenceList.prependedItems[0]
        self.assertFalse(os.path.isabs(ref.assetPath))
        anim_ref = layer.GetPrimAtPath("/crowd/crowd/agent_0001/crowd_anim").referenceList.prependedItems[0]
        # Clip starts at frame 1: speed pivots on it (offset 4 + 1 * (1 - 0.5)).
        self.assertEqual(anim_ref.layerOffset, Sdf.LayerOffset(4.5, 0.5))
        stage = Usd.Stage.Open(str(res["path"]))
        agent = stage.GetPrimAtPath("/crowd/crowd/agent_0002")
        self.assertTrue(agent.IsA(UsdSkel.Root))
        self.assertFalse(agent.IsInstanceable())
        cache = UsdSkel.Cache()
        cache.Populate(UsdSkel.Root(agent), Usd.PrimDefaultPredicate)
        query = cache.GetSkelQuery(UsdSkel.Skeleton(stage.GetPrimAtPath("/crowd/crowd/agent_0002/skel/Skeleton")))
        anim = query.GetAnimQuery()
        self.assertTrue(anim)
        # Speed 2, offset 4: the clip's first frame (1) plays at 1 + 4 = 5, then twice as fast.
        self.assertEqual(anim.GetJointTransformTimeSamples(), [5.0, 5.5, 6.0])
        self.assertEqual(stage.GetDefaultPrim().GetPath(), Sdf.Path("/crowd"))

    def test_preview_without_shot_and_without_anim_places_static_agents(self) -> None:
        # 2026-09-26: a project without shots, no anim: the agents must still show.
        res = crowd.build_crowd(self.project, "", "", "crowd", [{"p": [1, 0, 0]}], components=["dog"], clips=[])
        self.assertEqual(res["agents"], 1)
        self.assertEqual(Path(res["path"]).parent, self.project / "work" / "crowd")
        stage = Usd.Stage.Open(str(res["path"]))
        agent = stage.GetPrimAtPath("/crowd/crowd/agent_0001")
        self.assertTrue(agent.IsValid() and agent.GetChildren())
        self.assertFalse(agent.HasRelationship("skel:animationSource"))
        with self.assertRaises(ValueError):
            crowd.build_crowd(self.project, "", "", "crowd", [{"p": [0, 0, 0]}], components=["dog"],
                              clips=[], publish=True)

    def test_asset_without_component_uses_the_input_file(self) -> None:
        geo = Path(self._tmp.name) / "ogre.usda"
        stage = Usd.Stage.CreateNew(str(geo))
        stage.DefinePrim("/ogre/body", "Mesh")
        stage.GetRootLayer().Save()
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                components=["ogre"], clips=[],
                                sources={"ogre": {"file": geo.as_posix(), "prim": "/ogre"}})
        self.assertEqual(res["agents"], 1)
        crowd_stage = Usd.Stage.Open(str(res["path"]))
        self.assertTrue(crowd_stage.GetPrimAtPath("/crowd/crowd/agent_0001/body").IsValid())

    def _ogre(self, run: bool = False) -> Path:
        """A component like ogre: skinned skeleton, its walk in an "on" variant bound on the
        skeleton itself (what component_auto writes for an ANIM file with a rig target)."""
        tokens = tok.load_tokens(self.project)
        tokens["name"]["ogre"] = "char"
        tok.save_tokens(self.project, tokens)
        walk = self._last("bob", "anim", "walk")
        root = crowd._clip_root(walk)
        last = self.project / "assets/char/ogre/usd/component/last/proj_char_ogre_component_last.usda"
        last.parent.mkdir(parents=True)
        layer = Sdf.Layer.CreateNew(str(last))
        ogre = Sdf.PrimSpec(layer, "ogre", Sdf.SpecifierDef, "SkelRoot")
        skel = Sdf.PrimSpec(Sdf.PrimSpec(ogre, "skel", Sdf.SpecifierDef, "Scope"), "Skeleton",
                            Sdf.SpecifierDef, "Skeleton")
        joints = Sdf.AttributeSpec(skel, "joints", Sdf.ValueTypeNames.TokenArray, Sdf.VariabilityUniform)
        joints.default = _BIPED
        rest = Sdf.AttributeSpec(skel, "restTransforms", Sdf.ValueTypeNames.Matrix4dArray, Sdf.VariabilityUniform)
        rest.default = Vt.Matrix4dArray([Gf.Matrix4d(1)] * len(_BIPED))
        vset = Sdf.VariantSetSpec(ogre, "anim_walk")
        Sdf.VariantSpec(vset, "off")
        on = Sdf.VariantSpec(vset, "on").primSpec
        anim = Sdf.PrimSpec(Sdf.PrimSpec(on, "anims", Sdf.SpecifierDef), "walk", Sdf.SpecifierDef)
        anim.referenceList.prependedItems = [Sdf.Reference(os.path.relpath(walk, last.parent).replace(os.sep, "/"),
                                                           Sdf.Path(f"/{root}/skel/Anim"))]
        over = Sdf.PrimSpec(Sdf.PrimSpec(on, "skel", Sdf.SpecifierOver), "Skeleton", Sdf.SpecifierOver)
        over.SetInfo("apiSchemas", Sdf.TokenListOp.Create(prependedItems=["SkelBindingAPI"]))
        Sdf.RelationshipSpec(over, "skel:animationSource", False).targetPathList.explicitItems = [
            Sdf.Path("/ogre/anims/walk")]
        names = ["anim_walk"]
        if run:
            # A second clip, starting at 11: same skeleton binding (the stronger one wins in USD).
            anim_run = AnimData(joints=["Root/Hip"], times=[11.0, 12.0], translations=[[(0, 0, 0)]] * 2,
                                rotations=[[(0, 0, 0, 1)]] * 2, scales=[[(1, 1, 1)]] * 2, fps=24.0)
            self._publish("bob", "anim", "run", _asset(anim=anim_run))
            run_file = self._last("bob", "anim", "run")
            vset = Sdf.VariantSetSpec(ogre, "anim_run")
            Sdf.VariantSpec(vset, "off")
            on = Sdf.VariantSpec(vset, "on").primSpec
            item = Sdf.PrimSpec(Sdf.PrimSpec(on, "anims", Sdf.SpecifierDef), "run", Sdf.SpecifierDef)
            item.referenceList.prependedItems = [Sdf.Reference(
                os.path.relpath(run_file, last.parent).replace(os.sep, "/"),
                Sdf.Path(f"/{crowd._clip_root(run_file)}/skel/Anim"))]
            over = Sdf.PrimSpec(Sdf.PrimSpec(on, "skel", Sdf.SpecifierOver), "Skeleton", Sdf.SpecifierOver)
            over.SetInfo("apiSchemas", Sdf.TokenListOp.Create(prependedItems=["SkelBindingAPI"]))
            Sdf.RelationshipSpec(over, "skel:animationSource", False).targetPathList.explicitItems = [
                Sdf.Path("/ogre/anims/run")]
            ogre.variantSelections["anim_run"] = "on"
            names.append("anim_run")
        ogre.variantSetNameList.prependedItems = names
        ogre.variantSelections["anim_walk"] = "on"
        layer.defaultPrim = "ogre"
        layer.Save()
        return last

    def _skel_anim_times(self, path: Path, agent: str):
        stage = Usd.Stage.Open(str(path))
        skel = UsdSkel.Skeleton(stage.GetPrimAtPath(f"/crowd/crowd/{agent}/skel/Skeleton"))
        query = UsdSkel.Cache().GetSkelQuery(skel)
        cache = UsdSkel.Cache()
        cache.Populate(UsdSkel.Root(stage.GetPrimAtPath(f"/crowd/crowd/{agent}")), Usd.PrimDefaultPredicate)
        anim = cache.GetSkelQuery(skel).GetAnimQuery()
        return anim.GetJointTransformTimeSamples() if anim else None

    def test_animation_unchecked_in_flux_import_does_not_play(self) -> None:
        # 2026-09-26: both anims of ogre unchecked in FLUX Import, the crowd played one.
        self._ogre()
        pts = [{"p": [0, 0, 0]}]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                looks={"ogre": {"variants": {"anim_walk": "off"}, "inactive": []}})
        self.assertIsNone(self._skel_anim_times(res["path"], "agent_0001"))
        self.assertFalse(Usd.Stage.Open(str(res["path"])).GetPrimAtPath("/crowd/crowd/agent_0001/crowd_anim"))

    def test_asset_animation_gets_offset_and_speed(self) -> None:
        # The asset's own animation (checked in FLUX Import) follows Decalage / Vitesse.
        self._ogre()
        pts = [{"p": [0, 0, 0]}]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                offset=(4, 4), speed=(2, 2),
                                looks={"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}})
        self.assertEqual(self._skel_anim_times(res["path"], "agent_0001"), [5.0, 5.5, 6.0])

    def test_crowd_clip_beats_the_asset_animation(self) -> None:
        self._ogre()
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                components=["ogre"], clips=["proj_char_bob_anim_walk_main"], offset=(10, 10))
        self.assertEqual(self._skel_anim_times(res["path"], "agent_0001"), [11.0, 12.0, 13.0])

    def test_rotation_noise_varies_agents_but_not_the_root(self) -> None:
        self._ogre()
        pts = [{"p": [0, 0, 0]}, {"p": [2, 0, 0]}]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                rot_noise=5.0, looks={"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}})
        noise = Path(res["path"]).with_name(Path(res["path"]).stem + "_noise.usdc")
        self.assertTrue(noise.is_file())
        stage = Usd.Stage.Open(str(res["path"]))
        r1 = stage.GetPrimAtPath("/crowd/crowd/agent_0001/crowd_anim").GetAttribute("rotations").Get(2)
        r2 = stage.GetPrimAtPath("/crowd/crowd/agent_0002/crowd_anim").GetAttribute("rotations").Get(2)
        self.assertEqual(len(r1), 1)                         # the walk animates Root/Hip only
        self.assertNotEqual(r1[0], r2[0])
        # Same seed, same crowd.
        again = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                  rot_noise=5.0, looks={"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}})
        stage = Usd.Stage.Open(str(again["path"]))
        self.assertEqual(stage.GetPrimAtPath("/crowd/crowd/agent_0001/crowd_anim").GetAttribute("rotations").Get(2), r1)

    def test_rotation_noise_poses_still_agents(self) -> None:
        # 2026-09-26: ogre anims unchecked, the noise did nothing (animated agents only).
        self._ogre()
        pts = [{"p": [0, 0, 0]}, {"p": [2, 0, 0]}]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                rot_noise=10.0, looks={"ogre": {"variants": {"anim_walk": "off"}, "inactive": []}})
        self.assertEqual(res["noised"], 2)
        stage = Usd.Stage.Open(str(res["path"]))
        cache = UsdSkel.Cache()
        poses = []
        for name in ("agent_0001", "agent_0002"):
            cache.Populate(UsdSkel.Root(stage.GetPrimAtPath(f"/crowd/crowd/{name}")), Usd.PrimDefaultPredicate)
            skel = UsdSkel.Skeleton(stage.GetPrimAtPath(f"/crowd/crowd/{name}/skel/Skeleton"))
            anim = cache.GetSkelQuery(skel).GetAnimQuery()
            self.assertTrue(anim)
            rot = UsdSkel.Animation(anim.GetPrim()).GetRotationsAttr().Get()
            self.assertEqual(rot[0], Gf.Quatf(1.0))                  # root untouched
            self.assertNotEqual(rot[1], Gf.Quatf(1.0))
            poses.append(rot[1])
        self.assertNotEqual(poses[0], poses[1])

    def test_noise_with_joint_names_without_path(self) -> None:
        noise = crowd._joint_noise(["hips", "spine", "head"], 10.0, "k")
        self.assertEqual(noise[0], Gf.Quatf(1.0))
        self.assertNotEqual(noise[1], Gf.Quatf(1.0))
        self.assertNotEqual(noise[2], Gf.Quatf(1.0))

    def test_two_checked_animations_are_shared_between_agents(self) -> None:
        # 2026-09-26: both ogre anims checked in FLUX Import, the crowd played one only.
        self._ogre(run=True)
        pts = [{"p": [i, 0, 0]} for i in range(12)]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                looks={"ogre": {"variants": {"anim_walk": "on", "anim_run": "on"}, "inactive": []}})
        starts = {self._skel_anim_times(res["path"], f"agent_{i + 1:04d}")[0] for i in range(12)}
        self.assertEqual(starts, {1.0, 11.0})
        # Only one checked: every agent plays it.
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                looks={"ogre": {"variants": {"anim_walk": "off", "anim_run": "on"}, "inactive": []}})
        starts = {self._skel_anim_times(res["path"], f"agent_{i + 1:04d}")[0] for i in range(12)}
        self.assertEqual(starts, {11.0})

    def test_rotation_noise_moves_and_differs_per_agent(self) -> None:
        # 2026-09-26: random along the animation, not the same noise on every agent.
        self._ogre()
        base = {1.0: _anim().rotations[0][0], 2.0: _anim().rotations[1][0], 3.0: _anim().rotations[2][0]}
        looks = {"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}}

        def noise(freq):
            res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}, {"p": [2, 0, 0]}],
                                    components=["ogre"], clips=[], rot_noise=10.0, noise_freq=freq, looks=looks)
            stage = Usd.Stage.Open(str(res["path"]))
            out = {}
            for name in ("agent_0001", "agent_0002"):
                attr = stage.GetPrimAtPath(f"/crowd/crowd/{name}/crowd_anim").GetAttribute("rotations")
                out[name] = []
                for t, (x, y, z, w) in base.items():
                    out[name].append(Gf.Quatf(w, x, y, z).GetInverse() * attr.Get(t)[0])
            return out

        moving = noise(1.0)
        self.assertNotEqual(moving["agent_0001"][0], moving["agent_0001"][2])     # moves in time
        self.assertNotEqual(moving["agent_0001"], moving["agent_0002"])           # per agent
        still = noise(0.0)
        a, b = still["agent_0001"][0], still["agent_0001"][2]
        self.assertTrue(Gf.IsClose(a.GetImaginary(), b.GetImaginary(), 1e-4))

    def test_instanceable_asset_still_gets_offset_and_noise(self) -> None:
        # 2026-09-26: noise 1000 did nothing. An instanceable asset made every agent an
        # instance: USD ignores what the crowd writes under it (anim, offset, noise).
        last = self._ogre()
        layer = Sdf.Layer.FindOrOpen(str(last))
        layer.GetPrimAtPath("/ogre").instanceable = True
        layer.Save()
        looks = {"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}}
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                components=["ogre"], clips=[], offset=(4, 4), speed=(2, 2),
                                rot_noise=1000.0, looks=looks)
        stage = Usd.Stage.Open(str(res["path"]))
        self.assertFalse(stage.GetPrimAtPath("/crowd/crowd/agent_0001").IsInstance())
        self.assertEqual(self._skel_anim_times(res["path"], "agent_0001"), [5.0, 5.5, 6.0])
        rot = stage.GetPrimAtPath("/crowd/crowd/agent_0001/crowd_anim").GetAttribute("rotations").Get(5.5)
        self.assertNotEqual(rot[0], Gf.Quatf(0.9238795, 0, 0.3826834, 0))
        self.assertEqual(res["noised"], 1)
        self.assertIn("ogre : 1 squelette(s), 3 joints, 1 anim(s), instance retiree", res["info"])

    def test_instanced_mode_shares_a_few_variations(self) -> None:
        # 2026-09-26: unique agents lag; instanced mode = N variations per asset / anim.
        self._ogre()
        pts = [{"p": [i, 0, 0]} for i in range(40)]
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", pts, components=["ogre"], clips=[],
                                offset=(0, 20), rot_noise=10.0, variations=4,
                                looks={"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}})
        self.assertEqual(res["agents"], 40)
        self.assertLessEqual(res["variations"], 4)
        self.assertGreater(res["variations"], 1)
        self.assertEqual(res["noised"], 40)
        stage = Usd.Stage.Open(str(res["path"]))
        agents = [stage.GetPrimAtPath(f"/crowd/crowd/agent_{i + 1:04d}") for i in range(40)]
        self.assertTrue(all(a.IsInstance() for a in agents))
        self.assertEqual(len({a.GetPrototype().GetPath() for a in agents}), res["variations"])
        self.assertTrue(stage.GetPrimAtPath("/crowd_protos").IsAbstract())
        # Each variation plays with its own offset, seen through the instances.
        starts = set()
        for a in agents:
            skel = UsdSkel.Skeleton(stage.GetPrimAtPath(a.GetPath().AppendPath("skel/Skeleton")))
            cache = UsdSkel.Cache()
            cache.Populate(UsdSkel.Root(a), Usd.TraverseInstanceProxies())
            starts.add(cache.GetSkelQuery(skel).GetAnimQuery().GetJointTransformTimeSamples()[0])
        self.assertEqual(len(starts), res["variations"])
        self.assertEqual(stage.GetPrimAtPath("/crowd/crowd/agent_0001").GetAttribute("xformOp:translate").Get(),
                         Gf.Vec3d(0, 0, 0))
        self.assertEqual(stage.GetPrimAtPath("/crowd/crowd/agent_0002").GetAttribute("xformOp:translate").Get(),
                         Gf.Vec3d(1, 0, 0))

    def test_status_tells_whether_the_bones_move_the_mesh(self) -> None:
        # 2026-09-26: "not sure the bones are real": the status says what skins what.
        tokens = tok.load_tokens(self.project)
        tokens["name"]["skin"] = "char"
        tok.save_tokens(self.project, tokens)
        skinned = _asset()
        skinned.meshes[0].joint_indices = [2, 2, 2]
        skinned.meshes[0].joint_weights = [1.0, 1.0, 1.0]
        skinned.meshes[0].influences_per_point = 1
        self._geo("skin", skinned)
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                components=["skin"], clips=["proj_char_bob_anim_walk_main"])
        self.assertIn("agent_0001 : Skeleton skinne 1 mesh, anim crowd_anim", res["info"])
        # Not skinned (tim): said too.
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                components=["tim"], clips=["proj_char_bob_anim_walk_main"])
        self.assertTrue(any("la geo ne suit pas les bones" in i for i in res["info"]))

    def test_noise_moves_the_skinned_points(self) -> None:
        tokens = tok.load_tokens(self.project)
        tokens["name"]["skin"] = "char"
        tok.save_tokens(self.project, tokens)
        skinned = _asset(points=((0, 0, 0), (1, 0, 0), (1, 1, 0)))
        skinned.meshes[0].joint_indices = [2, 2, 2]
        skinned.meshes[0].joint_weights = [1.0, 1.0, 1.0]
        skinned.meshes[0].influences_per_point = 1
        self._geo("skin", skinned)

        def points(noise):
            res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                    components=["skin"], clips=["proj_char_bob_anim_walk_main"], rot_noise=noise)
            stage = Usd.Stage.Open(str(res["path"]))
            root = UsdSkel.Root(stage.GetPrimAtPath("/crowd/crowd/agent_0001"))
            cache = UsdSkel.Cache()
            cache.Populate(root, Usd.PrimDefaultPredicate)
            binding = cache.ComputeSkelBindings(root, Usd.PrimDefaultPredicate)[0]
            skel_q = cache.GetSkelQuery(binding.GetSkeleton())
            xforms = skel_q.ComputeSkinningTransforms(2.0)
            target = binding.GetSkinningTargets()[0]
            pts = UsdGeom.Mesh(target.GetPrim()).GetPointsAttr().Get()
            target.ComputeSkinnedPoints(xforms, pts, 2.0)
            return list(pts)

        self.assertNotEqual(points(0.0), points(30.0))

    def test_noise_reads_an_animation_behind_a_payload(self) -> None:
        # 2026-09-26, ogre: "pas de rotation de joint lisible, pas de noise". A clip whose
        # SkelAnimation sits behind a payload is read the way the agent composes it.
        last = self._ogre()
        folder = last.parent
        data = Sdf.Layer.CreateNew(str(folder / "clip_data.usda"))
        anim = Sdf.PrimSpec(Sdf.PrimSpec(Sdf.PrimSpec(data, "CLIP", Sdf.SpecifierDef), "skel",
                                         Sdf.SpecifierDef), "Anim", Sdf.SpecifierDef, "SkelAnimation")
        Sdf.AttributeSpec(anim, "joints", Sdf.ValueTypeNames.TokenArray, Sdf.VariabilityUniform).default = \
            ["Root/Hip"]
        rot = Sdf.AttributeSpec(anim, "rotations", Sdf.ValueTypeNames.QuatfArray)
        for t in (1.0, 2.0, 3.0):
            data.SetTimeSample(rot.path, t, Vt.QuatfArray([Gf.Quatf(1.0)]))
        data.Save()
        entry = Sdf.Layer.CreateNew(str(folder / "clip.usda"))
        root = Sdf.PrimSpec(entry, "CLIP", Sdf.SpecifierDef)
        root.payloadList.prependedItems = [Sdf.Payload("./clip_data.usda", Sdf.Path("/CLIP"))]
        entry.Save()
        layer = Sdf.Layer.FindOrOpen(str(last))
        walk = layer.GetPrimAtPath("/ogre{anim_walk=on}anims/walk")
        walk.referenceList.prependedItems = [Sdf.Reference("./clip.usda", Sdf.Path("/CLIP/skel/Anim"))]
        layer.Save()
        res = crowd.build_crowd(self.project, "010", "0010", "crowd", [{"p": [0, 0, 0]}],
                                components=["ogre"], clips=[], rot_noise=20.0,
                                looks={"ogre": {"variants": {"anim_walk": "on"}, "inactive": []}})
        self.assertEqual(res["noised"], 1, res["warnings"])
        stage = Usd.Stage.Open(str(res["path"]))
        rot = stage.GetPrimAtPath("/crowd/crowd/agent_0001/crowd_anim").GetAttribute("rotations").Get(2.0)
        self.assertNotEqual(rot[0], Gf.Quatf(1.0))

    def test_noise_warning_says_why(self) -> None:
        bad = crowd._read_rotations(self.project / "nowhere.usda", "/X")
        self.assertIn("error", bad)

    def _publish_crowd(self, group: str = "crowd") -> dict:
        pts = [{"p": [0, 0, 0]}, {"p": [5, 0, 0]}]
        return crowd.build_crowd(self.project, "010", "0010", group, pts, components=["bob", "tim"],
                                 clips=["proj_char_bob_anim_walk_main", "nope"], publish=True, user="adam")

    def test_publish_writes_a_frozen_crowd_version(self) -> None:
        res = self._publish_crowd()
        base = "proj_sq010_sh0010_crowd_crowd_main"         # no group = default variant
        self.assertEqual((res["version"], res["base"]), ("v001", base))
        self.assertIn("clip inconnu : nope", res["warnings"])
        self.assertIn("crowd", tok.load_tokens(self.project)["step_shot"])
        folder = self.project / "shots/010/0010/crowd/crowd/main"
        self.assertTrue((folder / "last" / f"{base}_last.usda").is_file())
        # Frozen (ADR 0017): the published crowd references the component and clip versions.
        layer = Sdf.Layer.FindOrOpen(str(folder / "v001" / f"{base}.usda"))
        refs = [r.assetPath for path in ("/crowd/crowd/agent_0001", "/crowd/crowd/agent_0001/crowd_anim")
                for r in layer.GetPrimAtPath(path).referenceList.prependedItems]
        self.assertTrue(refs and not any("/last/" in r for r in refs), refs)

    def test_a_named_group_is_the_variant(self) -> None:
        res = self._publish_crowd("Fans Left")
        self.assertEqual(res["base"], "proj_sq010_sh0010_crowd_crowd_fansLeft")
        self.assertTrue((self.project / "shots/010/0010/crowd/crowd/fansLeft/v001").is_dir())

    def test_publish_adds_the_crowd_layer_to_the_shot_stage(self) -> None:
        from features.usd_assembler import shot_stage as ss

        res = self._publish_crowd()
        stage = Usd.Stage.Open(str(ss.last_file(self.project, "010", "0010")))
        self.assertTrue(any(res["base"] in layer.identifier for layer in stage.GetLayerStack()))
        self.assertTrue(stage.GetPrimAtPath("/crowd/crowd/agent_0002/geo/render/body"))


if __name__ == "__main__":
    unittest.main()
