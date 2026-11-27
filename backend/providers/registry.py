# Provider registry: which implementation serves each flux_contracts interface (ADR 0096).
#
# Milestone 1 decision (2026-11-27): a code default, no pipe.yaml yet. Every contract
# is served by the native provider; the manifest that picks another one (Kitsu...) comes
# in milestone 2, once a second provider exists. Routes take a provider through the
# FastAPI dependencies below, so tests (and later the manifest) swap it without touching
# the routes: ``app.dependency_overrides[registry.entities] = lambda: fake``.

from __future__ import annotations

# providers first: it puts the flux_contracts brick on sys.path in dev.
from providers.native import NativeEntities, NativeLocations, NativeProfile

from flux_contracts import Entities, Locations, ProfileProvider  # noqa: E402,I001

_ENTITIES: Entities = NativeEntities()
_LOCATIONS: Locations = NativeLocations()
_PROFILE: ProfileProvider = NativeProfile()


def entities() -> Entities:
    """Entities provider (FastAPI dependency)."""
    return _ENTITIES


def locations() -> Locations:
    """Locations provider (FastAPI dependency)."""
    return _LOCATIONS


def profile() -> ProfileProvider:
    """Profile provider (FastAPI dependency)."""
    return _PROFILE
