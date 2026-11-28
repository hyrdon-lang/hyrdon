"""Тесты интерпретатора Hyrdon."""

import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hyrdon import Interpreter, HyrdonRuntimeError, HyrdonSyntaxError, to_str
from hyrdon import builtins as library


def run(code):
    """Выполняет код и возвращает напечатанный текст."""
    out = io.StringIO()
    Interpreter(output=out).run_source(code)
    return out.getvalue()


def value(code):
    """Выполняет код и возвращает значение последнего выражения."""
    return Interpreter(output=io.StringIO()).run_source(code)


class ArithmeticTests(unittest.TestCase):
    def test_precedence(self):
        self.assertEqual(value("1 + 2 * 3"), 7)
        self.assertEqual(value("(1 + 2) * 3"), 9)

    def test_power_is_right_associative(self):
        self.assertEqual(value("2 ** 3 ** 2"), 512)
        self.assertEqual(value("-2 ** 2"), -4)

    def test_division(self):
        self.assertEqual(value("7 / 2"), 3.5)
        self.assertEqual(value("7 // 2"), 3)
        self.assertEqual(value("7 % 2"), 1)
        self.assertEqual(value("17 // 5"), 3)

    def test_bitwise(self):
        self.assertEqual(value("6 & 3"), 2)
        self.assertEqual(value("6 | 3"), 7)
        self.assertEqual(value("6 ^ 3"), 5)
        self.assertEqual(value("1 << 4"), 16)
        self.assertEqual(value("~0"), -1)

    def test_unary(self):
        self.assertEqual(value("-5 + 2"), -3)
        self.assertTrue(value("!0"))
        self.assertFalse(value("!1"))
        self.assertFalse(value("not 1"))
        self.assertTrue(value("not 0"))

    def test_numbers_with_underscores_and_bases(self):
        self.assertEqual(value("1_000_000"), 1000000)
        self.assertEqual(value("0xFF"), 255)
        self.assertEqual(value("0b1010"), 10)
        self.assertEqual(value("0o17"), 15)
        self.assertEqual(value("1.5e2"), 150.0)

    def test_division_by_zero(self):
        with self.assertRaises(HyrdonRuntimeError):
            value("1 / 0")
        with self.assertRaises(HyrdonRuntimeError):
            value("1 // 0")


class StringTests(unittest.TestCase):
    def test_concat_and_len(self):
        self.assertEqual(value('"ab" + "cd"'), "abcd")
        self.assertEqual(value('len("abcd")'), 4)

    def test_escapes(self):
        self.assertEqual(value(r'"a\nb"'), "a\nb")
        self.assertEqual(value(r'"a\tb"'), "a\tb")
        self.assertEqual(value(r'"a\"b"'), 'a"b')
        self.assertEqual(value(r'"a\\b"'), "a\\b")

    def test_unknown_escape_keeps_backslash(self):
        self.assertEqual(value(r'"\w+"'), "\\w+")

    def test_multiline_string(self):
        self.assertEqual(value('"""a\nb"""'), "a\nb")

    def test_unicode(self):
        self.assertEqual(value('"привет"'), "привет")
        self.assertEqual(value('ord("Я")'), 1071)
        self.assertEqual(value('chr(1103)'), "я")

    def test_in_operator(self):
        self.assertTrue(value('"ядер" in "ядерный"'))
        self.assertFalse(value('"ядро" in "ядерный"'))
        self.assertTrue(value("7 not in [1, 2, 3]"))

    def test_method_sugar(self):
        self.assertEqual(value('"abc".upper()'), "ABC")
        self.assertEqual(value('" a b ".strip()'), "a b")
        self.assertEqual(value('"a,b".split(",")'), ["a", "b"])

    def test_interpolation(self):
        self.assertEqual(value('fmt("{} + {} = {}", 1, 2, 3)'), "1 + 2 = 3")
        self.assertEqual(value('fmt("{{}}")'), "{}")

    def test_cases(self):
        self.assertEqual(value('camel_case("hello world")'), "helloWorld")
        self.assertEqual(value('snake_case("HelloWorld")'), "hello_world")
        self.assertEqual(value('kebab_case("HelloWorld")'), "hello-world")
        self.assertEqual(value('pascal_case("hello world")'), "HelloWorld")


class CollectionTests(unittest.TestCase):
    def test_list_indexing(self):
        self.assertEqual(value("[10, 20, 30][1]"), 20)
        self.assertEqual(value("[10, 20, 30][-1]"), 30)

    def test_list_mutation(self):
        self.assertEqual(value("let a = [1]; a[0] = 5; a[0]"), 5)
        self.assertEqual(value("let a = [1]; push(a, 2, 3); a"), [1, 2, 3])

    def test_index_out_of_range(self):
        with self.assertRaises(HyrdonRuntimeError):
            value("[1, 2][5]")

    def test_dict(self):
        self.assertEqual(value('{"a": 1}.a'), 1)
        self.assertEqual(value('let d = {"a": 1}; d.b = 2; d.b'), 2)
        self.assertEqual(value('let d = {}; set(d, "k", 5); get(d, "k")'), 5)
        self.assertEqual(value('get({}, "missing", 42)'), 42)

    def test_dict_merge(self):
        self.assertEqual(value('{"a": 1} + {"b": 2}'), {"a": 1, "b": 2})

    def test_list_concatenation(self):
        self.assertEqual(value("[1] + [2, 3]"), [1, 2, 3])

    def test_contains(self):
        self.assertTrue(value("2 in [1, 2, 3]"))
        self.assertTrue(value('"a" in {"a": 1}'))

    def test_method_sugar_on_collections(self):
        self.assertEqual(value("[3, 1, 2].sort()"), [1, 2, 3])
        self.assertEqual(value('{"b": 2, "a": 1}.keys()'), ["b", "a"])
        self.assertEqual(value("[1, 2, 3].map(fn(x) { return x * 2 })"), [2, 4, 6])


class ControlFlowTests(unittest.TestCase):
    def test_if_elif_else(self):
        code = """
        fn grade(n) {
          if n >= 90 { return "A" }
          elif n >= 75 { return "B" }
          else { return "C" }
        }
        [grade(95), grade(80), grade(50)]
        """
        self.assertEqual(value(code), ["A", "B", "C"])

    def test_while_break_continue(self):
        code = """
        let total = 0
        let i = 0
        while i < 10 {
          i += 1
          if i % 2 == 0 { continue }
          if i > 7 { break }
          total += i
        }
        total
        """
        self.assertEqual(value(code), 1 + 3 + 5 + 7)

    def test_for_over_various_iterables(self):
        self.assertEqual(value("let s = 0; for n in [1, 2, 3] { s += n }; s"), 6)
        self.assertEqual(value('let s = ""; for c in "abc" { s += c }; s'), "abc")
        self.assertEqual(value('let s = ""; for k in {"a": 1, "b": 2} { s += k }; s'), "ab")
        self.assertEqual(value("let s = 0; for n in 4 { s += n }; s"), 6)

    def test_loop_variable_is_per_iteration(self):
        code = """
        let fns = []
        for i in range(3) {
          push(fns, fn() { return i })
        }
        [fns[0](), fns[1](), fns[2]()]
        """
        self.assertEqual(value(code), [0, 1, 2])

    def test_ternary(self):
        self.assertEqual(value('1 < 2 ? "да" : "нет"'), "да")

    def test_logical_returns_operand(self):
        self.assertEqual(value('0 || "fallback"'), "fallback")
        self.assertEqual(value('1 && 2'), 2)
        self.assertEqual(value('null || 5'), 5)

    def test_short_circuit(self):
        code = """
        let calls = 0
        fn touch() { calls += 1; return true }
        false && touch()
        calls
        """
        self.assertEqual(value(code), 0)


class FunctionTests(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(value("fn add(a, b) { return a + b } add(2, 3)"), 5)

    def test_defaults(self):
        code = """
        fn greet(name, greeting = "Привет") { return fmt("{}, {}!", greeting, name) }
        greet("Мир")
        """
        self.assertEqual(value(code), "Привет, Мир!")

    def test_closure_counter(self):
        code = """
        fn make_counter() {
          let n = 0
          return fn() { n += 1; return n }
        }
        let c = make_counter()
        c()
        c()
        c()
        """
        self.assertEqual(value(code), 3)

    def test_recursion(self):
        code = """
        fn fib(n) { if n < 2 { return n } return fib(n - 1) + fib(n - 2) }
        fib(10)
        """
        self.assertEqual(value(code), 55)

    def test_lambda_immediately_called(self):
        self.assertEqual(value("(fn(x) { return x * 2 })(21)"), 42)

    def test_arity_errors(self):
        with self.assertRaises(HyrdonRuntimeError):
            value("fn f(a) { return a } f()")
        with self.assertRaises(HyrdonRuntimeError):
            value("fn f(a) { return a } f(1, 2)")

    def test_call_non_function(self):
        with self.assertRaises(HyrdonRuntimeError):
            value("let x = 5; x()")

    def test_higher_order(self):
        code = """
        fn apply_twice(f, x) { return f(f(x)) }
        apply_twice(fn(n) { return n + 3 }, 10)
        """
        self.assertEqual(value(code), 16)


class ScopeTests(unittest.TestCase):
    def test_let_and_assign(self):
        self.assertEqual(value("let a = 1; a = 2; a"), 2)
        self.assertEqual(value("let a = 1; a += 4; a"), 5)

    def test_const(self):
        with self.assertRaises(HyrdonRuntimeError):
            value("const A = 1; A = 2")

    def test_undefined_variable(self):
        with self.assertRaises(HyrdonRuntimeError):
            value("nope")

    def test_shadowing(self):
        code = """
        let x = 1
        fn f() { let x = 2; return x }
        [f(), x]
        """
        self.assertEqual(value(code), [2, 1])


class ExceptionTests(unittest.TestCase):
    def test_throw_and_catch(self):
        code = """
        fn risky() { throw "бум" }
        let message = ""
        try { risky() } catch e { message = e }
        message
        """
        self.assertEqual(value(code), "бум")

    def test_division_is_catchable(self):
        code = """
        let caught = false
        try { let x = 1 / 0 } catch e { caught = true }
        caught
        """
        self.assertTrue(value(code))

    def test_finally_runs(self):
        out = run("""
        try { throw "x" } catch e { print("catch") } finally { print("finally") }
        """)
        self.assertEqual(out, "catch\nfinally\n")

    def test_uncaught_error_reports_line(self):
        with self.assertRaises(HyrdonRuntimeError) as context:
            value("let a = 1\nlet b = a / 0")
        self.assertEqual(context.exception.line, 2)


class BuiltinTests(unittest.TestCase):
    def test_function_count(self):
        self.assertGreaterEqual(len(library.BUILTINS), 250)

    def test_help_lists_everything(self):
        text = value("help()")
        self.assertIn("map", text)
        self.assertIn("sha256", text)
        self.assertIn("встроенные функции", text.lower())

    def test_help_single(self):
        self.assertIn("sort_by", value('help("sort_by")'))

    def test_string_builtins(self):
        self.assertEqual(value('upper("abc")'), "ABC")
        self.assertEqual(value('join(["a", "b"], "-")'), "a-b")
        self.assertEqual(value('replace("aaa", "a", "b", 2)'), "bba")
        self.assertEqual(value('split("a b  c")'), ["a", "b", "c"])
        self.assertEqual(value('center("x", 5, ".")'), "..x..")
        self.assertEqual(value('words("раз два, три")'), ["раз", "два", "три"])

    def test_math_builtins(self):
        self.assertEqual(value("abs(-5)"), 5)
        self.assertEqual(value("gcd(84, 36)"), 12)
        self.assertEqual(value("lcm(4, 6)"), 12)
        self.assertEqual(value("factorial(5)"), 120)
        self.assertTrue(value("is_prime(97)"))
        self.assertFalse(value("is_prime(1)"))
        self.assertEqual(value("clamp(15, 0, 10)"), 10)
        self.assertEqual(value("sign(-3)"), -1)

    def test_statistics(self):
        self.assertEqual(value("mean([1, 2, 3, 4])"), 2.5)
        self.assertEqual(value("median([3, 1, 2])"), 2)
        self.assertEqual(value("mode([1, 2, 2, 3])"), 2)
        self.assertEqual(value("sum_by([1, 2, 3], fn(x) { return x * 10 })"), 60)

    def test_list_builtins(self):
        self.assertEqual(value("range(5)"), [0, 1, 2, 3, 4])
        self.assertEqual(value("range(2, 10, 3)"), [2, 5, 8])
        self.assertEqual(value("zip([1, 2], [3, 4])"), [[1, 3], [2, 4]])
        self.assertEqual(value("chunk(range(5), 2)"), [[0, 1], [2, 3], [4]])
        self.assertEqual(value("flatten([[1, [2]], [3]])"), [1, [2], 3])
        self.assertEqual(value("unique([1, 1, 2])"), [1, 2])
        self.assertEqual(value("transpose([[1, 2], [3, 4]])"), [[1, 3], [2, 4]])
        self.assertEqual(value("rotate([1, 2, 3], 1)"), [3, 1, 2])

    def test_higher_order_builtins(self):
        self.assertEqual(value("map([1, 2], fn(x) { return x + 1 })"), [2, 3])
        self.assertEqual(value("filter([1, 2, 3], fn(x) { return x > 1 })"), [2, 3])
        self.assertEqual(value("reduce([1, 2, 3], fn(a, b) { return a + b }, 0)"), 6)
        self.assertEqual(
            value("sort_by([\"aaa\", \"a\", \"aa\"], fn(s) { return len(s) })"),
            ["a", "aa", "aaa"],
        )
        self.assertEqual(value("group_by([1, 2, 3, 4], fn(n) { return n % 2 })"), {1: [1, 3], 0: [2, 4]})
        self.assertEqual(value("partition([1, 2, 3], fn(n) { return n > 1 })"), [[2, 3], [1]])
        self.assertEqual(value("pipe(fn(x) { return x + 1 }, fn(x) { return x * 2 })(3)"), 8)
        self.assertEqual(value("partial(fn(a, b) { return a - b }, 10)(4)"), 6)

    def test_dict_builtins(self):
        self.assertEqual(value('values({"a": 1, "b": 2})'), [1, 2])
        self.assertEqual(value('items({"a": 1})'), [["a", 1]])
        self.assertEqual(value('from_entries([["a", 1], ["b", 2]])'), {"a": 1, "b": 2})
        self.assertEqual(value('invert({"a": 1})'), {1: "a"})
        self.assertEqual(value('pick({"a": 1, "b": 2}, ["a"])'), {"a": 1})
        self.assertEqual(value('omit({"a": 1, "b": 2}, ["a"])'), {"b": 2})
        self.assertEqual(value('map_values({"a": 1}, fn(v) { return v + 1 })'), {"a": 2})

    def test_type_builtins(self):
        self.assertEqual(value("type(1)"), "int")
        self.assertEqual(value("type(1.5)"), "float")
        self.assertEqual(value('type("s")'), "string")
        self.assertEqual(value("type([])"), "list")
        self.assertEqual(value("type({})"), "dict")
        self.assertEqual(value("type(null)"), "null")
        self.assertEqual(value("type(fn() { return 1 })"), "function")
        self.assertTrue(value("is_int(3)"))
        self.assertFalse(value("is_int(true)"))
        self.assertTrue(value("is_number(3.5)"))
        self.assertTrue(value("is_function(print)"))

    def test_conversions(self):
        self.assertEqual(value('to_int("42")'), 42)
        self.assertEqual(value('to_float("1.5")'), 1.5)
        self.assertEqual(value('to_str(42)'), "42")
        self.assertFalse(value('to_bool("")'))
        self.assertTrue(value('to_bool("x")'))
        self.assertEqual(value('to_list("abc")'), ["a", "b", "c"])
        self.assertEqual(value('parse_int("ff", 16)'), 255)

    def test_json(self):
        self.assertEqual(value('json_parse("[1, 2]")'), [1, 2])
        self.assertEqual(value('json_stringify({"a": 1})'), '{"a": 1}')
        code = 'let d = json_parse("{\\"a\\": [1, 2]}"); d.a[1]'
        self.assertEqual(value(code), 2)

    def test_hash_and_encoding(self):
        self.assertEqual(value('sha256("abc")'), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(value('md5("abc")'), "900150983cd24fb0d6963f7d28e17f72")
        self.assertEqual(value('base64_encode("hi")'), "aGk=")
        self.assertEqual(value('base64_decode("aGk=")'), "hi")
        self.assertEqual(value('hex_encode("hi")'), "6869")
        self.assertEqual(value('hex_decode("6869")'), "hi")
        self.assertEqual(value('hex(255)'), "0xff")

    def test_regex(self):
        self.assertTrue(value('re_match("\\\\d+", "123")'))
        self.assertFalse(value('re_match("\\\\d+", "12a")'))
        self.assertEqual(value('re_find_all("\\\\d+", "a1 b22")'), ["1", "22"])
        self.assertEqual(value('re_replace("\\\\s+", "_", "a b  c")'), "a_b_c")
        self.assertEqual(value('re_split("[,;]", "a,b;c")'), ["a", "b", "c"])

    def test_assert(self):
        self.assertTrue(value('assert(1 == 1)'))
        with self.assertRaises(HyrdonRuntimeError):
            value('assert(false, "не вышло")')
        with self.assertRaises(HyrdonRuntimeError):
            value('assert_eq(1, 2)')


class OutputTests(unittest.TestCase):
    def test_print(self):
        self.assertEqual(run("print(1, 2, 3)"), "1 2 3\n")

    def test_print_strings_without_quotes(self):
        self.assertEqual(run('print("a", [1, "b"])'), 'a [1, "b"]\n')

    def test_write(self):
        self.assertEqual(run('write("a"); write("b")'), "ab")

    def test_print_table(self):
        out = run('print_table([{"a": 1, "bb": 22}])')
        self.assertIn("a", out)
        self.assertIn("22", out)

    def test_bom_is_ignored(self):
        self.assertEqual(value("\ufeff1 + 1"), 2)


class SyntaxErrorTests(unittest.TestCase):
    def test_bad_token(self):
        with self.assertRaises(HyrdonSyntaxError):
            value("let x = @")

    def test_unclosed_string(self):
        with self.assertRaises(HyrdonSyntaxError):
            value('"abc')

    def test_unclosed_block(self):
        with self.assertRaises(HyrdonSyntaxError):
            value("if true { print(1)")

    def test_line_number(self):
        with self.assertRaises(HyrdonSyntaxError) as context:
            value("let a = 1\nlet = 2")
        self.assertEqual(context.exception.line, 2)


class ReuseTests(unittest.TestCase):
    """Компиляция в замыкания кэшируется — повторные запуски должны считать заново."""

    def test_two_programs_in_one_interpreter(self):
        out = io.StringIO()
        interpreter = Interpreter(output=out)
        interpreter.run_source("fn f(x) { return x * 2 }\nlet a = f(21)\n")
        interpreter.run_source("let b = 5\nlet c = b + a\nprint(c)\n")
        self.assertEqual(out.getvalue().strip(), "47")

    def test_repeated_runs_give_same_result(self):
        interpreter = Interpreter(output=io.StringIO())
        for _ in range(3):
            self.assertEqual(interpreter.run_source("let x = 2 + 2\nx\n"), 4)

    def test_search_across_scopes_after_compile(self):
        code = (
            "let total = 0\n"
            "fn add(n) {\n"
            "  let step = n * 2\n"
            "  total = total + step\n"
            "  return total\n"
            "}\n"
            "for i in range(1, 4) { add(i) }\n"
            "total\n"
        )
        self.assertEqual(value(code), 12)


class ExampleTests(unittest.TestCase):
    def test_all_examples_run(self):
        folder = os.path.join(ROOT, "examples")
        names = sorted(name for name in os.listdir(folder) if name.endswith(".hyd"))
        self.assertGreaterEqual(len(names), 5)
        saved = sys.stdin
        sys.stdin = io.StringIO("")
        try:
            for name in names:
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    source = handle.read()
                out = io.StringIO()
                try:
                    Interpreter(output=out).run_source(source, name)
                except Exception as error:  # noqa: BLE001
                    self.fail("пример %s упал: %s" % (name, error))
                self.assertTrue(out.getvalue().strip(), "пример %s ничего не вывел" % name)
        finally:
            sys.stdin = saved

    def test_calculator_counts_expressions(self):
        path = os.path.join(ROOT, "examples", "calculator.hyd")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        saved = sys.stdin
        sys.stdin = io.StringIO("2+3*4\n(1+2)**3\n17//5\nx = 7\nx*6\nexit\n")
        out = io.StringIO()
        try:
            Interpreter(output=out).run_source(source, "calculator.hyd")
        finally:
            sys.stdin = saved
        text = out.getvalue()
        self.assertIn("= 14", text)
        self.assertIn("= 27", text)
        self.assertIn("= 3", text)
        self.assertIn("= 42", text)


if __name__ == "__main__":
    unittest.main()
