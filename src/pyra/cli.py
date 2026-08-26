"""Command line interface for the Pyra toolchain."""

from __future__ import annotations

import argparse
import os
import sys

from .errors import PyraSyntaxError
from .transpiler import analyse, transpile
from .version import __version__

PROG = "pyra"


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _check_extension(path: str) -> None:
    if not path.endswith(".pa"):
        print(
            f"{PROG}: warning: {path} does not use the .pa extension",
            file=sys.stderr,
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Pyra: Python semantics with braced syntax (.pa files).",
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="run a .pa program")
    run.add_argument("file")
    run.add_argument("args", nargs=argparse.REMAINDER, help="arguments for the program")

    build = sub.add_parser("build", help="transpile a .pa file to Python")
    build.add_argument("file")
    build.add_argument("-o", "--output", help="write to this path instead of stdout")

    check = sub.add_parser("check", help="check .pa files for syntax errors")
    check.add_argument("files", nargs="+")

    tokens = sub.add_parser("tokens", help="dump the token stream (for debugging)")
    tokens.add_argument("file")

    sub.add_parser("repl", help="start an interactive Pyra session")

    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()

    # `pyra program.pa` is shorthand for `pyra run program.pa`.
    if argv and argv[0].endswith(".pa"):
        argv.insert(0, "run")

    args = parser.parse_args(argv)
    command = args.command or "repl"

    if command == "run":
        return cmd_run(args)
    if command == "build":
        return cmd_build(args)
    if command == "check":
        return cmd_check(args)
    if command == "tokens":
        return cmd_tokens(args)
    if command == "repl":
        from .repl import run_repl

        return run_repl()

    parser.print_help()
    return 2


def cmd_run(args) -> int:
    from .runtime import run_path

    if not os.path.exists(args.file):
        print(f"{PROG}: cannot open {args.file}: no such file", file=sys.stderr)
        return 2
    _check_extension(args.file)
    program_args = [a for a in args.args if a != "--"]
    return run_path(args.file, program_args)


def cmd_build(args) -> int:
    if not os.path.exists(args.file):
        print(f"{PROG}: cannot open {args.file}: no such file", file=sys.stderr)
        return 2
    try:
        unit = transpile(_read(args.file), args.file)
    except PyraSyntaxError as exc:
        print(exc.render(), file=sys.stderr)
        return 1

    header = (
        f"# Generated from {os.path.basename(args.file)} by pyra {__version__}.\n"
        "# Edit the .pa source, not this file.\n"
    )
    output = header + unit.python_source
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(output)
        print(f"wrote {args.output}")
    else:
        sys.stdout.write(output)
    return 0


def cmd_check(args) -> int:
    from .runtime import compile_pyra

    failures = 0
    for path in args.files:
        try:
            compile_pyra(_read(path), path)
        except PyraSyntaxError as exc:
            print(exc.render(), file=sys.stderr)
            failures += 1
        except OSError as exc:
            print(f"{PROG}: {exc}", file=sys.stderr)
            failures += 1
    if failures == 0:
        noun = "file" if len(args.files) == 1 else "files"
        print(f"{len(args.files)} {noun} ok")
    return 1 if failures else 0


def cmd_tokens(args) -> int:
    try:
        for tok in analyse(_read(args.file), args.file):
            flags = []
            if tok.is_block:
                flags.append("block")
            if tok.stmt_start:
                flags.append("stmt")
            suffix = f"  [{', '.join(flags)}]" if flags else ""
            print(f"{tok.line:>4}:{tok.col:<3} {tok.kind:<8} {tok.value!r}{suffix}")
    except PyraSyntaxError as exc:
        print(exc.render(), file=sys.stderr)
        return 1
    return 0
