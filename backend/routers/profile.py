# GET /profile: display data of the FLUX keys (bricks milestone 1, step 4, ADR 0096).
#
# Served by the ProfileProvider the registry injects (native today). The front reads labels, colors and order from
# here instead of its hardcoded maps (step 5). Read only.

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

# providers first: it puts the flux_contracts brick on sys.path in dev.
from providers import registry
from utils.project_utils import project_exists

from flux_contracts import ProfileProvider, split_key  # noqa: E402,I001

router = APIRouter()


@router.get("")
def get_profile(
    project: str | None = None, provider: ProfileProvider = Depends(registry.profile),
) -> dict:
    """Global profile, or merged with *project*'s tokens. Entries sorted by domain,
    then order, then key; each carries its split ``domain`` / ``value``."""
    if project and not project_exists(project):
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {project}")
    profile = provider.get_profile(project or None)
    entries = []
    for entry in profile.entries.values():
        domain, value = split_key(entry.key)
        entries.append({
            "key": entry.key, "domain": domain, "value": value, "label": entry.label,
            "plural": entry.plural or entry.label, "icon": entry.icon, "color": entry.color,
            "order": entry.order,
        })
    entries.sort(key=lambda e: (e["domain"], e["order"], e["key"]))
    return {"project": project or None, "entries": entries}
