# Pyra

[![CI](https://github.com/Seth-dse/pyra/actions/workflows/ci.yml/badge.svg)](https://github.com/Seth-dse/pyra/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Python's semantics. Braced syntax. `.pa` files.**

Pyra is Python with two changes to the surface grammar:

1. Block headers do **not** end with a colon.
2. Blocks are delimited by `{` and `}` instead of by indentation.

Everything else — the object model, the standard library, decorators,
comprehensions, generators, `async`/`await`, `match`, f-strings, the whole
package ecosystem — is Python's, unchanged. Pyra compiles to Python and runs on
CPython, so a Pyra program can `import requests` on Monday and be imported *by*
a Python program on Tuesday.

```pyra
# hello.pa
def greet(name) {
    return f"Hello, {name}!"
}

if __name__ == "__main__" {
    for name in ["world", "Pyra"] {
        print(greet(name))
    }
}
```

```bash
pyra run hello.pa
```

---

## Install

```bash
git clone https://github.com/Seth-dse/pyra.git
```

```bash
cd pyra && pip install -e .
```

Requires Python 3.10 or newer. No third-party dependencies.

## The command line

| Command | What it does |
| --- | --- |
| `pyra run app.pa` | Compile and execute a program |
| `pyra app.pa` | Shorthand for `pyra run` |
| `pyra build app.pa -o app.py` | Emit the generated Python |
| `pyra check src/*.pa` | Syntax-check without running |
| `pyra repl` | Interactive Pyra prompt |
| `pyra tokens app.pa` | Dump the token stream, with brace classification |

Arguments after the filename go to the program: `pyra run app.pa --verbose 3`.

## The language in one page

Anything not listed here works exactly as it does in Python.

**Colons are gone from block headers. Braces replace indentation.**

```pyra
def total(rows) {
    result = 0
    for row in rows {
        if row.valid {
            result += row.amount
        }
    }
    return result
}
```

**Indentation is free.** It carries no meaning, so you can lay code out however
you like. `pyra build` always emits properly indented Python.

**`else if` is accepted as a spelling of `elif`.** Both work.

```pyra
if n % 15 == 0 { return "FizzBuzz" }
else if n % 3 == 0 { return "Fizz" }
else { return str(n) }
```

**Braces on their own line are fine.**

```pyra
def parse(text)
{
    return text.strip()
}
```

**Colons that are not block headers are untouched** — dict literals, slices,
annotations, lambdas and `match` patterns all keep theirs.

```pyra
config: dict[str, int] = {"retries": 3}
window = data[1:9]
key = lambda item: item.name
```

**An empty block is legal** and compiles to `pass`.

```pyra
class Marker { }
```

### How `{` is disambiguated

`{` opens a block *and* opens a dict or set display, and both can appear in one
statement:

```pyra
if settings == {"retries": 3} {
    print("defaults")
}
```

Pyra resolves this positionally, the way Python distinguishes a tuple from a
parenthesised expression. A `{` is a **block** only where an expression has just
*ended* — after a name, a literal, or a closing `)`, `]`, `}`, or after a bare
`try` / `else` / `except` / `finally`. Everywhere an expression may *begin* —
after `=`, `,`, `(`, `return`, `in`, `:` — it is a **literal**. Inside brackets
it is always a literal.

This is a rule about token positions, not a heuristic, and `pyra tokens` will
show you the decision for any file.

## Errors point at your code, not the generated code

Pyra keeps a source map from every generated Python line back to the `.pa` line
that produced it, so tracebacks and syntax errors are reported in the source you
actually wrote.

```
app.pa:2:5: error: expected '{' to open the body of this `if` statement
     2 |     if x > 1
       |     ^
  hint: Pyra blocks are braced: write `if ... { ... }`
```

```
Traceback (most recent call last):
  File "app.pa", line 14, in <module>
    print(level_one())
  File "app.pa", line 2, in level_three
    return values["missing"]
KeyError: 'missing'
```

Writing Python's colon syntax by mistake gets a targeted diagnostic rather than
a confusing cascade.

## Modules

Pyra installs an import hook, so `.pa` files import each other — and import
plain Python — with no ceremony. `__init__.pa` makes a directory a package.

```pyra
# geometry.pa
PI = 3.141592653589793

def area(radius) {
    return PI * radius ** 2
}
```

```pyra
# main.pa
import json
from geometry import area

print(json.dumps({"area": round(area(2), 4)}))
```

## Embedding

```python
from pyra import transpile, install_import_hook

print(transpile("if x { print(1) }").python_source)
# if x:
#     print(1)

install_import_hook()   # now `import my_module` will find my_module.pa
```

## How it works

```
.pa source
   │
   ├─ lexer.py       tokens, with exact positions and original spacing
   ├─ transpiler.py  classify braces → synthesise indentation → line map
   ├─ runtime.py     compile, execute, translate tracebacks back to .pa
   ├─ importer.py    make `.pa` importable alongside `.py`
   └─ cli.py         run / build / check / repl / tokens
   │
   ▼
Python source ──► CPython
```

Compiling to Python source (rather than writing a new interpreter) is a
deliberate choice: it makes Pyra's semantics *exactly* Python's by construction,
gives it the entire ecosystem for free, and keeps the part we own — the
grammar — small enough to be correct.

## Examples

Everything in [`examples/`](examples) runs:

```bash
pyra run examples/classes.pa
```

- [`hello.pa`](examples/hello.pa) — functions, f-strings, `__main__`
- [`fizzbuzz.pa`](examples/fizzbuzz.pa) — `else if`, one-line blocks
- [`classes.pa`](examples/classes.pa) — dataclasses, properties, dunders, inheritance
- [`collections.pa`](examples/collections.pa) — dict/set literals next to block braces
- [`errors.pa`](examples/errors.pa) — `try`/`except`/`finally`, context managers, generators
- [`package/`](examples/package) — one `.pa` module importing another

## Development

```bash
pip install -e ".[dev]" && python -m pytest -q
```

See [`docs/LANGUAGE.md`](docs/LANGUAGE.md) for the specification and
[`docs/ROADMAP.md`](docs/ROADMAP.md) for what is planned next.

## License

MIT — see [LICENSE](LICENSE).
