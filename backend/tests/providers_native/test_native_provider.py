# Bricks milestone 1, step 3: the native provider passes the shared flux_contracts
# contract tests (the Kitsu adapter will run the same ones), plus FLUX-specific mapping
# checks. Data: the bricks_baseline temp project (asset UTAH with a light USD publish,
# sequence SQ010 / shot SH010).

from __future__ import annotations

import unittest

import providers  # noqa: F401  (flux_contracts on sys.path)
from flux_contracts import LAST, EntityRef, Traits, Version
from flux_contracts.testing import (
    EntitiesContractTests,
    LocationsContractTests,
    PersonsContractTests,
    ProfileProviderContractTests,
)

from providers.native import NativeEntities, NativeLocations, NativePersons, NativeProfile
from tests.bricks_baseline._fixture import PROJECT, BaselineProject

ASSET = EntityRef(PROJECT, "entity:asset", "UTAH")
SEQ = EntityRef(PROJECT, "entity:sequence", "SQ010")
SHOT = EntityRef(PROJECT, "entity:shot", "SH010", SEQ)
GEO = Traits({"step": "step:GEO"})


class _Project(unittest.TestCase):
    def setUp(self) -> None:
        self.env = BaselineProject()
        self.env.start()
        self.addCleanup(self.env.stop)
        self.project = PROJECT


class NativeEntitiesContract(EntitiesContractTests, _Project):
    def setUp(self) -> None:
        super().setUp()
        self.entities = NativeEntities()
        self.asset_ref = ASSET
        self.shot_ref = SHOT
        self.missing_ref = EntityRef(PROJECT, "entity:asset", "NOBODY")


class NativeLocationsContract(LocationsContractTests, _Project):
    def setUp(self) -> None:
        super().setUp()
        self.locations = NativeLocations()
        self.published_ref = ASSET
        self.published_traits = GEO
        self.unpublished_traits = Traits({"step": "step:RIG"})


class NativeProfileContract(ProfileProviderContractTests, _Project):
    def setUp(self) -> None:
        super().setUp()
        self.profile_provider = NativeProfile()


def _add_artist(name: str, first: str = "", last: str = "") -> None:
    from utils import user_utils

    user_utils.create_user_dir(name)
    if first or last:
        assert user_utils.write_user_data(name, {"first_name": first, "last_name": last})


class NativePersonsContract(PersonsContractTests, _Project):
    def setUp(self) -> None:
        super().setUp()
        _add_artist("ALICE", "Alice", "Doe")
        _add_artist("BOB")
        self.persons = NativePersons()

    def test_artist_fields(self) -> None:
        people = {p.key: p for p in self.persons.list_persons(PROJECT)}
        self.assertEqual(set(people), {"ALICE", "BOB"})
        self.assertEqual(people["ALICE"].display_name, "Alice Doe")
        self.assertEqual(people["BOB"].display_name, "BOB")

    def test_every_assignee_is_a_person_key(self) -> None:
        from features.production import production_store as store

        data = store.load_production(PROJECT)
        data["assets"][0]["task_details"] = {"MODEL": {"assignee": "ALICE, BOB"}}
        self.assertTrue(store.save_production(PROJECT, data))
        keys = {p.key for p in self.persons.list_persons(PROJECT)}
        assignees = {a for t in NativeEntities().list_project_tasks(PROJECT) for a in t.assignees}
        self.assertEqual(assignees, {"ALICE", "BOB"})
        self.assertLessEqual(assignees, keys)


class NativeMapping(_Project):
    def test_asset_entity(self) -> None:
        entity = NativeEntities().get_entity(ASSET)
        self.assertEqual(entity.id, "a_1")
        self.assertEqual(entity.type, "class:CHAR")

    def test_asset_tasks(self) -> None:
        tasks = NativeEntities().list_tasks(ASSET)
        self.assertEqual([(t.name, t.steps, t.order) for t in tasks],
                         [("MODEL", ("step:GEO",), 0), ("RIG", ("step:RIG",), 1)])

    def test_shot_detail_without_task_is_not_a_task(self) -> None:
        # SH010 only has a task_details entry (no task): nothing is listed.
        self.assertEqual(NativeEntities().list_tasks(SHOT), [])

    def test_shot_inherits_sequence_tasks(self) -> None:
        from features.production import production_store as store

        data = store.load_production(PROJECT)
        data["sequences"][0]["tasks"] = [
            {"id": "t_s", "name": "ANIM", "order": 0, "type_tokens": ["ANIM"]}]
        store.save_production(PROJECT, data)
        tasks = NativeEntities().list_tasks(SHOT)
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertEqual((task.name, task.steps), ("ANIM", ("step:ANIM",)))
        # Review data comes from the shot's own task_details.
        self.assertEqual((task.status, task.assignees), ("status:WIP", ("ALICE",)))
        self.assertTrue(task.attributes["inherited"])

    def test_project_tasks_carry_inherited_shot_tasks(self) -> None:
        from features.production import production_store as store

        data = store.load_production(PROJECT)
        data["sequences"][0]["tasks"] = [
            {"id": "t_s", "name": "ANIM", "order": 0, "type_tokens": ["ANIM"]}]
        store.save_production(PROJECT, data)
        mine = NativeEntities().list_project_tasks(PROJECT, assignee="alice")
        self.assertEqual([(t.entity, t.name) for t in mine], [(SHOT, "ANIM")])
        everything = NativeEntities().list_project_tasks(PROJECT)
        self.assertEqual([(t.entity.kind, t.name) for t in everything],
                         [("entity:asset", "MODEL"), ("entity:asset", "RIG"),
                          ("entity:sequence", "ANIM"), ("entity:shot", "ANIM")])

    def test_shot_without_inheritance(self) -> None:
        from features.production import production_store as store

        data = store.load_production(PROJECT)
        data["sequences"][0]["tasks"] = [{"id": "t_s", "name": "ANIM", "type_tokens": ["ANIM"]}]
        data["shots"][0]["inherit_tasks"] = False
        store.save_production(PROJECT, data)
        self.assertEqual(NativeEntities().list_tasks(SHOT), [])

    def test_last_reads_recorded_version(self) -> None:
        loc = NativeLocations().resolve(ASSET, GEO)
        versions = NativeLocations().list_versions(ASSET, GEO)
        self.assertIn("CHAR_GEO_UTAH_null", loc.path)
        self.assertTrue(loc.path.startswith(str(self.env.project)))
        self.assertEqual(loc.version, versions[-1])

    def test_bare_step_and_format_traits(self) -> None:
        loc = NativeLocations().resolve(ASSET, Traits({"step": "GEO", "format": "usd"}))
        self.assertIsNotNone(loc)
        self.assertIsNone(NativeLocations().resolve(ASSET, Traits({"step": "GEO",
                                                                   "format": "abc"})))

    def test_version_file(self) -> None:
        # A USD layer publish is a version folder <base>_v001/ holding <base>.usd.
        loc = NativeLocations().resolve(ASSET, GEO, Version(1))
        path = loc.path.replace("\\", "/")
        self.assertTrue(path.endswith("/CHAR_GEO_UTAH_null_v001/CHAR_GEO_UTAH_null.usd"), path)
        self.assertEqual(loc.version, Version(1))

    def test_no_step_trait(self) -> None:
        self.assertIsNone(NativeLocations().resolve(ASSET, Traits({})))
        self.assertEqual(NativeLocations().list_versions(ASSET, Traits({})), [])

    def test_unknown_asset(self) -> None:
        ref = EntityRef(PROJECT, "entity:asset", "NOBODY")
        self.assertIsNone(NativeLocations().resolve(ref, GEO, LAST))

    def test_profile_labels(self) -> None:
        profile = NativeProfile().get_profile()
        self.assertEqual(profile.label("class:CHAR"), "Chara")
        self.assertEqual(profile.label("status:WIP"), "En cours")
        self.assertEqual([e.key for e in profile.domain("class")][:3],
                         ["class:CHAR", "class:ENV", "class:PROPS"])
        # Legacy shot departments in CLASS tokens are steps, not asset classes.
        self.assertIsNone(profile.get("class:ANIM"))
        self.assertIsNotNone(profile.get("step:ANIM"))

    def test_project_tokens_add_keys(self) -> None:
        from features.folder_manager import tokens as tok

        tok.add_token(self.env.project, "CLASS", "VEHICLE", "assets/vehicles")
        tok.add_token(self.env.project, "TYPE", "UV", "uv")
        profile = NativeProfile().get_profile(PROJECT)
        self.assertEqual(profile.label("class:VEHICLE"), "VEHICLE")
        self.assertIsNotNone(profile.get("step:UV"))
        self.assertIsNone(NativeProfile().get_profile().get("class:VEHICLE"))


if __name__ == "__main__":
    unittest.main()
