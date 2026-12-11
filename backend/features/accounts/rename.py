# rename.py - rename an artist: USER/<old> folder, alias recorded, this machine follows.

from __future__ import annotations

from core import config, paths
from core.logger import get_logger
from features.accounts import aliases, local_identity
from utils import user_utils

log = get_logger(__name__)


def rename_user(old: str, new: str) -> tuple[bool, str]:
    """Rename artist *old* -> *new* (renames FLUX_ROOT/USER/<old>).

    Names are stored FULL UPPERCASE. If *old* is the active user, the active
    user follows the rename. Returns (ok, message).
    """
    old = (old or "").strip().upper()
    new = (new or "").strip().upper()
    if not new:
        return False, "Le nom ne peut pas être vide."
    if new == old:
        return False, "Le nouveau nom est identique."
    if not user_utils.is_valid_user_name(new):
        return False, f"Nom invalide : {new}"
    if not user_utils.user_exists(old):
        return False, f"Artiste introuvable : {old}"
    if user_utils.user_exists(new):
        return False, f"Un artiste nommé {new} existe déjà."
    if not aliases.can_take_name(old, new):
        return False, f"{new} a appartenu à un autre artiste, son historique le suit."
    try:
        paths.get_user_dir(old).rename(paths.get_user_dir(new))
    except OSError as exc:
        log.error("rename_user %s -> %s failed: %s", old, new, exc)
        return False, f"Échec du renommage : {exc}"
    try:
        # Chat, mentions, activity, calendar keep the old name: readers resolve it.
        aliases.record_rename(old, new)
    except (OSError, RuntimeError) as exc:
        log.error("rename_user %s -> %s: alias not recorded: %s", old, new, exc)
    if config.get_current_user() == old:
        config.set_current_user(new)
        config.set("username", new)
        # Frozen: config.json (bootstrap) is a separate file from the prefs.
        paths.set_config_username(new)
    local_identity.follow_user_rename(old, new)
    log.info("Renamed artist '%s' -> '%s'", old, new)
    return True, f"{old} renommé en {new}"
