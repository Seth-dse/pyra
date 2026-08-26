import ast
import textwrap

import pytest

from pyra.errors import PyraSyntaxError
from pyra.transpiler import to_python, transpile


def py(source):
    """Transpile and assert the result is syntactically valid Python."""
    result = to_python(textwrap.dedent(source))
    ast.parse(result)
    return result


def test_simple_function():
    assert py("def f() { return 1 }") == "def f():\n    return 1\n"


def test_nested_blocks():
    out = py(
        """
        def f(n) {
            for i in range(n) {
                if i { print(i) }
            }
        }
        """
    )
    assert out == (
        "def f(n):\n"
        "    for i in range(n):\n"
        "        if i:\n"
        "            print(i)\n"
    )


def test_empty_block_becomes_pass():
    assert py("def f() { }") == "def f():\n    pass\n"
    assert py("class A { }") == "class A:\n    pass\n"


def test_comment_only_block_still_gets_pass():
    out = py("def f() {\n    # nothing yet\n}")
    assert "pass" in out


def test_else_if_becomes_elif():
    out = py("if a { x() } else if b { y() } else { z() }")
    assert out == (
        "if a:\n    x()\n"
        "elif b:\n    y()\n"
        "else:\n    z()\n"
    )


def test_native_elif_still_works():
    out = py("if a { x() } elif b { y() }")
    assert "elif b:" in out


def test_allman_brace_style():
    out = py(
        """
        def f()
        {
            return 1
        }
        """
    )
    assert out == "def f():\n    return 1\n"


@pytest.mark.parametrize(
    "source",
    [
        'x = {"a": 1}',
        "x = {1, 2, 3}",
        "x = {}",
        "x = {k: v for k, v in items}",
        "f({'a': 1})",
        "return_value = [{'a': 1}]",
        "x = {**a, **b}",
    ],
)
def test_braces_that_are_literals_are_left_alone(source):
    assert py(source).strip() == source.strip()


def test_dict_literal_inside_a_block_header():
    out = py('if d == {"a": 1} { ok() }')
    assert out == 'if d == {"a": 1}:\n    ok()\n'


def test_set_literal_in_for_header():
    out = py("for x in {1, 2} { print(x) }")
    assert out == "for x in {1, 2}:\n    print(x)\n"


def test_lambda_keeps_its_colon():
    assert py("f = lambda x: {'v': x}").strip() == "f = lambda x: {'v': x}"


def test_slices_and_annotations_keep_their_colons():
    assert py("y = xs[1:2]").strip() == "y = xs[1:2]"
    assert py("count: int = 0").strip() == "count: int = 0"


def test_while_true_is_a_block():
    assert py("while True { break }") == "while True:\n    break\n"


def test_is_none_header():
    assert py("if x is None { pass }") == "if x is None:\n    pass\n"


def test_try_except_finally():
    out = py(
        """
        try {
            risky()
        } except ValueError as e {
            handle(e)
        } except {
            raise
        } finally {
            done()
        }
        """
    )
    assert out == (
        "try:\n    risky()\n"
        "except ValueError as e:\n    handle(e)\n"
        "except:\n    raise\n"
        "finally:\n    done()\n"
    )


def test_match_statement_with_mapping_pattern():
    out = py(
        """
        match cmd {
            case {"op": op} { run(op) }
            case _ { fail() }
        }
        """
    )
    assert out == (
        'match cmd:\n'
        '    case {"op": op}:\n        run(op)\n'
        '    case _:\n        fail()\n'
    )


def test_ternary_else_is_not_a_block():
    assert py("x = a if b else {'k': 1}").strip() == "x = a if b else {'k': 1}"


def test_decorators_and_async():
    out = py(
        """
        @retry(3)
        async def fetch(url) {
            async with session() as s {
                return await s.get(url)
            }
        }
        """
    )
    assert "async def fetch(url):" in out
    assert "async with session() as s:" in out


def test_multiple_statements_on_one_line():
    assert py("a = 1; b = 2").strip() == "a = 1; b = 2"


def test_line_map_points_back_at_pyra_lines():
    source = "def f() {\n    raise ValueError\n}\n"
    unit = transpile(source, "t.pa")
    assert unit.python_source == "def f():\n    raise ValueError\n"
    assert unit.pyra_line(1) == 1
    assert unit.pyra_line(2) == 2


def test_line_map_survives_one_line_blocks():
    unit = transpile("if a { b() }\nc()\n", "t.pa")
    # `b()` is generated on its own Python line but came from Pyra line 1.
    assert unit.pyra_line(2) == 1
    assert unit.pyra_line(3) == 2


def test_python_style_colon_is_rejected():
    with pytest.raises(PyraSyntaxError) as info:
        to_python("def f():\n    return 1\n")
    assert "':'" in info.value.message


def test_missing_brace_is_rejected():
    with pytest.raises(PyraSyntaxError) as info:
        to_python("if x\n    y()\n")
    assert "expected '{'" in info.value.message


def test_unclosed_brace_is_rejected():
    with pytest.raises(PyraSyntaxError) as info:
        to_python("def f() {\n    return 1\n")
    assert "unclosed" in info.value.message


def test_unmatched_closing_brace_is_rejected():
    with pytest.raises(PyraSyntaxError):
        to_python("x = 1 }\n")


def test_mismatched_bracket_is_rejected():
    with pytest.raises(PyraSyntaxError):
        to_python("x = (1]\n")
