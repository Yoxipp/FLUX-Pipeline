# Seed a LOCAL Kitsu (the flux-kitsu Docker container of INSTALL_DEV.bat) with the same
# demo data as zou_demo.json, then record every GET the Kitsu provider makes into
# zou_live.json. test_kitsu_provider.py replays that recording through the same contract
# suites, so the provider is checked against real Zou payloads, not only hand-written ones.
#
# Usage (never against a production Kitsu: it creates projects, people and tasks):
#   set FLUX_KITSU_EMAIL=<admin email of the container>
#   set FLUX_KITSU_PASSWORD=<its password>
#   py -3.13 backend/tests/providers_kitsu/record_live_zou.py [http://localhost:8080]
# Idempotent: rows that already exist (same name) are reused.

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # backend/

import providers  # noqa: E402,F401  (flux_contracts on sys.path)
from flux_contracts import EntityRef  # noqa: E402
from providers.kitsu import KitsuClient, KitsuEntities, KitsuPersons, KitsuProfile  # noqa: E402
from providers.kitsu.client import KitsuError, urllib_transport  # noqa: E402

OUT = HERE / "zou_live.json"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")


class Zou:
    """Writes for the seed (POST/PUT), on top of the provider's own read client."""

    def __init__(self, url: str, email: str, password: str) -> None:
        self.reads = KitsuClient(url, email=email, password=password, ttl=0)
        self.api = self.reads.api

    def send(self, method: str, path: str, body: Any) -> Any:
        req = urllib.request.Request(f"{self.api}/{path}", method=method,
                                     data=json.dumps(body).encode("utf-8"),
                                     headers=self.reads._auth_headers())
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raise KitsuError(f"Kitsu {method} {path} failed (HTTP {exc.code}): "
                             f"{exc.read()[:300].decode('utf-8', 'replace')}") from exc

    def rows(self, path: str) -> list[dict]:
        return self.reads.get_list(path)

    def find(self, path: str, **match: Any) -> dict | None:
        return next((r for r in self.rows(path)
                     if all(r.get(k) == v for k, v in match.items())), None)

    def ensure(self, list_path: str, create_path: str, body: dict, **match: Any) -> dict:
        return self.find(list_path, **match) or self.send("POST", create_path, body)


def seed(z: Zou) -> None:
    ada = z.ensure("data/persons", "data/persons",
                   {"first_name": "Ada", "last_name": "Rigger", "email": "ada@example.com",
                    "desktop_login": "ada"}, email="ada@example.com")
    bob = z.ensure("data/persons", "data/persons",
                   {"first_name": "Bob", "last_name": "Animator", "email": "bob@example.com"},
                   email="bob@example.com")
    # Zou checks task type vs entity type; the default types have none for sequences.
    z.ensure("data/task-types", "data/task-types",
             {"name": "Previz", "for_entity": "Sequence", "priority": 1},
             name="Previz", for_entity="Sequence")
    ttype = {t["name"]: t for t in z.rows("data/task-types")
             if t.get("for_entity") in ("Asset", "Shot", "Sequence")}
    status = {s["short_name"]: s for s in z.rows("data/task-status")}
    atype = {t["name"]: t for t in z.rows("data/asset-types")}

    demo = z.ensure("data/projects", "data/projects",
                    {"name": "Demo", "production_type": "short"}, name="Demo")
    z.ensure("data/projects", "data/projects", {"name": "Other"}, name="Other")
    pid = demo["id"]
    utah = z.ensure(f"data/projects/{pid}/assets",
                    f"data/projects/{pid}/asset-types/{atype['Character']['id']}/assets/new",
                    {"name": "Utah", "description": "teapot hero"}, name="Utah")
    z.ensure(f"data/projects/{pid}/assets",
             f"data/projects/{pid}/asset-types/{atype['Prop']['id']}/assets/new",
             {"name": "Chair", "description": ""}, name="Chair")
    sq10 = z.ensure(f"data/projects/{pid}/sequences", f"data/projects/{pid}/sequences",
                    {"name": "SQ010"}, name="SQ010")
    sq20 = z.ensure(f"data/projects/{pid}/sequences", f"data/projects/{pid}/sequences",
                    {"name": "SQ020"}, name="SQ020")
    shots = {}
    for seq, name, frames in ((sq10, "SH010", 48), (sq10, "SH020", 24), (sq20, "SH010", 12)):
        shots[(seq["name"], name)] = z.ensure(
            f"data/projects/{pid}/shots", f"data/projects/{pid}/shots",
            {"name": name, "sequence_id": seq["id"], "nb_frames": frames},
            name=name, parent_id=seq["id"])
    sh1 = shots[("SQ010", "SH010")]

    for entity, ttname, sname, name, people in (
            (utah, "Rigging", "todo", "main", []),
            (utah, "Modeling", "wip", "main", [ada, bob]),
            (utah, "Modeling", "done", "proxy", [bob]),
            (sh1, "Animation", "wip", "main", [bob]),
            (sq10, "Previz", "todo", "main", [ada])):
        tt = ttype[ttname]
        task = z.find(f"data/tasks?project_id={pid}", entity_id=entity["id"],
                      task_type_id=tt["id"], name=name)
        if task is None:
            task = z.send("POST", "data/tasks", {
                "project_id": pid, "entity_id": entity["id"], "task_type_id": tt["id"],
                "task_status_id": status[sname]["id"], "name": name})
        for person in people:
            if person["id"] not in (task.get("assignees") or []):
                z.send("PUT", f"actions/persons/{person['id']}/assign",
                       {"task_ids": [task["id"]]})

    series = z.ensure("data/projects", "data/projects",
                      {"name": "Series", "production_type": "tvshow"}, name="Series")
    sid = series["id"]
    for ep_name, frames in (("EP01", 10), ("EP02", 20)):
        ep = z.ensure(f"data/projects/{sid}/episodes", f"data/projects/{sid}/episodes",
                      {"name": ep_name}, name=ep_name)
        seq = z.ensure(f"data/projects/{sid}/sequences", f"data/projects/{sid}/sequences",
                       {"name": "SQ010", "episode_id": ep["id"]},
                       name="SQ010", parent_id=ep["id"])
        z.ensure(f"data/projects/{sid}/shots", f"data/projects/{sid}/shots",
                 {"name": "SH010", "sequence_id": seq["id"], "nb_frames": frames},
                 name="SH010", parent_id=seq["id"])


def record(url: str, email: str, password: str) -> dict[str, Any]:
    """Every GET the provider makes for the demo reads, keyed by path (as zou_demo.json)."""
    seen: dict[str, Any] = {}

    def transport(method, full_url, headers, body):
        status, data = urllib_transport(method, full_url, headers, body)
        if method == "GET":
            path = full_url.split("/api/", 1)[1]
            seen[path] = data if 200 <= status < 300 else None
        return status, data

    client = KitsuClient(url, email=email, password=password, transport=transport, ttl=0)
    entities, profile = KitsuEntities(client), KitsuProfile(client)
    seq = EntityRef("Demo", "entity:sequence", "SQ010")
    entities.list_projects()
    for kind in ("entity:asset", "entity:sequence", "entity:shot"):
        entities.list_entities("Demo", kind)
    entities.list_tasks(EntityRef("Demo", "entity:asset", "Utah"))
    entities.list_tasks(EntityRef("Demo", "entity:asset", "Chair"))
    entities.list_tasks(EntityRef("Demo", "entity:shot", "SH010", seq))
    entities.list_project_tasks("Demo")
    entities.list_entities("Series", "entity:episode")
    entities.list_entities("Series", "entity:sequence")
    entities.list_entities("Series", "entity:shot")
    profile.get_profile("Demo")
    KitsuPersons(client).list_persons("Demo")
    return {k: v for k, v in seen.items() if v is not None}


def main(argv: list[str]) -> int:
    url = argv[1] if len(argv) > 1 else "http://localhost:8080"
    if not any(f"//{h}" in url for h in LOCAL_HOSTS):
        print(f"refused: {url} is not a local Kitsu (the seed writes demo data)")
        return 2
    email, password = os.environ.get("FLUX_KITSU_EMAIL"), os.environ.get("FLUX_KITSU_PASSWORD")
    if not (email and password):
        print("set FLUX_KITSU_EMAIL and FLUX_KITSU_PASSWORD (the container's admin login)")
        return 2
    seed(Zou(url, email, password))
    payloads = record(url, email, password)
    OUT.write_text(json.dumps({"_comment": (
        "Recorded from a local Kitsu (cgwire/cgwire Docker image) by record_live_zou.py. "
        "Ids are the container's own UUIDs.")} | payloads, indent=1) + "\n", encoding="utf-8")
    print(f"recorded {len(payloads)} paths -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
