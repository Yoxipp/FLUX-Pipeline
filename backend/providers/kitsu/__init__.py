# Kitsu provider (ADR 0096, bricks milestone 1 step 7): Entities + Profile over the Zou
# REST API, read only. Locations stay native (Kitsu does not own FLUX publish paths).
# Imports nothing from FLUX besides flux_contracts, so it can move to bricks/ later.
# Not wired in providers/registry.py: picking it comes with pipe.yaml (milestone 2).

from __future__ import annotations

# The parent package `providers` is imported first and puts flux_contracts on sys.path.
from .client import KitsuClient, KitsuError
from .entities import KitsuEntities
from .profile import KitsuProfile
from .vocab import KitsuVocab

__all__ = ["KitsuClient", "KitsuEntities", "KitsuError", "KitsuProfile", "KitsuVocab"]
