# dcc/api.py — the one door from features/ to the DCC drivers (bricks step 5, ADR 0096).
#
# Features never import dcc.<soft>.* themselves (import-linter contract
# features-reach-dcc-through-api). Every driver is resolved at call time, by name:
#   * a broken or missing driver only fails the call that needs it, not the feature import;
#   * tests that patch dcc.<soft>.<module>.<name> still hit the patched object.
# Private helpers of the drivers are crossed here, inside the dcc package, never from outside.
# The USD block (features.usd_assembler) is quarantined and keeps its own dcc.texture_publish
# import until the USD rewrite.

from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType
from typing import Any


# ── autostart / bridge install, per DCC key (config dcc_paths keys) ───────────

def autostart(dcc_key: str) -> ModuleType:
    """dcc.<dcc_key>.autostart: install / uninstall / is_installed / get_startup_file of a DCC."""
    return importlib.import_module(f"dcc.{dcc_key}.autostart")


def startup_files(dcc_key: str) -> list[Path]:
    """Shared startup scripts of a DCC that may hold a FLUX block (maya, nuke, mari; else [])."""
    mod = autostart(dcc_key)
    if dcc_key == "maya":
        app_dir = mod._get_maya_app_dir()
        return list(mod._discover_startup_files(app_dir)) if app_dir is not None else []
    if dcc_key == "nuke":
        return [mod._nuke_home() / "init.py", mod._nuke_home() / "menu.py"]
    if dcc_key == "mari":
        return [d / mod._INIT_NAME for d in mod._scripts_dirs()]
    return []


def zbrush_data_dirs() -> list[Path]:
    """The ZBrush data folders found on this machine (one per installed version)."""
    return autostart("zbrush")._find_zbrush_data_dirs()


def marvelous_pylib_dir() -> Path:
    return autostart("marvelous").pylib_dir()


def unreal_engine_association(exe: str) -> Any:
    return autostart("unreal").engine_association(exe)


# ── Houdini ───────────────────────────────────────────────────────────────────

def houdini_client() -> Any:
    """The shared client of the live Houdini session (run / is_connected)."""
    return importlib.import_module("dcc.houdini.client").houdini_client


def houdini_session(port: int) -> Any:
    """A client bound to one Houdini port."""
    return importlib.import_module("dcc.houdini.client").HoudiniClient(port=port)


def houdini_hda_builder(module: str, func: str) -> Any:
    """dcc.houdini.hda.<module>.<func>, e.g. ("flux_render_hda", "build_hda")."""
    return getattr(importlib.import_module(f"dcc.houdini.hda.{module}"), func)


def houdini_hda_build_code(module: str, hda_path: str) -> str:
    """The hython script that builds the HDA of dcc.houdini.hda.<module> at hda_path."""
    return importlib.import_module(f"dcc.houdini.hda.{module}")._build_code(hda_path)


def houdini_hda_module_functions(module: str) -> str:
    """The PythonModule source of dcc.houdini.hda.<module>."""
    return importlib.import_module(f"dcc.houdini.hda.{module}").MODULE_FUNCTIONS


# ── Substance Painter presets ─────────────────────────────────────────────────

def painter_bundled_presets() -> Any:
    return importlib.import_module("dcc.substance_painter.presets").bundled_presets()


def painter_installed_presets() -> Any:
    return importlib.import_module("dcc.substance_painter.presets").find_installed_presets()


def painter_remove_presets() -> Any:
    return importlib.import_module("dcc.substance_painter.presets").remove_presets()


# ── user folders ──────────────────────────────────────────────────────────────

def documents_dir() -> Path:
    """The user's real Documents folder (OneDrive / school redirects handled)."""
    return importlib.import_module("dcc.user_dirs").documents_dir()
