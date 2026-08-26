import pytest

from pyra.errors import PyraSyntaxError
from pyra.lexer import COMMENT, NAME, NUMBER, OP, STRING, tokenize


def kinds(source):
    return [(t.kind, t.value) for t in tokenize(source) if t.kind not in ("NEWLINE", "EOF")]


def test_basic_statement():
    assert kinds("x = 1") == [(NAME, "x"), (OP, "="), (NUMBER, "1")]


def test_operators_are_longest_match():
    assert kinds("a **= b") == [(NAME, "a"), (OP, "**="), (NAME, "b")]
    assert kinds("a // b") == [(NAME, "a"), (OP, "//"), (NAME, "b")]
    assert kinds("a := b") == [(NAME, "a"), (OP, ":="), (NAME, "b")]
    assert kinds("f() -> int") == [
        (NAME, "f"), (OP, "("), (OP, ")"), (OP, "->"), (NAME, "int")
    ]


@pytest.mark.parametrize(
    "literal",
    ["0xFF", "0b1010", "0o777", "1_000_000", "3.14", "1e10", "1.5e-3", "2j", ".5", "10."],
)
def test_number_literals(literal):
    assert kinds(literal) == [(NUMBER, literal)]


@pytest.mark.parametrize(
    "literal",
    ['"a"', "'a'", 'f"{x}"', "rb'\\x00'", 'r"\\d+"', "'''multi'''", '"""multi"""'],
)
def test_string_literals(literal):
    assert kinds(literal) == [(STRING, literal)]


def test_fstring_braces_stay_inside_the_token():
    assert kinds('f"a {b} {{c}}"') == [(STRING, 'f"a {b} {{c}}"')]


def test_triple_quoted_string_tracks_lines():
    tokens = tokenize('x = """a\nb\nc"""\ny = 1')
    y = [t for t in tokens if t.value == "y"][0]
    assert y.line == 4


def test_comment_is_preserved():
    assert kinds("x = 1  # note") == [
        (NAME, "x"), (OP, "="), (NUMBER, "1"), (COMMENT, "# note")
    ]


def test_line_continuation_joins_lines():
    tokens = [t for t in tokenize("a = 1 + \\\n    2") if t.kind == NUMBER]
    assert [t.value for t in tokens] == ["1", "2"]
    assert tokens[1].line == 2


def test_whitespace_before_token_is_recorded():
    tokens = tokenize("x   =  1")
    assert tokens[1].pre_ws == "   "


def test_unterminated_string_is_an_error():
    with pytest.raises(PyraSyntaxError) as info:
        tokenize('x = "oops')
    assert "unterminated" in info.value.message


def test_unexpected_character_is_an_error():
    with pytest.raises(PyraSyntaxError):
        tokenize("x = $")
