"""Import hook that lets ``import foo`` find and compile ``foo.pa``.

Registering a loader for the ``.pa`` suffix alongside the standard ones means
Pyra modules, Pyra packages (``__init__.pa``) and ordinary Python modules can
all import one another without ceremony.
"""

from __future__ import annotations

import sys
from importlib.machinery import (
    BYTECODE_SUFFIXES,
    EXTENSION_SUFFIXES,
    SOURCE_SUFFIXES,
    ExtensionFileLoader,
    FileFinder,
    SourceFileLoader,
    SourcelessFileLoader,
)
from importlib.util import decode_source

from .errors import PyraSyntaxError

#: The file extension that makes a file a Pyra program.
PYRA_SUFFIX = ".pa"

_installed = False


class PyraLoader(SourceFileLoader):
    """A source loader that transpiles Pyra before handing code to Python."""

    def source_to_code(self, data, path, *, _optimize=-1):  # type: ignore[override]
        from .runtime import compile_pyra

        source = decode_source(data)
        try:
            return compile_pyra(source, path, "exec", optimize=_optimize)
        except PyraSyntaxError as exc:
            raise SyntaxError(exc.render()) from None

    def get_source(self, fullname):
        # Return the Pyra source; tracebacks are rendered from the source map.
        return super().get_source(fullname)


def _loader_details():
    """The standard loader table, with Pyra inserted ahead of Python."""
    return [
        (PyraLoader, [PYRA_SUFFIX]),
        (ExtensionFileLoader, list(EXTENSION_SUFFIXES)),
        (SourceFileLoader, list(SOURCE_SUFFIXES)),
        (SourcelessFileLoader, list(BYTECODE_SUFFIXES)),
    ]


def install() -> None:
    """Make ``.pa`` files importable.  Safe to call more than once."""
    global _installed
    if _installed:
        return

    hook = FileFinder.path_hook(*_loader_details())
    # Sit directly in front of the stock directory finder, leaving earlier
    # hooks (zipimport and anything a user installed) untouched.
    for index, existing in enumerate(sys.path_hooks):
        if getattr(existing, "__name__", "") == "path_hook_for_FileFinder":
            sys.path_hooks.insert(index, hook)
            break
    else:
        sys.path_hooks.append(hook)

    sys.path_importer_cache.clear()
    _installed = True


def uninstall() -> None:  # pragma: no cover - used by tests and embedders
    global _installed
    _installed = False
    sys.path_importer_cache.clear()
