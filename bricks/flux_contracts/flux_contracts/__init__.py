"""FLUX contracts: interfaces only, no business logic, no I/O (ADR on FLUX bricks)."""

from .entities import Entities, Entity, EntityRef, Project, Task, assignee_matches
from .keys import KEY_SEPARATOR, make_key, split_key
from .locations import LAST, Location, Locations, Traits, Version
from .profile import Profile, ProfileEntry, ProfileProvider

__version__ = "0.1.0"

__all__ = [
    "KEY_SEPARATOR",
    "LAST",
    "Entities",
    "Entity",
    "EntityRef",
    "Location",
    "Locations",
    "Profile",
    "ProfileEntry",
    "ProfileProvider",
    "Project",
    "Task",
    "Traits",
    "Version",
    "assignee_matches",
    "make_key",
    "split_key",
]
