"""The Pyra lexer.

Pyra's token set is Python's token set.  The lexer differs from
:mod:`tokenize` in one decisive way: it does **not** produce INDENT/DEDENT
tokens, because indentation carries no meaning in Pyra.  Blocks are delimited
by braces, so the lexer only has to report where every token starts and ends
and how much whitespace preceded it, which is what lets the transpiler
reproduce the author's original spacing in the generated Python.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import PyraSyntaxError

# --------------------------------------------------------------------------
# Token kinds
# --------------------------------------------------------------------------

NAME = "NAME"
NUMBER = "NUMBER"
STRING = "STRING"
OP = "OP"
COMMENT = "COMMENT"
NEWLINE = "NEWLINE"
EOF = "EOF"

#: Reserved words.  Identical to Python's, since Pyra keeps Python semantics.
KEYWORDS = frozenset(
    """
    False None True and as assert async await break class continue def del
    elif else except finally for from global if import in is lambda nonlocal
    not or pass raise return try while with yield
    """.split()
)

#: Keywords that *end* an expression rather than introduce one.  A brace after
#: one of these is a block, not a literal (``while True {``).
VALUE_KEYWORDS = frozenset({"True", "False", "None"})

#: Keywords that open a block with no header expression (``try {``).
BARE_BLOCK_KEYWORDS = frozenset({"else", "try", "finally", "except"})

#: Words that are keywords only in certain positions (PEP 634 and friends).
SOFT_KEYWORDS = frozenset({"match", "case", "type"})

#: Statement keywords that must be followed by a braced block in Pyra.
BLOCK_KEYWORDS = frozenset(
    {"if", "elif", "else", "for", "while", "def", "class", "try", "except",
     "finally", "with", "async"}
)

# --------------------------------------------------------------------------
# Regular expressions
# --------------------------------------------------------------------------

_OPERATORS = [
    # Three characters or longer first: the scanner takes the longest match.
    "**=", "//=", ">>=", "<<=", "...", "!=",
    "->", ":=", "==", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "@=",
    "&=", "|=", "^=", "<<", ">>", "**", "//",
    "+", "-", "*", "/", "%", "@", "&", "|", "^", "~", "<", ">",
    "(", ")", "[", "]", "{", "}", ",", ":", ".", ";", "=",
]
_OPERATORS.sort(key=len, reverse=True)

_STRING_PREFIX = r"(?:[rR][bB]|[bB][rR]|[rR][fF]|[fF][rR]|[rRbBuUfF])?"

_NUMBER_RE = r"""
      0[xX](?:_?[0-9a-fA-F])+
    | 0[bB](?:_?[01])+
    | 0[oO](?:_?[0-7])+
    | (?:\d(?:_?\d)*)?\.\d(?:_?\d)*(?:[eE][-+]?\d(?:_?\d)*)?[jJ]?
    | \d(?:_?\d)*\.(?!\.)(?:[eE][-+]?\d(?:_?\d)*)?[jJ]?
    | \d(?:_?\d)*(?:[eE][-+]?\d(?:_?\d)*)?[jJ]?
"""

_MASTER_RE = re.compile(
    r"""
      (?P<cont>\\\r?\n)
    | (?P<ws>[ \t\f]+)
    | (?P<comment>\#[^\r\n]*)
    | (?P<newline>\r\n|\r|\n)
    | (?P<strstart>""" + _STRING_PREFIX + r"""(?:'''|\"\"\"|'|"))
    | (?P<number>""" + _NUMBER_RE + r""")
    | (?P<name>[^\W\d]\w*)
    | (?P<op>""" + "|".join(re.escape(o) for o in _OPERATORS) + r""")
    """,
    re.VERBOSE | re.UNICODE,
)

_QUOTE_RE = re.compile(r"('''|\"\"\"|'|\")$")


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------


@dataclass(slots=True)
class Token:
    """A single lexical token, with the whitespace that preceded it."""

    kind: str
    value: str
    line: int          # 1-based line of the first character
    col: int           # 0-based column of the first character
    end_line: int      # 1-based line of the character after the token
    end_col: int       # 0-based column of the character after the token
    pre_ws: str = ""   # whitespace between the previous token and this one
    #: Set by the transpiler once a ``{``/``}`` has been classified.
    is_block: bool = False
    #: True when this token is the first token of a logical statement.
    stmt_start: bool = False

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.kind}, {self.value!r}, {self.line}:{self.col})"


# --------------------------------------------------------------------------
# The scanner
# --------------------------------------------------------------------------


def tokenize(source: str, filename: str = "<pyra>") -> list[Token]:
    """Scan ``source`` and return its tokens, ending with an ``EOF`` token.

    Blank lines and comment-only lines still emit ``NEWLINE`` so the
    transpiler can preserve the shape of the original file.
    """
    lines = source.splitlines(keepends=True)
    tokens: list[Token] = []
    pos = 0
    line = 1
    line_start = 0          # offset of the first character of the current line
    pending_ws = ""
    length = len(source)

    def src_line(n: int) -> str:
        return lines[n - 1] if 0 < n <= len(lines) else ""

    while pos < length:
        match = _MASTER_RE.match(source, pos)
        if match is None:
            col = pos - line_start
            raise PyraSyntaxError(
                f"unexpected character {source[pos]!r}",
                filename=filename,
                line=line,
                col=col,
                text=src_line(line),
            )

        kind = match.lastgroup
        text = match.group()
        col = pos - line_start

        if kind == "ws":
            pending_ws += text
            pos = match.end()
            continue

        if kind == "cont":
            # Explicit line joining: the newline is not a token.
            pos = match.end()
            line += 1
            line_start = pos
            pending_ws = ""
            continue

        if kind == "newline":
            tokens.append(Token(NEWLINE, "\n", line, col, line + 1, 0, pending_ws))
            pos = match.end()
            line += 1
            line_start = pos
            pending_ws = ""
            continue

        if kind == "comment":
            tokens.append(
                Token(COMMENT, text, line, col, line, col + len(text), pending_ws)
            )
            pos = match.end()
            pending_ws = ""
            continue

        if kind == "strstart":
            end_pos, end_line, end_line_start = _scan_string(
                source, match, line, filename, src_line, col
            )
            value = source[pos:end_pos]
            tokens.append(
                Token(
                    STRING, value, line, col,
                    end_line, end_pos - end_line_start, pending_ws,
                )
            )
            pos = end_pos
            line = end_line
            line_start = end_line_start
            pending_ws = ""
            continue

        kind_map = {"number": NUMBER, "name": NAME, "op": OP}
        tokens.append(
            Token(kind_map[kind], text, line, col, line, col + len(text), pending_ws)
        )
        pos = match.end()
        pending_ws = ""

    tokens.append(Token(NEWLINE, "\n", line, pos - line_start, line, pos - line_start))
    tokens.append(Token(EOF, "", line, pos - line_start, line, pos - line_start))
    return tokens


def _scan_string(source, match, line, filename, src_line, col):
    """Consume a string literal beginning at ``match``.

    Returns ``(end_offset, end_line, offset_of_that_line)``.
    """
    quote = _QUOTE_RE.search(match.group()).group(1)
    prefix = match.group()[: -len(quote)]
    raw = "r" in prefix or "R" in prefix
    triple = len(quote) == 3

    i = match.end()
    cur_line = line
    cur_line_start = match.start() - col
    n = len(source)

    while i < n:
        ch = source[i]
        if ch == "\\" and not raw:
            if i + 1 < n and source[i + 1] == "\n":
                cur_line += 1
                cur_line_start = i + 2
            i += 2
            continue
        if ch == "\\" and raw:
            # In a raw string a backslash still escapes the quote for the
            # purpose of finding the end of the literal.
            i += 2
            continue
        if ch == "\n":
            if not triple:
                raise PyraSyntaxError(
                    "unterminated string literal",
                    filename=filename,
                    line=line,
                    col=col,
                    text=src_line(line),
                )
            cur_line += 1
            cur_line_start = i + 1
            i += 1
            continue
        if source.startswith(quote, i):
            return i + len(quote), cur_line, cur_line_start
        i += 1

    raise PyraSyntaxError(
        "unterminated string literal",
        filename=filename,
        line=line,
        col=col,
        text=src_line(line),
        hint="did you forget a closing quote?",
    )
