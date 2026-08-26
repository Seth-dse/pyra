# Roadmap

Pyra 0.1.0 is a complete, working language: it lexes, compiles, runs, imports,
and reports errors against `.pa` source. What follows is the order in which the
remaining work is worth doing.

## 0.1 — Foundations *(done)*

- [x] Lexer with full Python literal coverage and exact source positions
- [x] Positional brace classification (block vs dict/set)
- [x] Brace-to-indentation transpiler with a line map
- [x] Diagnostics with file/line/column, caret and hints
- [x] Tracebacks rewritten to `.pa` files and lines
- [x] Import hook for `.pa` modules and packages
- [x] `run` / `build` / `check` / `tokens` / `repl`
- [x] Test suite and CI on Linux, macOS and Windows

## 0.2 — Tooling

- [ ] `pyra fmt` — a canonical formatter. The token stream already carries
      everything needed; this is a re-emitter with a fixed brace style.
- [ ] Bytecode caching for the entry-point script. Imported `.pa` modules
      already reuse `__pycache__/*.pyc` for free, because the loader derives
      from `SourceFileLoader`; only the file passed to `pyra run` is
      re-transpiled every time.
- [ ] `pyra build --package` — compile a whole tree of `.pa` to `.py` for
      shipping to environments that do not have Pyra installed.
- [ ] A `sitecustomize` / `.pth` install option so `.pa` imports work in a
      plain `python` process without calling `install_import_hook()`.

## 0.3 — Editor support

- [ ] TextMate grammar for syntax highlighting (VS Code, Sublime, GitHub
      linguist).
- [ ] A Language Server: diagnostics from the existing checker first, then
      go-to-definition and completion by mapping positions through the line map
      into Python tooling.
- [ ] `linguist` registration so GitHub highlights `.pa` files.

## 0.4 — Debugging

- [ ] `pdb` integration that shows `.pa` source at breakpoints.
- [ ] Column-accurate mapping, not just line-accurate, so backend errors can
      place the caret exactly.
- [ ] Coverage support (`coverage.py` plugin) reporting against `.pa` lines.

## Beyond

Deliberately **out of scope** for now: changing Python's semantics. Pyra's
value proposition is that it is Python — a program's behaviour should never
depend on whether it was written in `.py` or `.pa`. Ideas that would break that
invariant belong in a different project.

Syntax-only ideas that could still be considered, in rough order of appeal:

- `//` line comments alongside `#`.
- Optional parentheses-free `if (x) { }` normalisation in the formatter.
- A `do { } while (cond)` form, which Python lacks entirely and which is pure
  sugar over `while True { ... if not cond { break } }`.
