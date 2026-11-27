# JSON shapes of the flux_contracts values, shared by the contract routes.
#
# Pure functions, no I/O. Kinds in URLs are bare (``asset``, ``sequence``, ``shot``);
# payloads carry full keys (``entity:asset``, ``class:CHAR``, ``step:GEO``).

from __future__ import annotations

# providers first: it puts the flux_contracts brick on sys.path in dev.
import providers  # noqa: F401

from flux_contracts import Entity, EntityRef, Location, Task, Version, make_key  # noqa: E402,I001

ENTITY_KINDS = ("asset", "sequence", "shot")


def kind_key(kind: str) -> str:
    """``asset`` or ``entity:asset`` -> ``entity:asset``; ValueError on an unknown kind."""
    value = kind.split(":", 1)[1] if kind.startswith("entity:") else kind
    if value not in ENTITY_KINDS:
        raise ValueError(f"unknown entity kind: {kind!r} (expected one of {', '.join(ENTITY_KINDS)})")
    return make_key("entity", value)


def ref_of(project: str, kind: str, name: str, parent: str | None = None) -> EntityRef:
    """Ref from URL parts. A shot needs *parent*, the name of its sequence."""
    key = kind_key(kind)
    if key == make_key("entity", "shot"):
        if not parent:
            raise ValueError("a shot needs its sequence: ?parent=<sequence>")
        return EntityRef(project, key, name, EntityRef(project, make_key("entity", "sequence"), parent))
    return EntityRef(project, key, name)


def ref_json(ref: EntityRef | None) -> dict | None:
    if ref is None:
        return None
    return {"project": ref.project, "kind": ref.kind, "name": ref.name, "parent": ref_json(ref.parent)}


def entity_json(entity: Entity) -> dict:
    return {"ref": ref_json(entity.ref), "id": entity.id, "type": entity.type,
            "attributes": dict(entity.attributes)}


def task_json(task: Task) -> dict:
    return {"entity": ref_json(task.entity), "name": task.name, "steps": list(task.steps),
            "id": task.id, "order": task.order, "status": task.status, "assignee": task.assignee,
            "attributes": dict(task.attributes)}


def version_json(version: Version, padding: int = 3) -> dict:
    return {"number": version.number, "label": version.label(padding)}


def location_json(location: Location, padding: int = 3) -> dict:
    return {"ref": ref_json(location.ref), "traits": dict(location.traits.values),
            "path": location.path, "version": version_json(location.version, padding)}
