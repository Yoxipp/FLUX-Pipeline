"""tools/module_map/module_map.py: cross-feature edges, relative imports, private names, cycles."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_SCRIPT = os.path.join(_REPO, "tools", "module_map", "module_map.py")


def _load():
    spec = importlib.util.spec_from_file_location("flux_module_map", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(mod)
    return mod


def _write(root: str, rel: str, text: str = "") -> None:
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class ModuleMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mm = _load()

    def _report(self, files: dict[str, str]) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            for rel, text in files.items():
                _write(tmp, rel, text)
            return self.mm.build_report(tmp)

    def test_edges_cycles_private_and_relative(self) -> None:
        report = self._report({
            "features/__init__.py": "",
            "features/a/__init__.py": "",
            "features/a/core.py": "from features.b.util import helper, _secret\n",
            "features/b/__init__.py": "",
            "features/b/util.py": "def f():\n    from ..a import core\n",
            "features/c/__init__.py": "",
            "features/c/x.py": "import features.a.core\nfrom .y import z\n",
            "features/c/y.py": "",
            "routers/r.py": "from features.c import x\n",
            "features/a/tests/t.py": "import features.c.x\n",  # tests/ excluded
        })
        pairs = report["pair_count"]
        self.assertEqual(pairs, {("a", "b"): 1, ("b", "a"): 1, ("c", "a"): 1})
        self.assertEqual(report["cycles_2"], [("a", "b")])
        self.assertEqual(report["sccs"], [["a", "b"]])
        private = report["private"]
        self.assertEqual(len(private), 1)
        self.assertEqual(private[0].private_names, ["_secret"])
        # `from ..a import core` resolves to the submodule features.a.core
        back = [e for e in report["cross"] if e.src_feature == "b"]
        self.assertEqual(back[0].dst_module, "features.a.core")
        self.assertEqual(report["inbound_outside"], {"c": {"routers": 1}})

    def test_markdown_renders(self) -> None:
        report = self._report({
            "features/a/m.py": "from features.b.n import g\n",
            "features/b/n.py": "",
        })
        text = self.mm.render_markdown(report, "test")
        self.assertIn("cross-feature import statements: 1", text)
        self.assertIn("`features/a/m.py:1` -> `features.b.n` (g)", text)


if __name__ == "__main__":
    unittest.main()
