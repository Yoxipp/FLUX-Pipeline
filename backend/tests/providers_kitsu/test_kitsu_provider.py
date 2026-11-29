# Bricks milestone 1, step 7: the Kitsu provider passes the same flux_contracts suites as
# the native one, on hand-written Zou payloads (zou_demo.json) replayed by a fake
# transport. Not proof against a live Kitsu: that check waits for the local Docker Zou.

from __future__ import annotations

import json
import unittest
from pathlib import Path

import providers  # noqa: F401  (flux_contracts on sys.path)
from flux_contracts import EntityRef
from flux_contracts.testing import EntitiesContractTests, ProfileProviderContractTests
from providers.kitsu import (
    KitsuClient,
    KitsuEntities,
    KitsuError,
    KitsuProfile,
    KitsuVocab,
)

PAYLOADS = json.loads((Path(__file__).with_name("zou_demo.json")).read_text(encoding="utf-8"))
API = "http://kitsu.test/api"
PROJECT = "Demo"
ASSET = EntityRef(PROJECT, "entity:asset", "Utah")
SEQ = EntityRef(PROJECT, "entity:sequence", "SQ010")
SHOT = EntityRef(PROJECT, "entity:shot", "SH010", SEQ)


class FakeZou:
    """Replays PAYLOADS; unknown paths are 404, like Zou on an unknown id."""

    def __init__(self, token: str = "tok") -> None:
        self.token = token
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        path = url[len(API) + 1:]
        if method == "POST" and path == "auth/login":
            ok = body == {"email": "ada@test", "password": "pw"}
            return (200, {"access_token": self.token}) if ok else (401, None)
        if headers.get("Authorization") != f"Bearer {self.token}":
            return 401, None
        if path in PAYLOADS:
            return 200, PAYLOADS[path]
        return 404, None


def _client(**kwargs) -> tuple[KitsuClient, FakeZou]:
    fake = FakeZou()
    kwargs.setdefault("token", "tok")
    return KitsuClient("http://kitsu.test", transport=fake, **kwargs), fake


class KitsuEntitiesContract(EntitiesContractTests, unittest.TestCase):
    def setUp(self) -> None:
        self.entities = KitsuEntities(_client()[0])
        self.project = PROJECT
        self.asset_ref = ASSET
        self.shot_ref = SHOT
        self.missing_ref = EntityRef(PROJECT, "entity:asset", "NOBODY")


class KitsuProfileContract(ProfileProviderContractTests, unittest.TestCase):
    def setUp(self) -> None:
        self.profile_provider = KitsuProfile(_client()[0])
        self.project = PROJECT


class KitsuMapping(unittest.TestCase):
    def setUp(self) -> None:
        self.client, self.fake = _client()
        self.entities = KitsuEntities(self.client)

    def test_asset_type_is_class_key(self) -> None:
        entity = self.entities.get_entity(EntityRef(PROJECT, "entity:asset", "utah"))
        self.assertEqual(entity.ref, EntityRef(PROJECT, "entity:asset", "Utah"))
        self.assertEqual((entity.id, entity.type), ("a1", "class:CHARACTER"))

    def test_class_and_step_maps(self) -> None:
        vocab = KitsuVocab(class_map={"Character": "CHAR"}, step_map={"mod": "GEO"})
        entities = KitsuEntities(self.client, vocab)
        self.assertEqual(entities.get_entity(ASSET).type, "class:CHAR")
        self.assertEqual(entities.list_tasks(ASSET)[0].steps, ("step:GEO",))

    def test_asset_tasks(self) -> None:
        tasks = self.entities.list_tasks(ASSET)
        self.assertEqual(
            [(t.name, t.steps, t.order, t.status, t.assignee) for t in tasks],
            [("Modeling", ("step:MOD",), 1, "status:WIP", "ada"),
             ("Modeling/proxy", ("step:MOD",), 1, "status:DONE", "Bob Animator"),
             ("Rigging", ("step:RIG",), 2, "status:TODO", None)])
        self.assertEqual(tasks[0].attributes["assignees"], ("ada", "Bob Animator"))

    def test_shots_keep_their_sequence(self) -> None:
        # Two shots named SH010 in two sequences: the parent tells them apart.
        other = EntityRef(PROJECT, "entity:shot", "SH010",
                          EntityRef(PROJECT, "entity:sequence", "SQ020"))
        self.assertEqual(self.entities.get_entity(SHOT).id, "sh1")
        self.assertEqual(self.entities.get_entity(other).id, "sh3")
        names = [e.ref.name for e in self.entities.list_entities(PROJECT, parent=SEQ)]
        self.assertEqual(names, ["SH010", "SH020"])
        self.assertEqual([t.name for t in self.entities.list_tasks(SHOT)], ["Animation"])

    def test_unknown_project(self) -> None:
        self.assertEqual(self.entities.list_entities("Nope"), [])
        self.assertIsNone(self.entities.get_entity(EntityRef("Nope", "entity:asset", "Utah")))

    def test_project_without_collections(self) -> None:
        # "Other" exists but its collections 404: empty, no error.
        self.assertEqual(self.entities.list_entities("Other"), [])

    def test_gets_are_cached(self) -> None:
        self.entities.list_entities(PROJECT)
        count = len(self.fake.calls)
        self.entities.list_entities(PROJECT)
        self.assertEqual(len(self.fake.calls), count)
        self.client.clear_cache()
        self.entities.list_entities(PROJECT)
        self.assertGreater(len(self.fake.calls), count)


class KitsuProfileMapping(unittest.TestCase):
    def test_entries(self) -> None:
        profile = KitsuProfile(_client()[0]).get_profile(PROJECT)
        self.assertEqual(profile.label("class:CHARACTER"), "Character")
        step = profile.get("step:ANIM")
        self.assertEqual((step.label, step.color, step.order), ("Animation", "#26A69A", 10))
        self.assertEqual(profile.label("status:WIP"), "Work In Progress")
        self.assertEqual([e.key for e in profile.domain("status")],
                         ["status:TODO", "status:WIP", "status:DONE"])


class KitsuClientAuth(unittest.TestCase):
    def test_login_then_bearer(self) -> None:
        client, fake = _client(token=None, email="ada@test", password="pw")
        self.assertTrue(client.get_list("data/projects"))
        self.assertEqual(fake.calls[0], ("POST", f"{API}/auth/login"))

    def test_bad_login(self) -> None:
        client, _ = _client(token=None, email="ada@test", password="wrong")
        with self.assertRaises(KitsuError):
            client.get("data/projects")

    def test_no_credentials(self) -> None:
        client, _ = _client(token=None)
        with self.assertRaises(KitsuError):
            client.get("data/projects")

    def test_http_error(self) -> None:
        client, _ = _client(token="expired")
        with self.assertRaises(KitsuError):
            client.get("data/projects")

    def test_api_root(self) -> None:
        self.assertEqual(KitsuClient("http://h/api/").api, "http://h/api")
        self.assertEqual(KitsuClient("http://h").api, "http://h/api")


class KitsuRouteInjection(unittest.TestCase):
    """The /entities and /profile routes serve the Kitsu provider once injected."""

    def setUp(self) -> None:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from providers import registry
        from routers import entities, profile

        from tests.bricks_baseline._fixture import PROJECT as DISK_PROJECT
        from tests.bricks_baseline._fixture import BaselineProject

        # The routes still check the project on disk (utils.project_exists), so the
        # Kitsu payloads are served under the name of a temp FLUX project.
        env = BaselineProject()
        env.start()
        self.addCleanup(env.stop)
        self.disk_project = DISK_PROJECT
        payloads = dict(PAYLOADS)
        payloads["data/projects"] = [{"id": "p1", "name": DISK_PROJECT}]
        fake = FakeZou()
        transport = lambda m, u, h, b: (
            (200, payloads[u[len(API) + 1:]]) if u[len(API) + 1:] in payloads
            else fake(m, u, h, b))
        client = KitsuClient("http://kitsu.test", token="tok", transport=transport)
        app = FastAPI()
        app.include_router(entities.router, prefix="/entities")
        app.include_router(profile.router, prefix="/profile")
        app.dependency_overrides[registry.entities] = lambda: KitsuEntities(client)
        app.dependency_overrides[registry.profile] = lambda: KitsuProfile(client)
        self.http = TestClient(app)

    def test_entities_route(self) -> None:
        resp = self.http.get(f"/entities/{self.disk_project}")
        self.assertEqual(resp.status_code, 200, resp.text)
        names = sorted(e["ref"]["name"] for e in resp.json()["entities"])
        self.assertIn("Utah", names)

    def test_profile_route(self) -> None:
        resp = self.http.get("/profile", params={"project": self.disk_project})
        self.assertEqual(resp.status_code, 200, resp.text)
        keys = {e["key"] for e in resp.json()["entries"]}
        self.assertIn("step:ANIM", keys)


if __name__ == "__main__":
    unittest.main()
