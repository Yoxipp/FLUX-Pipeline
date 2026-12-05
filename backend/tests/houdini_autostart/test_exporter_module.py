"""FLUX Export: the module served to Houdini defines every callback the HDA calls, once.

Regression: a bad splice left two MODULE_FUNCTIONS assignments; the second (pre ADR 0097, CLASS /
INSTANCE menus) won, so menu_step / menu_ep / _base were missing in Houdini.
"""
import ast
import re
import unittest

from dcc.houdini.hda import flux_exporter_hda as exporter


def _defs(source: str) -> list[str]:
    return [n.name for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)]


class TestExporterModule(unittest.TestCase):
    def test_one_module_text(self):
        with open(exporter.__file__, encoding="utf-8") as fh:
            self.assertEqual(len(re.findall(r"^MODULE_FUNCTIONS\b", fh.read(), re.M)), 1)

    def test_no_duplicate_function(self):
        names = _defs(exporter.MODULE_FUNCTIONS)
        self.assertEqual(sorted(n for n in set(names) if names.count(n) > 1), [])

    def test_bootstrap_callbacks_are_served(self):
        served = set(_defs(exporter.MODULE_FUNCTIONS))
        menus = re.findall(r'"(menu_[a-z]+)"', exporter.BOOTSTRAP)
        callbacks = re.findall(r"def (\w+)\(node\)", exporter.BOOTSTRAP)
        self.assertTrue(menus)
        self.assertEqual(sorted(set(menus + callbacks) - served), [])

    def test_no_pre_0097_menu(self):
        served = set(_defs(exporter.MODULE_FUNCTIONS))
        self.assertFalse({"menu_class", "menu_instance", "_filename"} & served)
        self.assertNotIn('"CLASS"', exporter.MODULE_FUNCTIONS)
