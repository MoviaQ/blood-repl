"""Integration and unit tests for blood-repl (stdlib unittest only)."""

import importlib.machinery
import importlib.util
import os
import shutil
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "blood-repl")


def load_module():
    loader = importlib.machinery.SourceFileLoader("blood_repl", SCRIPT)
    spec = importlib.util.spec_from_loader("blood_repl", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


blood_repl = load_module()
HAVE_BLOOD = shutil.which("blood") is not None


class BalanceTests(unittest.TestCase):
    def test_plain_line_is_balanced(self):
        self.assertEqual(blood_repl._unbalanced("2u64 + 2u64"), 0)

    def test_open_brace_continues(self):
        self.assertEqual(blood_repl._unbalanced("fn f() -> u64 {") , 1)

    def test_braces_in_string_ignored(self):
        self.assertEqual(blood_repl._unbalanced('let s = "{"'), 0)

    def test_braces_in_comment_ignored(self):
        self.assertEqual(blood_repl._unbalanced("// open {"), 0)

    def test_char_literal_brace_ignored(self):
        self.assertEqual(blood_repl._unbalanced("let c = '{'"), 0)

    def test_bare_attribute_detected(self):
        self.assertTrue(blood_repl._is_bare_attribute("@derive(Show)"))
        self.assertFalse(blood_repl._is_bare_attribute("@derive(Show) struct P { x: u64 }"))
        self.assertFalse(blood_repl._is_bare_attribute("let x: u64 = 1"))


class ClassifyTests(unittest.TestCase):
    def test_items(self):
        self.assertTrue(blood_repl._is_item("fn sq(n: u64) -> u64 { n * n }"))
        self.assertTrue(blood_repl._is_item("pub fn main() {}"))
        self.assertTrue(blood_repl._is_item("struct Point { x: u64 }"))
        self.assertFalse(blood_repl._is_item("sq(2u64)"))

    def test_lets(self):
        self.assertTrue(blood_repl._is_let("let x: u64 = 1"))
        self.assertTrue(blood_repl._is_let("let\tx: u64 = 1"))
        self.assertFalse(blood_repl._is_let("letter"))


@unittest.skipUnless(HAVE_BLOOD, "blood compiler is not on PATH")
class SessionTests(unittest.TestCase):
    def setUp(self):
        self.session = blood_repl.Session()
        self.addCleanup(self.session.close)

    def test_expression_prints_value(self):
        self.assertIn("==> 4", self.session.submit("2u64 + 2u64"))

    def test_let_persists(self):
        self.assertEqual(self.session.submit("let x: u64 = 7"), "")
        self.assertIn("==> 7", self.session.submit("x"))

    def test_fn_then_call(self):
        self.assertEqual(self.session.submit("fn sq(n: u64) -> u64 { n * n }"), "")
        self.assertIn("==> 25", self.session.submit("sq(5u64)"))

    def test_failed_let_rolls_back(self):
        out = self.session.submit('let y: u64 = "a"')
        self.assertIn("type_mismatch", out)
        self.assertIn("unbound_name", self.session.submit("y"))

    def test_failed_item_rolls_back(self):
        out = self.session.submit("fn bad( -> u64 { 1u64 }")
        self.assertIn("error", out)
        self.assertNotIn("fn bad", self.session.submit(":show"))

    def test_unbound_expression_shows_diagnostic(self):
        self.assertIn("unbound_name", self.session.submit("nope"))

    def test_show_lists_items_and_lets(self):
        self.session.submit("fn sq(n: u64) -> u64 { n * n }")
        self.session.submit("let x: u64 = 2")
        shown = self.session.submit(":show")
        self.assertIn("fn sq", shown)
        self.assertIn("let x: u64 = 2", shown)

    def test_reset_clears_session(self):
        self.session.submit("let x: u64 = 2")
        self.assertIn("cleared", self.session.submit(":reset"))
        self.assertIn("unbound_name", self.session.submit("x"))

    def test_unknown_command(self):
        self.assertIn("unknown command", self.session.submit(":wat"))

    def test_help(self):
        self.assertIn(":quit", self.session.submit(":help"))

    def test_quit_raises(self):
        with self.assertRaises(EOFError):
            self.session.submit(":quit")

    def test_multiline_fn(self):
        self.assertEqual(self.session.submit("fn add(a: u64, b: u64) -> u64 {\na + b\n}"), "")
        self.assertIn("==> 5", self.session.submit("add(2u64, 3u64)"))

    def test_multiline_struct_derive_show(self):
        self.session.submit("@derive(Show)\nstruct Point { x: u64, y: u64 }")
        out = self.session.submit("Point { x: 1u64, y: 2u64 }")
        self.assertIn("==> Point { x: 1, y: 2 }", out)

    def test_dbg_inside_function_prints_before_result(self):
        self.session.submit("fn dbl(n: u64) -> u64 { dbg(n + 1u64)\nn * 2u64 }")
        out = self.session.submit("dbl(10u64)")
        lines = out.splitlines()
        self.assertEqual(lines[0], "11")
        self.assertEqual(lines[-1], "==> 20")


if __name__ == "__main__":
    unittest.main()
