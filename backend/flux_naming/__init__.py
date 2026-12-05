"""flux_naming — the FLUX file and token convention as a pure lib.

Stdlib only: imports nothing from FLUX (core, features, ...), enforced by the import-linter
contract `flux-naming-is-pure` (backend/.importlinter). Python 3.10 syntax at most: the DCC
plugins import it with backend/ on sys.path (Maya 2024 = 3.10).

- constants: naming / token defaults (re-exported by core.constants)
- naming:    token formatting, filename building / parsing / validation
- tokens:    tokens.json document shape (value lists, defaults, lookups), no I/O
- layout:    project folder template (ADR 0097), pure path building

Reading and writing tokens.json goes through core.tokens_store (repository I/O).
"""
