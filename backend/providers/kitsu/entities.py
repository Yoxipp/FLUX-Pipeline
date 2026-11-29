# Kitsu Entities provider: the flux_contracts Entities view of a Zou project. Read only.
#
# Mapping (bricks milestone 1, step 7):
#   project            -> Project(name = Kitsu project name)
#   asset              -> EntityRef("entity:asset", name), type = class key of its asset type
#   sequence           -> EntityRef("entity:sequence", name); episodes are not modelled
#                         (the contract has no episode kind), a sequence has no parent
#   shot               -> EntityRef("entity:shot", name, parent=<sequence>), via parent_id
#   task               -> Task(name = task type name [+ "/" + task name unless "main"],
#                         steps = (step key of its type,), status key, order = type priority)
# Assignees: Kitsu has a list, the contract one ``assignee`` -> first person's
# desktop_login (else full name), the whole list in attributes["assignees"].
# Names are matched case-insensitively, like the native provider.

from __future__ import annotations

from flux_contracts import Entity, EntityRef, Project, Task, make_key

from .client import KitsuClient
from .vocab import KitsuVocab

ASSET = make_key("entity", "asset")
SEQUENCE = make_key("entity", "sequence")
SHOT = make_key("entity", "shot")

_MAIN_TASK_NAMES = ("", "main")


def _by_id(rows: list[dict]) -> dict[str, dict]:
    return {str(r["id"]): r for r in rows if r.get("id")}


def _same(a: object, b: str) -> bool:
    return str(a or "").casefold() == b.casefold()


def _person_name(person: dict) -> str:
    login = str(person.get("desktop_login") or "").strip()
    if login:
        return login
    full = " ".join(str(person.get(k) or "").strip() for k in ("first_name", "last_name"))
    return full.strip() or str(person.get("id"))


class KitsuEntities:
    """Entities over the Zou REST API (one cached GET per collection, see KitsuClient)."""

    def __init__(self, client: KitsuClient, vocab: KitsuVocab | None = None) -> None:
        self.client = client
        self.vocab = vocab or KitsuVocab()

    # ── contract ──────────────────────────────────────────────────────────────

    def list_projects(self) -> list[Project]:
        return [Project(name=p["name"], label=p["name"])
                for p in self.client.get_list("data/projects") if p.get("name")]

    def list_entities(
        self, project: str, kind: str | None = None, parent: EntityRef | None = None
    ) -> list[Entity]:
        pid = self._project_id(project)
        if pid is None:
            return []
        found: list[Entity] = []
        if kind in (None, ASSET) and parent is None:
            found += [self._asset(project, a) for a in self._assets(pid)]
        if kind in (None, SEQUENCE) and parent is None:
            found += [self._sequence(project, s) for s in self._sequences(pid)]
        if kind in (None, SHOT):
            seqs = _by_id(self._sequences(pid))
            for shot in self._shots(pid):
                seq = seqs.get(str(shot.get("parent_id") or shot.get("sequence_id") or ""))
                if seq is None:
                    continue
                entity = self._shot(project, shot, seq)
                if parent is None or entity.ref.parent == parent:
                    found.append(entity)
        return found

    def get_entity(self, ref: EntityRef) -> Entity | None:
        raw = self._find(ref)
        if raw is None:
            return None
        if ref.kind == ASSET:
            return self._asset(ref.project, raw)
        if ref.kind == SEQUENCE:
            return self._sequence(ref.project, raw)
        return self._shot(ref.project, raw, self._find(ref.parent))

    def list_tasks(self, ref: EntityRef) -> list[Task]:
        raw = self._find(ref)
        if raw is None:
            return []
        collection = "assets" if ref.kind == ASSET else "shots" if ref.kind == SHOT else None
        if collection is None:
            # Sequence tasks exist in Kitsu but have no stable read path in the fetched
            # gazu source; left empty until checked against a live Zou.
            return []
        types = _by_id(self.client.get_list("data/task-types"))
        statuses = _by_id(self.client.get_list("data/task-status"))
        persons = _by_id(self.client.get_list("data/persons"))
        tasks = [self._task(ref, t, types, statuses, persons)
                 for t in self.client.get_list(f"data/{collection}/{raw['id']}/tasks")]
        tasks = [t for t in tasks if t is not None]
        return sorted(tasks, key=lambda t: (t.order, t.name))

    # ── Kitsu reads ───────────────────────────────────────────────────────────

    def _project_id(self, project: str) -> str | None:
        row = next((p for p in self.client.get_list("data/projects")
                    if _same(p.get("name"), project)), None)
        return str(row["id"]) if row and row.get("id") else None

    def _assets(self, pid: str) -> list[dict]:
        return [a for a in self.client.get_list(f"data/projects/{pid}/assets") if a.get("name")]

    def _sequences(self, pid: str) -> list[dict]:
        return [s for s in self.client.get_list(f"data/projects/{pid}/sequences")
                if s.get("name")]

    def _shots(self, pid: str) -> list[dict]:
        return [s for s in self.client.get_list(f"data/projects/{pid}/shots") if s.get("name")]

    def _find(self, ref: EntityRef | None) -> dict | None:
        if ref is None:
            return None
        pid = self._project_id(ref.project)
        if pid is None:
            return None
        if ref.kind == ASSET:
            return next((a for a in self._assets(pid) if _same(a["name"], ref.name)), None)
        if ref.kind == SEQUENCE:
            return next((s for s in self._sequences(pid) if _same(s["name"], ref.name)), None)
        if ref.kind == SHOT:
            seq = self._find(ref.parent)
            if seq is None:
                return None
            return next((s for s in self._shots(pid)
                         if str(s.get("parent_id") or s.get("sequence_id")) == str(seq["id"])
                         and _same(s["name"], ref.name)), None)
        return None

    # ── builders ──────────────────────────────────────────────────────────────

    def _asset(self, project: str, raw: dict) -> Entity:
        types = _by_id(self.client.get_list("data/asset-types"))
        asset_type = types.get(str(raw.get("entity_type_id") or ""))
        return Entity(
            ref=EntityRef(project, ASSET, raw["name"]),
            id=str(raw.get("id") or ""),
            type=self.vocab.key("class", asset_type) if asset_type else None,
            attributes={"description": raw.get("description") or "",
                        "data": raw.get("data") or {}},
        )

    @staticmethod
    def _sequence(project: str, raw: dict) -> Entity:
        return Entity(
            ref=EntityRef(project, SEQUENCE, raw["name"]),
            id=str(raw.get("id") or ""),
            attributes={"description": raw.get("description") or "",
                        "episode_id": raw.get("parent_id")},
        )

    @staticmethod
    def _shot(project: str, raw: dict, seq: dict | None) -> Entity:
        parent = EntityRef(project, SEQUENCE, seq["name"]) if seq else None
        return Entity(
            ref=EntityRef(project, SHOT, raw["name"], parent),
            id=str(raw.get("id") or ""),
            attributes={"description": raw.get("description") or "",
                        "nb_frames": raw.get("nb_frames"), "data": raw.get("data") or {}},
        )

    def _task(self, ref: EntityRef, raw: dict, types: dict, statuses: dict,
              persons: dict) -> Task | None:
        task_type = types.get(str(raw.get("task_type_id") or ""))
        if task_type is None:
            return None
        step = self.vocab.key("step", task_type)
        status_row = statuses.get(str(raw.get("task_status_id") or ""))
        status = self.vocab.key("status", status_row) if status_row else None
        own = str(raw.get("name") or "").strip()
        name = str(task_type.get("name") or step)
        if own.casefold() not in _MAIN_TASK_NAMES:
            name = f"{name}/{own}"
        assignees = tuple(_person_name(persons[str(p)]) if str(p) in persons else str(p)
                          for p in raw.get("assignees") or [])
        return Task(
            entity=ref,
            name=name,
            steps=(step,) if step else (),
            id=str(raw.get("id") or ""),
            order=int(task_type.get("priority") or 0),
            status=status,
            assignee=assignees[0] if assignees else None,
            attributes={"assignees": assignees},
        )
