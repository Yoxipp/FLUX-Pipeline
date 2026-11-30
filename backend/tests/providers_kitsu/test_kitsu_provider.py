# Bricks milestone 1, step 7: the Kitsu provider passes the same flux_contracts suites as
# the native one, on Zou payloads replayed by a fake transport: hand-written ones
# (zou_demo.json) and ones recorded from the local Docker Kitsu (zou_live.json,
# record_live_zou.py). A recording, not a live call: re-record after a Zou upgrade.

from __future__ import annotations

import json
import unittest
from pathlib import Path

import providers  # noqa: F401  (flux_contracts on sys.path)
from flux_contracts import EntityRef, resolve_person
from flux_contracts.testing import (
    EntitiesContractTests,
    PersonsContractTests,
    ProfileProviderContractTests,
)
from providers.kitsu import (
    KitsuClient,
    KitsuEntities,
    KitsuError,
    KitsuPersons,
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

    def __init__(self, token: str = "tok", payloads: dict | None = None) -> None:
        self.token = token
        self.payloads = PAYLOADS if payloads is None else payloads
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url))
        path = url[len(API) + 1:]
        if method == "POST" and path == "auth/login":
            ok = body == {"email": "ada@test", "password": "pw"}
            return (200, {"access_token": self.token}) if ok else (401, None)
        if headers.get("Authorization") != f"Bearer {self.token}":
            return 401, None
        if path in self.payloads:
            return 200, self.payloads[path]
        return 404, None


def _client(payloads: dict | None = None, **kwargs) -> tuple[KitsuClient, FakeZou]:
    fake = FakeZou(payloads=payloads)
    kwargs.setdefault("token", "tok")
    return KitsuClient("http://kitsu.test", transport=fake, **kwargs), fake


# Real Zou payloads recorded by record_live_zou.py from the local Docker Kitsu, same demo
# names as zou_demo.json: the contract suites run on them too.
LIVE = json.loads((Path(__file__).with_name("zou_live.json")).read_text(encoding="utf-8"))


class KitsuLiveEntitiesContract(EntitiesContractTests, unittest.TestCase):
    def setUp(self) -> None:
        self.entities = KitsuEntities(_client(LIVE)[0])
        self.project = PROJECT
        self.asset_ref = ASSET
        self.shot_ref = SHOT
        self.missing_ref = EntityRef(PROJECT, "entity:asset", "NOBODY")


class KitsuLiveProfileContract(ProfileProviderContractTests, unittest.TestCase):
    def setUp(self) -> None:
        self.profile_provider = KitsuProfile(_client(LIVE)[0])
        self.project = PROJECT


class KitsuLivePersonsContract(PersonsContractTests, unittest.TestCase):
    def setUp(self) -> None:
        self.persons = KitsuPersons(_client(LIVE)[0])
        self.project = PROJECT


class KitsuPersonsContract(PersonsContractTests, unittest.TestCase):
    def setUp(self) -> None:
        self.persons = KitsuPersons(_client()[0])
        self.project = PROJECT


class KitsuLivePersons(unittest.TestCase):
    def setUp(self) -> None:
        client = _client(LIVE)[0]
        self.persons = KitsuPersons(client)
        self.entities = KitsuEntities(client)

    def test_person_fields(self) -> None:
        people = {p.key: p for p in self.persons.list_persons(PROJECT)}
        self.assertEqual((people["ada"].full_name, people["ada"].email),
                         ("Ada Rigger", "ada@example.com"))
        # No desktop_login: the key is the full name, as in the task assignees.
        self.assertEqual(people["Bob Animator"].email, "bob@example.com")
        self.assertEqual(people["Bob Animator"].departments, ())

    def test_every_assignee_is_a_person_key(self) -> None:
        keys = {p.key for p in self.persons.list_persons(PROJECT)}
        assignees = {a for t in self.entities.list_project_tasks(PROJECT) for a in t.assignees}
        self.assertTrue(assignees)
        self.assertLessEqual(assignees, keys)

    def test_flux_login_finds_kitsu_tasks(self) -> None:
        # FLUX login "BOB" is no assignee name on Kitsu ("Bob Animator", no desktop_login);
        # it resolves through the email login (bob@example.com).
        people = self.persons.list_persons(PROJECT)
        bob = resolve_person(people, "BOB")
        self.assertEqual(bob.key, "Bob Animator")
        self.assertEqual(self.entities.list_project_tasks(PROJECT, assignee="BOB"), [])
        self.assertTrue(self.entities.list_project_tasks(PROJECT, assignee=bob.key))

    def test_departments_labels(self) -> None:
        payloads = dict(LIVE)
        payloads["data/persons"] = [dict(LIVE["data/persons"][1], departments=["d1", "zz"])]
        payloads["data/departments"] = [{"id": "d1", "name": "Rigging"}]
        person = KitsuPersons(_client(payloads)[0]).list_persons(PROJECT)[0]
        self.assertEqual(person.departments, ("Rigging",))

    def test_bots_left_out(self) -> None:
        payloads = dict(LIVE)
        payloads["data/persons"] = LIVE["data/persons"] + [
            {"id": "b1", "first_name": "Bot", "last_name": "", "is_bot": True}]
        keys = [p.key for p in KitsuPersons(_client(payloads)[0]).list_persons(PROJECT)]
        self.assertNotIn("Bot", keys)


class KitsuLiveMapping(unittest.TestCase):
    """What the live recording showed that the hand-written payloads had wrong."""

    def setUp(self) -> None:
        self.entities = KitsuEntities(_client(LIVE)[0])

    def test_asset_tasks_keep_assignees(self) -> None:
        # Zou only sends assignees with relations=true; the default task types have an
        # empty short_name, so the step key comes from the name.
        tasks = self.entities.list_tasks(ASSET)
        self.assertEqual(
            [(t.name, t.steps, t.status, t.assignees) for t in tasks],
            [("Modeling", ("step:MODELING",), "status:WIP", ("ada", "Bob Animator")),
             ("Modeling/proxy", ("step:MODELING",), "status:DONE", ("Bob Animator",)),
             ("Rigging", ("step:RIGGING",), "status:TODO", ())])

    def test_project_tasks(self) -> None:
        found = self.entities.list_project_tasks(PROJECT, assignee="bob animator")
        self.assertEqual([(t.entity, t.name) for t in found],
                         [(ASSET, "Modeling"), (ASSET, "Modeling/proxy"), (SHOT, "Animation")])
        # The Previz task sits on a sequence: left out.
        self.assertEqual([t.name for t in self.entities.list_project_tasks(PROJECT, "ada")],
                         ["Modeling"])

    def test_series_episodes(self) -> None:
        ep1 = EntityRef("Series", "entity:episode", "EP01")
        names = [e.ref.name for e in self.entities.list_entities("Series", "entity:episode")]
        self.assertIn("EP01", names)
        self.assertIn("EP02", names)
        seq = self.entities.get_entity(EntityRef("Series", "entity:sequence", "SQ010", ep1))
        self.assertEqual(seq.ref.parent, ep1)

    def test_film_has_no_episodes(self) -> None:
        self.assertEqual(self.entities.list_entities(PROJECT, kind="entity:episode"), [])
        self.assertIsNone(self.entities.get_entity(SEQ).ref.parent)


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
            [(t.name, t.steps, t.order, t.status, t.assignees) for t in tasks],
            [("Modeling", ("step:MOD",), 1, "status:WIP", ("ada", "Bob Animator")),
             ("Modeling/proxy", ("step:MOD",), 1, "status:DONE", ("Bob Animator",)),
             ("Rigging", ("step:RIG",), 2, "status:TODO", ())])

    def test_project_tasks_one_read(self) -> None:
        found = self.entities.list_project_tasks(PROJECT, assignee="bob animator")
        self.assertEqual([(t.entity, t.name) for t in found],
                         [(ASSET, "Modeling"), (ASSET, "Modeling/proxy"), (SHOT, "Animation")])
        # t5 sits on a sequence: left out, as list_tasks leaves sequence tasks out.
        self.assertEqual([t.name for t in self.entities.list_project_tasks(PROJECT, "ADA")],
                         ["Modeling"])
        self.assertEqual([t.name for t in self.entities.list_project_tasks(
            PROJECT, kind="entity:shot")], ["Animation"])
        reads = [u for _, u in self.fake.calls if "/tasks" in u]
        self.assertEqual(reads, [f"{API}/data/tasks?project_id=p1&relations=true"])

    def test_shots_keep_their_sequence(self) -> None:
        # Two shots named SH010 in two sequences: the parent tells them apart.
        other = EntityRef(PROJECT, "entity:shot", "SH010",
                          EntityRef(PROJECT, "entity:sequence", "SQ020"))
        self.assertEqual(self.entities.get_entity(SHOT).id, "sh1")
        self.assertEqual(self.entities.get_entity(other).id, "sh3")
        names = [e.ref.name for e in self.entities.list_entities(PROJECT, parent=SEQ)]
        self.assertEqual(names, ["SH010", "SH020"])
        self.assertEqual([t.name for t in self.entities.list_tasks(SHOT)], ["Animation"])

    def test_no_episodes_in_a_film(self) -> None:
        # Demo has no episodes collection (404): sequences keep no parent.
        self.assertEqual(self.entities.list_entities(PROJECT, kind="entity:episode"), [])
        self.assertIsNone(self.entities.get_entity(SEQ).ref.parent)

    def test_series_episodes(self) -> None:
        ep1 = EntityRef("Series", "entity:episode", "EP01")
        ep2 = EntityRef("Series", "entity:episode", "EP02")
        sq1 = EntityRef("Series", "entity:sequence", "SQ010", ep1)
        sq2 = EntityRef("Series", "entity:sequence", "SQ010", ep2)
        self.assertEqual([e.ref for e in self.entities.list_entities("Series", kind="entity:episode")],
                         [ep1, ep2])
        self.assertEqual([e.ref for e in self.entities.list_entities("Series", parent=ep2)], [sq2])
        # Same sequence and shot names in two episodes: the parent chain tells them apart.
        self.assertEqual(self.entities.get_entity(sq1).id, "s31")
        self.assertEqual(self.entities.get_entity(sq2).id, "s32")
        shot = self.entities.get_entity(EntityRef("Series", "entity:shot", "sh010", sq2))
        self.assertEqual((shot.id, shot.ref.path()[0]), ("sh32", ep2))
        self.assertEqual([e.ref.parent for e in self.entities.list_entities(
            "Series", kind="entity:shot", parent=sq1)], [sq1])
        # Without its episode the sequence is not addressed; an episode name is not a parent.
        self.assertIsNone(self.entities.get_entity(EntityRef("Series", "entity:sequence", "SQ010")))
        self.assertIsNone(self.entities.get_entity(EntityRef(
            "Series", "entity:sequence", "SQ010", EntityRef("Series", "entity:asset", "EP01"))))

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


KITSU_ONLY = "KITSU_ONLY_PROJECT"
KITSU_SERIES = "KITSU_SERIES_PROJECT"


class KitsuRouteInjection(unittest.TestCase):
    """The /entities and /profile routes serve the Kitsu provider once injected,
    for a project that exists only in Kitsu (no FLUX folder)."""

    def setUp(self) -> None:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from providers import registry
        from routers import entities, profile

        # No FLUX project on disk: the routes check the project through the provider.
        payloads = dict(PAYLOADS)
        payloads["data/projects"] = [{"id": "p1", "name": KITSU_ONLY},
                                     {"id": "p3", "name": KITSU_SERIES}]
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
        app.dependency_overrides[registry.persons] = lambda: KitsuPersons(client)
        self.http = TestClient(app)

    def test_persons_route(self) -> None:
        resp = self.http.get(f"/entities/{KITSU_ONLY}/persons")
        self.assertEqual(resp.status_code, 200, resp.text)
        people = {p["key"]: p for p in resp.json()["persons"]}
        self.assertEqual(people["ada"]["display_name"], "Ada Rigger")
        self.assertEqual(people["Bob Animator"]["departments"], [])
        self.assertEqual(self.http.get("/entities/NOPE/persons").status_code, 404)

    def test_my_tasks_resolve_through_persons(self) -> None:
        # The ?assignee= value is resolved to a person key before filtering.
        base = f"/entities/{KITSU_ONLY}/tasks"
        direct = self.http.get(base, params={"assignee": "Bob Animator"}).json()
        self.assertTrue(direct["tasks"])
        self.assertEqual(direct["person"], "Bob Animator")
        ada = self.http.get(base, params={"assignee": "ADA"}).json()
        self.assertEqual(ada["person"], "ada")
        self.assertTrue(all("ada" in t["assignees"] for t in ada["tasks"]))
        nobody = self.http.get(base, params={"assignee": "carol"}).json()
        self.assertEqual((nobody["person"], nobody["tasks"]), (None, []))

    def test_entities_route(self) -> None:
        resp = self.http.get(f"/entities/{KITSU_ONLY}")
        self.assertEqual(resp.status_code, 200, resp.text)
        names = sorted(e["ref"]["name"] for e in resp.json()["entities"])
        self.assertIn("Utah", names)

    def test_profile_route(self) -> None:
        resp = self.http.get("/profile", params={"project": KITSU_ONLY})
        self.assertEqual(resp.status_code, 200, resp.text)
        keys = {e["key"] for e in resp.json()["entries"]}
        self.assertIn("step:ANIM", keys)
        self.assertIn("entity:episode", keys)

    def test_task_assignees_list(self) -> None:
        tasks = self.http.get(f"/entities/{KITSU_ONLY}/asset/Utah/tasks").json()["tasks"]
        self.assertEqual(tasks[0]["assignees"], ["ada", "Bob Animator"])
        self.assertNotIn("assignee", tasks[0])

    def test_series_parent_chain(self) -> None:
        base = f"/entities/{KITSU_SERIES}"
        shot = self.http.get(f"{base}/shot/SH010", params={"parent": "EP02/SQ010"})
        self.assertEqual(shot.status_code, 200, shot.text)
        self.assertEqual(shot.json()["id"], "sh32")
        self.assertEqual(shot.json()["ref"]["parent"]["parent"]["name"], "EP02")
        seqs = self.http.get(base, params={"kind": "sequence", "parent": "EP01"}).json()["entities"]
        self.assertEqual([e["id"] for e in seqs], ["s31"])
        shots = self.http.get(base, params={"kind": "shot", "parent": "EP01/SQ010"}).json()["entities"]
        self.assertEqual([e["id"] for e in shots], ["sh31"])
        # The sequence of an episode is not found without its episode.
        self.assertEqual(self.http.get(f"{base}/sequence/SQ010").status_code, 404)
        self.assertEqual(self.http.get(f"{base}/sequence/SQ010",
                                       params={"parent": "EP01"}).json()["id"], "s31")
        for bad in ("EP01/SQ010/X", "EP01//SQ010"):
            self.assertEqual(self.http.get(f"{base}/shot/SH010", params={"parent": bad}).status_code,
                             400, bad)
        self.assertEqual(self.http.get(f"{base}/asset/Utah", params={"parent": "EP01"}).status_code, 400)

    def test_unknown_project_404(self) -> None:
        self.assertEqual(self.http.get("/entities/NOPE").status_code, 404)
        self.assertEqual(self.http.get("/profile", params={"project": "NOPE"}).status_code, 404)



class KitsuRouteFailures(unittest.TestCase):
    """A Kitsu that cannot be reached, or refuses the token, is a 503 with a clear
    message on the contract routes (registry.ProviderRoute), not a 500."""

    def _http(self, transport):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from providers import registry
        from routers import entities, profile

        client = KitsuClient("http://kitsu.test", token="tok", transport=transport)
        app = FastAPI()
        app.include_router(entities.router, prefix="/entities")
        app.include_router(profile.router, prefix="/profile")
        app.dependency_overrides[registry.entities] = lambda: KitsuEntities(client)
        app.dependency_overrides[registry.profile] = lambda: KitsuProfile(client)
        return TestClient(app, raise_server_exceptions=False)

    @staticmethod
    def _unreachable(method, url, headers, body):
        raise KitsuError(f"Kitsu unreachable: {url}: [WinError 10061] connection refused")

    def _assert_503(self, resp, needle: str) -> None:
        self.assertEqual(resp.status_code, 503, resp.text)
        body = resp.json()
        self.assertEqual(body["provider"], "kitsu")
        self.assertIn("Kitsu indisponible", body["detail"])
        self.assertIn(needle, body["detail"])

    def test_unreachable_entities(self) -> None:
        resp = self._http(self._unreachable).get(f"/entities/{PROJECT}")
        self._assert_503(resp, f"pour le projet {PROJECT}")
        self.assertIn("unreachable", resp.json()["detail"])

    def test_unreachable_tasks(self) -> None:
        resp = self._http(self._unreachable).get(f"/entities/{PROJECT}/asset/Utah/tasks")
        self._assert_503(resp, PROJECT)

    def test_unreachable_profile(self) -> None:
        resp = self._http(self._unreachable).get("/profile", params={"project": PROJECT})
        self._assert_503(resp, f"pour le projet {PROJECT}")

    def test_token_refused(self) -> None:
        refused = FakeZou(token="another")  # every GET with "tok" is a 401
        resp = self._http(refused).get(f"/entities/{PROJECT}")
        self._assert_503(resp, "HTTP 401")
        self.assertNotIn("Bearer", resp.json()["detail"])

    def test_http_errors_kept(self) -> None:
        # A 404 from the route itself is unchanged by the route class.
        resp = self._http(FakeZou()).get(f"/entities/{PROJECT}/asset/Nope")
        self.assertEqual(resp.status_code, 404, resp.text)


if __name__ == "__main__":
    unittest.main()
