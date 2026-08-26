"""Error types for the Pyra toolchain."""

from __future__ import annotations


class PyraError(Exception):
    """Base class for every error raised by Pyra itself."""


class PyraSyntaxError(PyraError):
    """A syntax error detected while lexing or transpiling Pyra source.

    Carries enough position information to render a caret-style diagnostic
    pointing at the offending column of the original ``.pa`` file.
    """

    def __init__(
        self,
        message: str,
        *,
        filename: str = "<pyra>",
        line: int = 0,
        col: int = 0,
        text: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.filename = filename
        self.line = line
        self.col = col
        self.text = text
        self.hint = hint

    def render(self) -> str:
        """Format the error the way the CLI reports it."""
        out = [f"{self.filename}:{self.line}:{self.col + 1}: error: {self.message}"]
        if self.text is not None:
            stripped = self.text.rstrip("\n")
            out.append(f"  {self.line:>4} | {stripped}")
            out.append(f"       | {' ' * self.col}^")
        if self.hint:
            out.append(f"  hint: {self.hint}")
        return "\n".join(out)

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.render()
