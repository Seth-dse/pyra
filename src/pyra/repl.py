"""An interactive Pyra prompt."""

from __future__ import annotations

import sys
import traceback

from .errors import PyraSyntaxError
from .lexer import EOF, NEWLINE, OP, tokenize
from .runtime import format_pyra_exception, register
from .transpiler import transpile
from .version import __version__

PS1 = "pyra> "
PS2 = "  ... "


def _is_complete(source: str) -> bool:
    """True when every bracket opened in ``source`` has been closed."""
    try:
        tokens = tokenize(source, "<repl>")
    except PyraSyntaxError:
        # An unterminated string means the user is still typing.
        return False
    depth = 0
    for tok in tokens:
        if tok.kind == OP:
            if tok.value in "([{":
                depth += 1
            elif tok.value in ")]}":
                depth -= 1
    return depth <= 0


def run_repl() -> int:
    """Read, transpile, evaluate, print.  Returns a process exit code."""
    from .importer import install

    install()
    banner = f"Pyra {__version__} on Python {sys.version.split()[0]}"
    print(banner)
    print('Type "exit" or press Ctrl-D to leave.  Blocks use { }.')

    namespace: dict[str, object] = {"__name__": "__pyra_repl__"}
    buffer: list[str] = []

    while True:
        prompt = PS2 if buffer else PS1
        try:
            line = input(prompt)
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print("\nKeyboardInterrupt")
            buffer.clear()
            continue

        if not buffer and line.strip() in ("exit", "quit", "exit()", "quit()"):
            return 0

        buffer.append(line)
        source = "\n".join(buffer)

        if not _is_complete(source):
            continue
        if not source.strip():
            buffer.clear()
            continue

        buffer.clear()
        _execute(source, namespace)


def _execute(source: str, namespace: dict) -> None:
    try:
        unit = transpile(source, "<repl>")
    except PyraSyntaxError as exc:
        print(exc.render(), file=sys.stderr)
        return
    register(unit)

    python_source = unit.python_source
    try:
        try:
            code = compile(python_source, "<repl>", "single", dont_inherit=True)
        except SyntaxError:
            code = compile(python_source, "<repl>", "exec", dont_inherit=True)
    except SyntaxError:
        traceback.print_exc(limit=0)
        return

    try:
        exec(code, namespace)
    except SystemExit:
        raise
    except BaseException:
        sys.stderr.write(format_pyra_exception(*sys.exc_info()))
