"""Pyra -- Python's semantics, braced syntax.

Pyra keeps every rule of Python except two: block headers do not end with a
colon, and blocks are delimited by ``{`` and ``}`` instead of by indentation.
Source files use the ``.pa`` extension.

    from pyra import transpile
    print(transpile("if x { print(1) }").python_source)
"""

from .errors import PyraError, PyraSyntaxError
from .importer import install as install_import_hook
from .lexer import Token, tokenize
from .runtime import compile_pyra, format_pyra_exception, run_path
from .transpiler import Transpiled, analyse, to_python, transpile
from .version import __version__

__all__ = [
    "PyraError",
    "PyraSyntaxError",
    "Token",
    "Transpiled",
    "analyse",
    "__version__",
    "compile_pyra",
    "format_pyra_exception",
    "install_import_hook",
    "run_path",
    "to_python",
    "tokenize",
    "transpile",
]
