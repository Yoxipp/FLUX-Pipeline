# GET /entities: read side of the Entities contract (bricks milestone 1, step 6, ADR 0096).
#
# Served by the provider the registry injects (native today). The existing asset browser
# routes (/production, /usd/*, /files/.../browse) stay as they are: they read tokens.json
# and the disk, which the contracts do not model. Bricks and the Kitsu adapter read here.
#
#   GET /entities/{project}?kind=&parent=            list (kind: asset|sequence|shot)
#   GET /entities/{project}/{kind}/{name}?parent=    one entity, 404 when absent
#   GET /entities/{project}/{kind}/{name}/tasks      its tasks (a shot: own + inherited)
# A shot is addressed with ?parent=<sequence name>.

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from providers import registry, wire
from utils.project_utils import project_exists

from flux_contracts import Entities  # noqa: E402,I001

router = APIRouter()


def _check_project(project: str) -> None:
    if not project_exists(project):
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {project}")


def _ref(project: str, kind: str, name: str, parent: str | None):
    _check_project(project)
    try:
        return wire.ref_of(project, kind, name, parent)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{project}")
def list_entities(
    project: str, kind: str | None = None, parent: str | None = None,
    provider: Entities = Depends(registry.entities),
) -> dict:
    """Entities of *project*, filtered by *kind* and/or *parent* (a sequence name)."""
    _check_project(project)
    try:
        key = wire.kind_key(kind) if kind else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    parent_ref = wire.ref_of(project, "sequence", parent) if parent else None
    found = provider.list_entities(project, key, parent_ref)
    return {"project": project, "kind": key, "entities": [wire.entity_json(e) for e in found]}


@router.get("/{project}/{kind}/{name}")
def get_entity(
    project: str, kind: str, name: str, parent: str | None = None,
    provider: Entities = Depends(registry.entities),
) -> dict:
    ref = _ref(project, kind, name, parent)
    entity = provider.get_entity(ref)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"Entite introuvable : {name}")
    return wire.entity_json(entity)


@router.get("/{project}/{kind}/{name}/tasks")
def list_tasks(
    project: str, kind: str, name: str, parent: str | None = None,
    provider: Entities = Depends(registry.entities),
) -> dict:
    ref = _ref(project, kind, name, parent)
    if provider.get_entity(ref) is None:
        raise HTTPException(status_code=404, detail=f"Entite introuvable : {name}")
    return {"entity": wire.ref_json(ref), "tasks": [wire.task_json(t) for t in provider.list_tasks(ref)]}

