# Kitsu Persons provider: the Zou persons as flux_contracts Persons. Read only.
#
# key         = desktop_login, else first + last name: the same name KitsuEntities writes in
#               Task.assignees (entities._person_name), so a key matches the task assignees
# full_name   = Zou full_name, else first + last name
# departments = labels of the person's ``departments`` ids (data/departments). UNVERIFIED:
#               plain data/persons rows recorded on 2026-11-30 carry no ``departments`` field,
#               so departments stay empty until a live Zou shows where they are listed.
# Persons are studio-wide in Zou (project.team is often empty): every known project lists
# every non-bot person; unknown project = []. Two persons with the same key: first one kept.

from __future__ import annotations

from flux_contracts import Person

from .client import KitsuClient
from .entities import _by_id, _person_name, _same


class KitsuPersons:
    def __init__(self, client: KitsuClient) -> None:
        self.client = client

    def list_persons(self, project: str) -> list[Person]:
        if not any(_same(p.get("name"), project) for p in self.client.get_list("data/projects")):
            return []
        rows = [r for r in self.client.get_list("data/persons") if r.get("id") and not r.get("is_bot")]
        departments = (_by_id(self.client.get_list("data/departments"))
                       if any(r.get("departments") for r in rows) else {})
        people: list[Person] = []
        seen: set[str] = set()
        for row in rows:
            key = _person_name(row)
            if key.casefold() in seen:
                continue
            seen.add(key.casefold())
            full = str(row.get("full_name") or "").strip() or " ".join(
                str(row.get(k) or "").strip() for k in ("first_name", "last_name")).strip()
            labels = tuple(str(departments[str(d)].get("name") or "").strip()
                           for d in row.get("departments") or [] if str(d) in departments)
            people.append(Person(key=key, full_name=full, email=str(row.get("email") or "").strip(),
                                 departments=tuple(x for x in labels if x), id=str(row["id"])))
        return people
