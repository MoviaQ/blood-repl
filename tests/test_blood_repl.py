"""Integration and unit tests for blood-repl (stdlib unittest only)."""

import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import time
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
        self.assertEqual(blood_repl._unbalanced("fn f() -> u64 {"), 1)

    def test_braces_in_string_ignored(self):
        self.assertEqual(blood_repl._unbalanced('let s = "{"'), 0)

    def test_braces_in_comment_ignored(self):
        self.assertEqual(blood_repl._unbalanced("// open {"), 0)

    def test_char_literal_brace_ignored(self):
        self.assertEqual(blood_repl._unbalanced("let c = '{'"), 0)

    def test_unterminated_triple_string_continues(self):
        self.assertGreater(blood_repl._unbalanced('let s: str = """'), 0)

    def test_closed_triple_string_is_balanced(self):
        self.assertEqual(blood_repl._unbalanced('let s: str = """\nabc\n"""'), 0)

    def test_raw_string_with_brace_is_balanced(self):
        self.assertEqual(blood_repl._unbalanced('let s: str = r#"a " b {"#'), 0)

    def test_unterminated_raw_string_continues(self):
        self.assertGreater(blood_repl._unbalanced('let s: str = r#"abc'), 0)

    def test_bare_attribute_detected(self):
        self.assertTrue(blood_repl._is_bare_attribute("@derive(Show)"))
        self.assertTrue(blood_repl._is_bare_attribute("@derive(Show) // note"))
        self.assertTrue(blood_repl._is_bare_attribute("@derive(Show)\n@repr(C)"))
        self.assertFalse(blood_repl._is_bare_attribute("@derive(Show) struct P { x: u64 }"))
        self.assertFalse(blood_repl._is_bare_attribute("@derive(Show)\nconst X: u64 = 1u64"))
        self.assertFalse(blood_repl._is_bare_attribute("let x: u64 = 1"))

    def test_doc_only_line_detected(self):
        self.assertTrue(blood_repl._is_doc_only("/// docs"))
        self.assertFalse(blood_repl._is_doc_only("// note"))
        self.assertFalse(blood_repl._is_doc_only("/// docs\nfn f() {}"))


class ClassifyTests(unittest.TestCase):
    def test_items(self):
        self.assertTrue(blood_repl._is_item("fn sq(n: u64) -> u64 { n * n }"))
        self.assertTrue(blood_repl._is_item("pub fn main() {}"))
        self.assertTrue(blood_repl._is_item("struct Point { x: u64 }"))
        self.assertTrue(blood_repl._is_item("namespace demo"))
        self.assertTrue(blood_repl._is_item("pub type Percent = u64 where self <= 100"))
        self.assertTrue(blood_repl._is_item("priv const LIMIT: u64 = 10u64"))
        self.assertTrue(blood_repl._is_item("/// docs\nfn d(n: u64) -> u64 { n }"))
        self.assertTrue(blood_repl._is_item("pub impl Foo"))
        self.assertTrue(blood_repl._is_item("priv service S"))
        self.assertTrue(blood_repl._is_item("priv layer L: S {}"))
        self.assertTrue(blood_repl._is_item("linear struct Token { x: u64 }"))
        self.assertTrue(blood_repl._is_item("pub linear struct Token { x: u64 }"))
        self.assertTrue(blood_repl._is_item("linear enum E { A, B }"))
        self.assertTrue(blood_repl._is_item("trait Show2 {}"))
        self.assertTrue(blood_repl._is_item("impl Foo {}"))
        self.assertTrue(blood_repl._is_item("impl<T> Tag for Wrap<T> {}"))
        self.assertFalse(blood_repl._is_item("impl < 3"))
        self.assertTrue(blood_repl._is_item("extern service S"))
        self.assertFalse(blood_repl._is_item("sq(2u64)"))
        self.assertFalse(blood_repl._is_item("linear + 1u64"))
        self.assertFalse(blood_repl._is_item("linear(3u64)"))
        self.assertFalse(blood_repl._is_item("service + 1u64"))
        self.assertFalse(blood_repl._is_item("type"))
        self.assertFalse(blood_repl._is_item("impl.method()"))
        self.assertFalse(blood_repl._is_item("let linear: u64 = 1u64"))
        self.assertFalse(blood_repl._is_item("// just a comment"))

    def test_lets(self):
        self.assertTrue(blood_repl._is_let("let x: u64 = 1"))
        self.assertTrue(blood_repl._is_let("let\tx: u64 = 1"))
        self.assertFalse(blood_repl._is_let("letter"))


class ResolveTests(unittest.TestCase):
    def test_directory_is_not_a_compiler(self):
        self.assertIsNone(blood_repl.resolve_blood("/tmp"))

    def test_non_executable_file_is_not_a_compiler(self):
        self.assertIsNone(blood_repl.resolve_blood(os.path.join(ROOT, "README.md")))

    @unittest.skipUnless(HAVE_BLOOD, "blood compiler is not on PATH")
    def test_blood_on_path_resolves_absolute(self):
        path = blood_repl.resolve_blood("blood")
        self.assertTrue(os.path.isabs(path))
        self.assertTrue(os.access(path, os.X_OK))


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

    def test_fn_redefinition_replaces_old(self):
        self.assertEqual(self.session.submit("fn f() -> u64 { 1u64 }"), "")
        self.assertEqual(self.session.submit("fn f() -> u64 { 2u64 }"), "")
        self.assertIn("==> 2", self.session.submit("f()"))
        self.assertEqual(self.session.submit(":show").count("fn f("), 1)

    def test_failed_fn_redefinition_keeps_old(self):
        self.session.submit("fn f() -> u64 { 1u64 }")
        out = self.session.submit("fn f() -> u64 { nope }")
        self.assertIn("unbound_name", out)
        self.assertNotIn("duplicate_definition", out)
        self.assertIn("==> 1", self.session.submit("f()"))
        shown = self.session.submit(":show")
        self.assertEqual(shown.count("fn f("), 1)
        self.assertIn("1u64", shown)

    def test_struct_redefinition_replaces_old(self):
        self.session.submit("struct P { x: u64 }")
        self.assertEqual(self.session.submit("@derive(Show)\nstruct P { y: u64 }"), "")
        self.assertIn("==> P { y: 3 }", self.session.submit("P { y: 3u64 }"))
        shown = self.session.submit(":show")
        self.assertEqual(shown.count("struct P"), 1)
        self.assertNotIn("struct P { x: u64 }", shown)

    def test_dotted_method_redefinition_replaces_old(self):
        self.session.submit("struct Q { x: u64 }")
        self.session.submit("fn Q.get(q: Q) -> u64 { q.x }")
        self.assertEqual(self.session.submit("fn Q.get(q: Q) -> u64 { q.x + 1u64 }"), "")
        self.assertIn("==> 6", self.session.submit("Q { x: 5u64 }.get()"))

    def test_impl_is_not_replaced_by_name_alone(self):
        self.session.submit("pub trait Tag2 { fn tag(w: Self) -> u64 }")
        self.session.submit("struct A2 { x: u64 }")
        self.session.submit("struct B2 { x: u64 }")
        self.assertEqual(self.session.submit("impl Tag2 for A2 { fn tag(w: A2) -> u64 { 1u64 } }"), "")
        self.assertEqual(self.session.submit("impl Tag2 for B2 { fn tag(w: B2) -> u64 { 2u64 } }"), "")
        shown = self.session.submit(":show")
        self.assertIn("impl Tag2 for A2", shown)
        self.assertIn("impl Tag2 for B2", shown)

    def test_failed_let_rolls_back(self):
        out = self.session.submit('let y: u64 = "a"')
        self.assertIn("type_mismatch", out)
        self.assertIn("unbound_name", self.session.submit("y"))

    def test_assignment_persists(self):
        self.assertEqual(self.session.submit("let c: u64 = 1u64"), "")
        self.assertEqual(self.session.submit("c = 2u64"), "")
        self.assertIn("==> 2", self.session.submit("c"))

    def test_compound_assignment_persists(self):
        self.assertEqual(self.session.submit("let c: u64 = 1u64"), "")
        self.assertEqual(self.session.submit("c += 3u64"), "")
        self.assertIn("==> 4", self.session.submit("c"))

    def test_failed_assignment_rolls_back(self):
        self.session.submit("let c: u64 = 1u64")
        self.session.submit("c = 2u64")
        out = self.session.submit('c = "a"')
        self.assertIn("type_mismatch", out)
        self.assertIn("==> 2", self.session.submit("c"))
        self.assertNotIn('c = "a"', self.session.submit(":show"))

    def test_equality_stays_an_expression(self):
        self.session.submit("let c: u64 = 1u64")
        self.session.submit("c = 2u64")
        self.assertIn("==> true", self.session.submit("c == 2u64"))
        self.assertIn("==> true", self.session.submit("c != 1u64"))
        shown = self.session.submit(":show")
        self.assertNotIn("c == 2u64", shown)
        self.assertNotIn("c != 1u64", shown)

    def test_inclusive_range_stays_an_expression(self):
        out = self.session.submit("for i in 0u64..=2u64 { dbg(i) }")
        self.assertIn("==> ()", out)
        self.assertNotIn("..=", self.session.submit(":show"))

    def test_if_assignment_persists(self):
        self.session.submit("let c: u64 = 1u64")
        self.assertEqual(self.session.submit("if true { c = 5u64 }"), "")
        self.assertIn("==> 5", self.session.submit("c"))
        self.assertIn("if true { c = 5u64 }", self.session.submit(":show"))

    def test_for_loop_assignment_persists(self):
        self.session.submit("let c: u64 = 1u64")
        self.assertEqual(self.session.submit("for i in 0u64..3u64 { c = c + i }"), "")
        self.assertIn("==> 4", self.session.submit("c"))

    def test_while_loop_assignment_persists(self):
        self.session.submit("let c: u64 = 1u64")
        self.assertEqual(self.session.submit("while c < 3u64 { c = c + 1u64 }"), "")
        self.assertIn("==> 3", self.session.submit("c"))

    def test_failed_block_assignment_rolls_back(self):
        self.session.submit("let c: u64 = 1u64")
        self.session.submit("if true { c = 5u64 }")
        out = self.session.submit('if true { c = "a" }')
        self.assertIn("type_mismatch", out)
        self.assertIn("==> 5", self.session.submit("c"))
        self.assertNotIn('c = "a"', self.session.submit(":show"))

    def test_value_if_prints_without_assignment(self):
        self.session.submit("let x: u64 = 2u64")
        out = self.session.submit("if x > 1u64 { 1u64 } else { 2u64 }")
        self.assertIn("==> 1", out)
        self.assertNotIn("if x >", self.session.submit(":show"))

    def test_value_expression_prints_and_assignment_persists(self):
        self.session.submit("let c: u64 = 1u64")
        self.session.submit("let x: u64 = 2u64")
        out = self.session.submit("if x > 1u64 {\n    c = 5u64\n    9u64\n} else {\n    2u64\n}")
        self.assertIn("==> 9", out)
        self.assertIn("==> 5", self.session.submit("c"))

    def test_local_let_in_block_is_not_persisted(self):
        out = self.session.submit("if true {\n    let tmp: u64 = 7u64\n    tmp\n} else {\n    8u64\n}")
        self.assertIn("==> 7", out)
        self.assertNotIn("let tmp", self.session.submit(":show"))

    def test_local_let_and_outer_assignment_in_block(self):
        self.session.submit("let c: u64 = 1u64")
        self.assertEqual(self.session.submit("if true {\n    let tmp: u64 = 7u64\n    c = tmp\n}"), "")
        self.assertIn("==> 7", self.session.submit("c"))

    def test_struct_literal_stays_an_expression(self):
        self.session.submit("@derive(Show)\nstruct P { x: u64 }")
        out = self.session.submit("P { x: 1u64 }")
        self.assertIn("==> P { x: 1 }", out)
        self.assertNotIn("P { x: 1u64 }", self.session.submit(":show"))

    def test_value_block_with_struct_literal_and_assignment(self):
        self.session.submit("@derive(Show)\nstruct P { x: u64 }")
        self.session.submit("let c: u64 = 1u64")
        out = self.session.submit("if true {\n    let p: P = P { x: 3u64 }\n    c = p.x\n    p\n} else {\n    P { x: 4u64 }\n}")
        self.assertIn("==> P { x: 3 }", out)
        self.assertIn("==> 3", self.session.submit("c"))

    def test_return_in_state_changing_block_is_rejected(self):
        self.session.submit("let c: u64 = 1u64")
        out = self.session.submit("if true { c = 5u64; return }")
        self.assertIn("return", out)
        self.assertIn("==> 1", self.session.submit("c"))
        self.assertIn("==> 4", self.session.submit("2u64 + 2u64"))
        self.assertNotIn("return", self.session.submit(":show"))

    def test_string_unit_value_expression_prints_and_persists(self):
        self.session.submit("let c: u64 = 1u64")
        out = self.session.submit('if true { c = 5u64; "()" } else { "x" }')
        self.assertIn("==> ()", out)
        self.assertIn("==> 5", self.session.submit("c"))

    def test_dbg_inside_unit_block_is_not_mislabeled(self):
        self.session.submit("let c: u64 = 1u64")
        out = self.session.submit("for i in 0u64..2u64 {\n    dbg(i)\n    c = c + i\n}")
        self.assertEqual(out, "0\n1")
        self.assertIn("==> 2", self.session.submit("c"))

    def test_interrupt_rolls_back_assignment(self):
        self.session.submit("let x: u64 = 1u64")
        self.session.submit("x = 2u64")

        def boom(probe=None):
            raise KeyboardInterrupt

        self.session.run = boom
        with self.assertRaises(KeyboardInterrupt):
            self.session.submit("x = 3u64")
        shown = self.session.submit(":show")
        self.assertIn("x = 2u64", shown)
        self.assertNotIn("x = 3u64", shown)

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

    def test_trailing_comment_on_expression(self):
        self.assertIn("==> 4", self.session.submit("2u64 + 2u64 // check"))

    def test_comment_only_input_ignored(self):
        self.assertEqual(self.session.submit("// hello"), "")

    def test_attribute_with_trailing_comment(self):
        self.assertEqual(self.session.submit("@derive(Show) // note"), "")
        self.assertEqual(self.session.submit("struct P { x: u64 }"), "")
        self.assertIn("==> P { x: 1 }", self.session.submit("P { x: 1u64 }"))

    def test_namespace_item(self):
        self.assertEqual(self.session.submit("namespace demo"), "")
        self.assertIn("namespace demo", self.session.submit(":show"))

    def test_type_and_const_items(self):
        self.assertEqual(self.session.submit("pub type Percent = u64 where self <= 100"), "")
        self.assertEqual(self.session.submit("priv const LIMIT: u64 = 10u64"), "")
        self.assertIn("==> 10", self.session.submit("LIMIT"))

    def test_doc_comment_attaches_to_item(self):
        self.assertEqual(self.session.submit("/// double the number\nfn dbl2(n: u64) -> u64 { n * 2u64 }"), "")
        self.assertIn("==> 8", self.session.submit("dbl2(4u64)"))

    def test_multiline_block_string_value(self):
        self.assertEqual(self.session.submit('let s: str = """\nline one\nline two\n"""'), "")
        out = self.session.submit("s")
        lines = out.splitlines()
        self.assertEqual(lines[0], "==> line one")
        self.assertEqual(lines[1], "    line two")

    def test_raw_string_with_braces(self):
        self.assertEqual(self.session.submit('let r = r#"a " b {"#'), "")
        self.assertIn('==> a " b {', self.session.submit("r"))

    def test_multiline_expression_value_is_grouped(self):
        out = self.session.submit('"a\\nb"')
        lines = out.splitlines()
        self.assertEqual(lines[0], "==> a")
        self.assertEqual(lines[1], "    b")

    def test_interrupt_rolls_back_let(self):
        def boom(probe=None):
            raise KeyboardInterrupt

        self.session.run = boom
        with self.assertRaises(KeyboardInterrupt):
            self.session.submit("let x: u64 = 1")
        self.assertNotIn("let x", self.session.submit(":show"))

    def test_interrupt_rolls_back_item(self):
        def boom(probe=None):
            raise KeyboardInterrupt

        self.session.run = boom
        with self.assertRaises(KeyboardInterrupt):
            self.session.submit("fn f() -> u64 { 1u64 }")
        self.assertNotIn("fn f", self.session.submit(":show"))

    def test_linear_struct_item(self):
        self.assertEqual(self.session.submit("linear struct Token { x: u64 }"), "")
        self.assertIn("linear struct Token", self.session.submit(":show"))

    def test_linear_enum_item(self):
        self.assertEqual(self.session.submit("linear enum E { A, B }"), "")
        self.assertIn("linear enum E", self.session.submit(":show"))

    def test_variable_named_linear(self):
        self.assertEqual(self.session.submit("let linear: u64 = 5u64"), "")
        self.assertIn("==> 6", self.session.submit("linear + 1u64"))

    def test_function_named_linear(self):
        self.assertEqual(self.session.submit("fn linear(x: u64) -> u64 { x + 1u64 }"), "")
        self.assertIn("==> 4", self.session.submit("linear(3u64)"))

    def test_variable_named_service(self):
        self.assertEqual(self.session.submit("let service: u64 = 5u64"), "")
        self.assertIn("==> 6", self.session.submit("service + 1u64"))

    def test_generic_impl_item(self):
        self.assertEqual(self.session.submit("pub struct Wrap<T> { x: T }"), "")
        self.assertEqual(self.session.submit("pub trait Tag { fn tag(w: Self) -> u64 }"), "")
        self.assertEqual(
            self.session.submit("impl<T> Tag for Wrap<T> { fn tag(w: Wrap<T>) -> u64 { 7u64 } }"),
            "",
        )
        self.assertEqual(self.session.submit("let w: Wrap<u64> = Wrap { x: 1u64 }"), "")
        self.assertIn("==> 7", self.session.submit("w.tag()"))

    def test_timeout_returns_promptly(self):
        session = blood_repl.Session(timeout=1.5)
        self.addCleanup(session.close)
        started = time.monotonic()
        out = session.submit("for i in 0u64..10000000000u64 { }")
        elapsed = time.monotonic() - started
        self.assertIn("timed out", out)
        self.assertLess(elapsed, 8.0)

    def test_missing_compiler_is_a_clean_diagnostic(self):
        session = blood_repl.Session(blood="/nonexistent/blood")
        self.addCleanup(session.close)
        out = session.submit("1u64 + 1u64")
        self.assertIn("cannot run", out)
        self.assertNotIn("Traceback", out)


@unittest.skipUnless(HAVE_BLOOD, "blood compiler is not on PATH")
class CliTests(unittest.TestCase):
    def test_stacked_attributes_then_struct(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--no-history"],
            input="@derive(Show)\n@repr(C)\npub struct P { x: u64 }\nP { x: 1u64 }\n:quit\n",
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("==> P { x: 1 }", proc.stdout)

    def test_bad_blood_path_exits_cleanly(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--blood", "/tmp", "--no-history"],
            input="2u64 + 2u64\n:quit\n",
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("cannot find an executable", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
