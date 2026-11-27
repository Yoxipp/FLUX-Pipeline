# Bricks milestone 1, step 4: GET /profile serves the native Profile.

from __future__ import annotations

import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.bricks_baseline._fixture import PROJECT, BaselineProject


class ProfileRoute(unittest.TestCase):
    def setUp(self) -> None:
        self.env = BaselineProject()
        self.env.start()
        self.addCleanup(self.env.stop)
        from routers import profile

        app = FastAPI()
        app.include_router(profile.router, prefix="/profile")  # same prefix as main.py
        self.client = TestClient(app)

    def _entries(self, **params) -> dict:
        res = self.client.get("/profile", params=params)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        return body, {e["key"]: e for e in body["entries"]}

    def test_global_profile(self) -> None:
        body, by_key = self._entries()
        self.assertIsNone(body["project"])
        self.assertEqual(by_key["class:CHAR"], {
            "key": "class:CHAR", "domain": "class", "value": "CHAR", "label": "Chara",
            "plural": "Chara", "icon": "", "color": "var(--prod-chara)", "order": 0})
        self.assertEqual(by_key["status:WIP"]["label"], "En cours")
        for kind in ("asset", "sequence", "shot"):
            self.assertIn(f"entity:{kind}", by_key)

    def test_entries_sorted_by_domain_then_order(self) -> None:
        body, _ = self._entries()
        keys = [(e["domain"], e["order"], e["key"]) for e in body["entries"]]
        self.assertEqual(keys, sorted(keys))
        classes = [e["value"] for e in body["entries"] if e["domain"] == "class"]
        self.assertEqual(classes[:3], ["CHAR", "ENV", "PROPS"])

    def test_plural_falls_back_to_label(self) -> None:
        _, by_key = self._entries()
        self.assertEqual(by_key["step:GEO"]["plural"], "Modeling")

    def test_project_profile_adds_project_tokens(self) -> None:
        from features.folder_manager import tokens as tok

        tok.add_token(self.env.project, "CLASS", "VEHICLE", "assets/vehicles")
        body, by_key = self._entries(project=PROJECT)
        self.assertEqual(body["project"], PROJECT)
        self.assertEqual(by_key["class:VEHICLE"]["label"], "VEHICLE")
        _, global_keys = self._entries()
        self.assertNotIn("class:VEHICLE", global_keys)

    def test_unknown_project(self) -> None:
        res = self.client.get("/profile", params={"project": "NOPE"})
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
