"""Brace-to-indentation transpiler.

The transpiler consumes the token stream produced by :mod:`pyra.lexer` and
emits ordinary Python source, together with a line map so that any position in
the generated Python can be traced back to the ``.pa`` file it came from.

Two problems make this less trivial than a search-and-replace:

1. ``{`` is overloaded.  It opens a block (``if x { ... }``) but it also opens
   a dict or set display (``{"a": 1}``), and both can appear in the same
   statement: ``if d == {"a": 1} { ... }``.  We resolve the ambiguity from the
   preceding token, which tells us whether the parser is at a position where an
   expression may *start* (literal) or has just *ended* (block).

2. Statement boundaries no longer follow indentation, so the emitter has to
   decide where Python lines begin and end, and remember the mapping.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import PyraSyntaxError
from .lexer import (
    BARE_BLOCK_KEYWORDS,
    BLOCK_KEYWORDS,
    COMMENT,
    EOF,
    KEYWORDS,
    NAME,
    NEWLINE,
    NUMBER,
    OP,
    SOFT_KEYWORDS,
    STRING,
    Token,
    VALUE_KEYWORDS,
    tokenize,
)

_OPENERS = {"(": ")", "[": "]"}
_CLOSERS = {")": "(", "]": "["}

INDENT_UNIT = "    "


@dataclass(slots=True)
class Transpiled:
    """The result of compiling one Pyra source file to Python."""

    filename: str
    pyra_source: str
    python_source: str
    #: ``line_map[i]`` is the 1-based Pyra line that produced Python line ``i + 1``.
    line_map: list[int] = field(default_factory=list)

    def pyra_line(self, python_line: int) -> int:
        """Translate a 1-based Python line number back to a Pyra line number."""
        if 1 <= python_line <= len(self.line_map):
            return self.line_map[python_line - 1]
        return python_line

    def pyra_source_line(self, pyra_line: int) -> str:
        lines = self.pyra_source.splitlines()
        if 1 <= pyra_line <= len(lines):
            return lines[pyra_line - 1]
        return ""


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------


def analyse(source: str, filename: str = "<pyra>") -> list[Token]:
    """Tokenize ``source`` and classify every brace, without emitting Python.

    Useful for tooling -- editors, linters and ``pyra tokens`` -- that needs to
    know which braces are blocks.
    """
    tokens = tokenize(source, filename)
    lines = source.splitlines()

    def src_line(n: int) -> str:
        return lines[n - 1] if 0 < n <= len(lines) else ""

    _merge_else_if(tokens)
    _analyse(tokens, filename, src_line)
    return tokens


def transpile(source: str, filename: str = "<pyra>") -> Transpiled:
    """Compile Pyra ``source`` into equivalent Python source."""
    tokens = analyse(source, filename)
    python_source, line_map = _emit(tokens)
    return Transpiled(filename, source, python_source, line_map)


def to_python(source: str, filename: str = "<pyra>") -> str:
    """Convenience wrapper returning just the generated Python source."""
    return transpile(source, filename).python_source


# --------------------------------------------------------------------------
# Pass 1: rewrite ``else if`` into ``elif``
# --------------------------------------------------------------------------


def _merge_else_if(tokens: list[Token]) -> None:
    """Allow C-style ``} else if x {`` as a spelling of ``elif``."""
    result: list[Token] = []
    prev_significant: Token | None = None
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if (
            tok.kind == NAME
            and tok.value == "else"
            and _starts_statement(prev_significant)
        ):
            j = i + 1
            while j < len(tokens) and tokens[j].kind in (COMMENT, NEWLINE):
                j += 1
            if j < len(tokens) and tokens[j].kind == NAME and tokens[j].value == "if":
                tok.value = "elif"
                tok.end_col = tok.col + 4
                result.append(tok)
                prev_significant = tok
                # Drop the ``if`` and anything purely cosmetic in between.
                i = j + 1
                continue
        result.append(tok)
        if tok.kind != COMMENT:
            prev_significant = tok
        i += 1
    tokens[:] = result


def _starts_statement(prev: Token | None) -> bool:
    if prev is None:
        return True
    if prev.kind == NEWLINE:
        return True
    return prev.kind == OP and prev.value in (";", "{", "}")


# --------------------------------------------------------------------------
# Pass 2: classify braces and validate block structure
# --------------------------------------------------------------------------


def _analyse(tokens: list[Token], filename: str, src_line) -> None:
    stack: list[tuple[str, Token]] = []
    prev: Token | None = None
    stmt_start = True
    pending_block: Token | None = None

    def fail(msg, tok, hint=None):
        raise PyraSyntaxError(
            msg, filename=filename, line=tok.line, col=tok.col,
            text=src_line(tok.line), hint=hint,
        )

    for index, tok in enumerate(tokens):
        if tok.kind == COMMENT:
            continue

        at_stmt_level = not stack or stack[-1][0] == "block"

        if tok.kind == NEWLINE:
            if at_stmt_level:
                if pending_block is not None:
                    following = _next_significant(tokens, index)
                    if following is not None and following.value == "{":
                        # Allman style: the brace opens on the next line, so
                        # the statement is not finished after all.
                        continue
                    _fail_missing_brace(pending_block, prev, filename, src_line)
                stmt_start = True
                prev = tok
            continue

        if tok.kind == EOF:
            if stack:
                kind, opener = stack[-1]
                label = "{" if kind in ("block", "dict") else opener.value
                fail(f"unclosed {label!r}", opener)
            if pending_block is not None:
                _fail_missing_brace(pending_block, prev, filename, src_line)
            continue

        if stmt_start and at_stmt_level:
            tok.stmt_start = True
            stmt_start = False
            if tok.kind == NAME and tok.value in BLOCK_KEYWORDS:
                pending_block = tok

        if tok.kind == OP:
            value = tok.value
            if value in _OPENERS:
                stack.append((value, tok))
                prev = tok
                continue
            if value in _CLOSERS:
                if not stack or stack[-1][0] != _CLOSERS[value]:
                    fail(f"unmatched {value!r}", tok)
                stack.pop()
                prev = tok
                continue
            if value == "{":
                is_block = _is_block_brace(prev, at_stmt_level)
                tok.is_block = is_block
                if is_block:
                    if prev is not None and prev.kind == OP and prev.value == ":":
                        fail(
                            "Pyra does not use ':' to open a block",
                            prev,
                            hint="delete the ':' and keep the '{'",
                        )
                    pending_block = None
                    stmt_start = True
                stack.append(("block" if is_block else "dict", tok))
                prev = tok
                continue
            if value == "}":
                if not stack or stack[-1][0] not in ("block", "dict"):
                    fail("unmatched '}'", tok)
                kind, _opener = stack.pop()
                tok.is_block = kind == "block"
                if tok.is_block:
                    stmt_start = True
                prev = tok
                continue
            if value == ";" and at_stmt_level:
                stmt_start = True
                prev = tok
                continue

        prev = tok


def _next_significant(tokens: list[Token], index: int) -> Token | None:
    """The next token after ``index`` that is not a comment or newline."""
    for tok in tokens[index + 1:]:
        if tok.kind not in (COMMENT, NEWLINE):
            return tok
    return None


def _fail_missing_brace(keyword: Token, prev: Token | None, filename, src_line) -> None:
    hint = f"Pyra blocks are braced: write `{keyword.value} ... {{ ... }}`"
    if prev is not None and prev.kind == OP and prev.value == ":":
        raise PyraSyntaxError(
            "Pyra does not end block headers with ':'",
            filename=filename, line=prev.line, col=prev.col,
            text=src_line(prev.line),
            hint=f"replace the ':' with a braced block: `{keyword.value} ... {{ ... }}`",
        )
    raise PyraSyntaxError(
        f"expected '{{' to open the body of this `{keyword.value}` statement",
        filename=filename, line=keyword.line, col=keyword.col,
        text=src_line(keyword.line), hint=hint,
    )


def _is_block_brace(prev: Token | None, at_stmt_level: bool) -> bool:
    """Decide whether a ``{`` opens a block or a dict/set display.

    The rule is positional: a brace is a *block* only where an expression has
    just finished, and a *literal* everywhere an expression may begin.
    """
    if not at_stmt_level:
        return False
    if prev is None or prev.kind == NEWLINE:
        return False          # start of a statement -> a bare dict expression
    if prev.kind in (NUMBER, STRING):
        return True
    if prev.kind == NAME:
        if prev.value in KEYWORDS:
            if prev.value in VALUE_KEYWORDS:
                return True   # while True {
            if prev.value in BARE_BLOCK_KEYWORDS and prev.stmt_start:
                return True   # try {   else {   finally {   except {
            return False      # return {   in {   not {   lambda {
        if prev.value in SOFT_KEYWORDS and prev.stmt_start:
            return False      # case {"role": r} {
        return True           # if x {   class A {
    if prev.kind == OP:
        return prev.value in (")", "]", "}")
    return False


# --------------------------------------------------------------------------
# Pass 3: emit Python
# --------------------------------------------------------------------------


def _emit(tokens: list[Token]) -> tuple[str, list[int]]:
    out: list[str] = []
    line_map: list[int] = []
    indent = 0
    buf = ""
    buf_line = 0
    prev_tok: Token | None = None
    body_seen: list[bool] = []
    open_lines: list[int] = []
    expr_depth = 0        # nesting inside (), [] and dict/set displays
    just_opened = False   # last thing emitted was a block header
    content_line = 0      # source line of the most recent non-newline token

    def flush() -> None:
        nonlocal buf
        if buf.strip():
            out.append(buf.rstrip())
            line_map.append(buf_line)
        buf = ""

    def append(tok: Token, text: str | None = None, glue: bool = False) -> None:
        nonlocal buf, buf_line
        piece = tok.value if text is None else text
        if not buf:
            buf = INDENT_UNIT * indent
            if expr_depth:
                # A continuation line inside brackets: keep the author's
                # alignment on top of the block indentation.
                buf += tok.pre_ws
            buf_line = tok.line
        elif glue:
            buf = buf.rstrip()
        elif prev_tok is not None and tok.line == prev_tok.end_line:
            buf += tok.pre_ws
        else:
            buf += " "
        buf += piece

    for tok in tokens:
        if tok.kind == EOF:
            flush()
            break

        if tok.kind == NEWLINE:
            flush()
            blank_in_source = tok.line != content_line
            if blank_in_source and not just_opened and out and out[-1].strip():
                out.append("")
                line_map.append(tok.line)
            prev_tok = tok
            continue

        content_line = tok.line

        if tok.kind == OP and tok.value == "{" and tok.is_block:
            if not buf:
                # Allman style: the header was already flushed, take it back.
                while out and not out[-1].strip():
                    out.pop()
                    line_map.pop()
                if out:
                    buf = out.pop()
                    buf_line = line_map.pop()
            append(tok, ":", glue=True)
            flush()
            indent += 1
            body_seen.append(False)
            open_lines.append(tok.line)
            just_opened = True
            prev_tok = tok
            continue

        if tok.kind == OP and tok.value == "}" and tok.is_block:
            flush()
            had_body = body_seen.pop() if body_seen else True
            open_line = open_lines.pop() if open_lines else tok.line
            if not had_body:
                out.append(INDENT_UNIT * indent + "pass")
                line_map.append(open_line)
            indent -= 1
            prev_tok = tok
            continue

        if tok.kind == OP:
            if tok.value in _OPENERS or tok.value == "{":
                expr_depth += 1
            elif tok.value in _CLOSERS or tok.value == "}":
                expr_depth = max(0, expr_depth - 1)

        append(tok)
        if tok.kind != COMMENT and body_seen:
            body_seen[-1] = True
        just_opened = False
        prev_tok = tok

    flush()
    while out and not out[-1].strip():
        out.pop()
        line_map.pop()
    return "\n".join(out) + "\n", line_map
