# pipe.yaml: the per-project manifest that picks the provider of each contract (ADR 0096
# decision 8, bricks milestone 2). Decisions 2026-11-29:
#   * one file per project, at <DOSSIER_PROJETS>/<project>/pipe.yaml; no file = all native;
#   * the Kitsu token is never in the file: `token_env` names the environment variable
#     the sidecar reads it from;
#   * an invalid file is an error for that project (ManifestError -> 503 on its contract
#     routes), never a silent fallback to native.
#
#   version: 1
#   providers:            # every key optional, default native
#     entities: kitsu     # native | kitsu
#     profile: kitsu      # native | kitsu
#     locations: native   # native only (Kitsu does not own FLUX publish paths)
#   kitsu:                # required when a provider is kitsu
#     url: http://localhost/api
#     token_env: FLUX_KITSU_TOKEN
#     class_map: {Characters: CHAR}     # optional, see providers/kitsu/vocab.py
#     step_map: {Modeling: GEO}
#     status_map: {wip: WIP}
#
# The Kitsu project name must equal the FLUX project folder name (the routes check the
# project by exact name through the Entities provider).
# Parsing only: building the providers is providers/registry.py's job.

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import yaml

MANIFEST_NAME = "pipe.yaml"
CONTRACTS = ("entities", "profile", "locations")
ALLOWED = {
    "entities": ("native", "kitsu"),
    "profile": ("native", "kitsu"),
    "locations": ("native",),
}
_TOP_KEYS = {"version", "providers", "kitsu"}
_KITSU_KEYS = {"url", "token_env", "class_map", "step_map", "status_map"}
_MAP_KEYS = ("class_map", "step_map", "status_map")


class ManifestError(ValueError):
    """pipe.yaml exists but cannot be used; the message is shown to the user."""


@dataclass(frozen=True)
class KitsuSettings:
    url: str
    token_env: str
    class_map: Mapping[str, str] = field(default_factory=dict)
    step_map: Mapping[str, str] = field(default_factory=dict)
    status_map: Mapping[str, str] = field(default_factory=dict)

    def token(self) -> str:
        """The token from the environment; ManifestError when unset or empty."""
        value = os.environ.get(self.token_env, "").strip()
        if not value:
            raise ManifestError(f"pipe.yaml : variable d'environnement {self.token_env} absente "
                                "(jeton Kitsu)")
        return value


@dataclass(frozen=True)
class Manifest:
    providers: Mapping[str, str]
    kitsu: KitsuSettings | None = None

    def provider(self, contract: str) -> str:
        return self.providers.get(contract, "native")


NATIVE = Manifest(providers={})


def _str_map(value: Any, where: str) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise ManifestError(f"pipe.yaml : {where} doit etre une table texte -> texte")
    return dict(value)


def _unknown(keys: set, allowed: set, where: str) -> None:
    extra = sorted(str(k) for k in keys - allowed)
    if extra:
        raise ManifestError(f"pipe.yaml : cle inconnue dans {where} : {', '.join(extra)}")


def parse_manifest(data: Any) -> Manifest:
    """Validate the decoded YAML of a pipe.yaml. An empty file is the native manifest."""
    if data is None:
        return NATIVE
    if not isinstance(data, dict):
        raise ManifestError("pipe.yaml : le fichier doit etre une table")
    _unknown(set(data), _TOP_KEYS, "la racine")
    if data.get("version", 1) != 1:
        raise ManifestError(f"pipe.yaml : version non geree : {data.get('version')!r}")

    raw = data.get("providers") or {}
    if not isinstance(raw, dict):
        raise ManifestError("pipe.yaml : providers doit etre une table")
    _unknown(set(raw), set(CONTRACTS), "providers")
    providers: dict[str, str] = {}
    for contract, name in raw.items():
        if name not in ALLOWED[contract]:
            raise ManifestError(f"pipe.yaml : provider {name!r} non gere pour {contract} "
                                f"(possibles : {', '.join(ALLOWED[contract])})")
        providers[contract] = name

    kitsu = None
    raw_kitsu = data.get("kitsu")
    if "kitsu" in providers.values() or raw_kitsu is not None:
        if not isinstance(raw_kitsu, dict):
            raise ManifestError("pipe.yaml : section kitsu (url, token_env) requise")
        _unknown(set(raw_kitsu), _KITSU_KEYS, "kitsu")
        url, token_env = raw_kitsu.get("url"), raw_kitsu.get("token_env")
        if not isinstance(url, str) or not url.strip():
            raise ManifestError("pipe.yaml : kitsu.url manquant")
        if not isinstance(token_env, str) or not token_env.strip():
            raise ManifestError("pipe.yaml : kitsu.token_env manquant (nom de la variable "
                                "d'environnement du jeton, jamais le jeton lui-meme)")
        maps = {k: _str_map(raw_kitsu.get(k), f"kitsu.{k}") for k in _MAP_KEYS}
        kitsu = KitsuSettings(url=url.strip(), token_env=token_env.strip(), **maps)
    return Manifest(providers=providers, kitsu=kitsu)


def load_manifest(path: Path) -> Manifest:
    """Read *path*; a missing file is the native manifest."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return NATIVE
    except OSError as exc:
        raise ManifestError(f"pipe.yaml illisible : {exc}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ManifestError(f"pipe.yaml : YAML invalide : {exc}") from exc
    return parse_manifest(data)
