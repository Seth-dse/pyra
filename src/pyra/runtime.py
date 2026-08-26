"""Executing Pyra code, and reporting errors in terms of the ``.pa`` source.

Because Pyra runs as generated Python, an unhandled exception would normally
point at line numbers in code the author never wrote.  Every compilation is
therefore recorded in a registry, and this module renders tracebacks by
translating each frame back through the source map.
"""

from __future__ import annotations

import builtins
import os
import sys
import traceback
import types

from .errors import PyraSyntaxError
from .transpiler import Transpiled, transpile

#: Absolute path of the Pyra package, used to hide our own frames.
_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))

#: Maps a compiled filename to the source map produced for it.
_REGISTRY: dict[str, Transpiled] = {}


def register(unit: Transpiled) -> None:
    """Record a compilation unit so tracebacks can be translated."""
    _REGISTRY[unit.filename] = unit
    _REGISTRY[os.path.abspath(unit.filename)] = unit


def lookup(filename: str) -> Transpiled | None:
    return _REGISTRY.get(filename) or _REGISTRY.get(os.path.abspath(filename))


# --------------------------------------------------------------------------
# Compilation
# --------------------------------------------------------------------------


def compile_pyra(source: str, filename: str, mode: str = "exec", optimize: int = -1):
    """Transpile and compile Pyra source, reporting errors at Pyra positions."""
    unit = transpile(source, filename)
    register(unit)
    try:
        return compile(
            unit.python_source, filename, mode, dont_inherit=True, optimize=optimize
        )
    except SyntaxError as exc:
        raise _translate_syntax_error(exc, unit) from None


def _translate_syntax_error(exc: SyntaxError, unit: Transpiled) -> PyraSyntaxError:
    """Re-point a Python SyntaxError at the Pyra line that produced it."""
    py_line = exc.lineno or 1
    pyra_line = unit.pyra_line(py_line)
    text = unit.pyra_source_line(pyra_line)
    col = 0
    if exc.offset and exc.text:
        # Columns rarely survive the transform; fall back to the indentation.
        col = max(0, min(len(text), exc.offset - 1))
        col = max(col, len(text) - len(text.lstrip()))
    return PyraSyntaxError(
        exc.msg or "invalid syntax",
        filename=unit.filename,
        line=pyra_line,
        col=col,
        text=text,
        hint="this was reported by the Python backend on the generated code",
    )


# --------------------------------------------------------------------------
# Traceback translation
# --------------------------------------------------------------------------


def format_pyra_exception(exc_type, exc, tb) -> str:
    """Format an exception with every Pyra frame mapped back to ``.pa`` lines."""
    if isinstance(exc, PyraSyntaxError):
        return exc.render() + "\n"

    chunks: list[str] = []
    _format_chain(exc_type, exc, tb, chunks, set())
    return "".join(chunks)


def _format_chain(exc_type, exc, tb, chunks: list[str], seen: set[int]) -> None:
    if exc is not None and id(exc) in seen:
        return
    if exc is not None:
        seen.add(id(exc))

    cause = getattr(exc, "__cause__", None)
    context = getattr(exc, "__context__", None)
    suppress = getattr(exc, "__suppress_context__", False)

    if cause is not None:
        _format_chain(type(cause), cause, cause.__traceback__, chunks, seen)
        chunks.append(
            "\nThe above exception was the direct cause of "
            "the following exception:\n\n"
        )
    elif context is not None and not suppress:
        _format_chain(type(context), context, context.__traceback__, chunks, seen)
        chunks.append(
            "\nDuring handling of the above exception, "
            "another exception occurred:\n\n"
        )

    frames = _translate_frames(tb)
    if frames:
        chunks.append("Traceback (most recent call last):\n")
        chunks.extend(frames)
    chunks.extend(traceback.format_exception_only(exc_type, exc))


def _translate_frames(tb) -> list[str]:
    out: list[str] = []
    for frame, lineno in traceback.walk_tb(tb):
        filename = frame.f_code.co_filename
        if os.path.dirname(os.path.abspath(filename)) == _PACKAGE_DIR:
            continue  # hide the interpreter's own plumbing
        name = frame.f_code.co_name
        unit = lookup(filename)
        if unit is not None:
            pyra_line = unit.pyra_line(lineno)
            text = unit.pyra_source_line(pyra_line).strip()
            out.append(f'  File "{filename}", line {pyra_line}, in {name}\n')
            if text:
                out.append(f"    {text}\n")
        else:
            summary = traceback.StackSummary.extract(
                iter([(frame, lineno)]), capture_locals=False
            )
            out.extend(summary.format())
    return out


def install_excepthook() -> None:
    """Route uncaught exceptions through the Pyra traceback formatter."""

    def hook(exc_type, exc, tb):
        sys.stderr.write(format_pyra_exception(exc_type, exc, tb))

    sys.excepthook = hook


# --------------------------------------------------------------------------
# Running a program
# --------------------------------------------------------------------------


def run_path(path: str, argv: list[str] | None = None) -> int:
    """Execute a ``.pa`` file as ``__main__``.  Returns a process exit code."""
    from .importer import install

    install()
    path = os.path.abspath(path)
    with open(path, "r", encoding="utf-8") as fh:
        source = fh.read()

    try:
        code = compile_pyra(source, path)
    except PyraSyntaxError as exc:
        sys.stderr.write(exc.render() + "\n")
        return 1

    module = types.ModuleType("__main__")
    module.__file__ = path
    module.__builtins__ = builtins
    module.__package__ = None
    module.__spec__ = None

    saved_main = sys.modules.get("__main__")
    saved_argv = sys.argv[:]
    directory = os.path.dirname(path)
    sys.path.insert(0, directory)
    sys.modules["__main__"] = module
    sys.argv = [path] + list(argv or [])

    try:
        exec(code, module.__dict__)
        return 0
    except SystemExit as exc:
        if exc.code is None:
            return 0
        return exc.code if isinstance(exc.code, int) else 1
    except BaseException:
        sys.stderr.write(format_pyra_exception(*sys.exc_info()))
        return 1
    finally:
        sys.argv = saved_argv
        if saved_main is not None:
            sys.modules["__main__"] = saved_main
        else:
            sys.modules.pop("__main__", None)
        if sys.path and sys.path[0] == directory:
            sys.path.pop(0)
