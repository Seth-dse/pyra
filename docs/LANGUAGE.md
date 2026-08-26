# The Pyra Language

Version 0.1.0

Pyra is defined by difference: it is Python, with a modified block grammar.
This document specifies precisely what differs. Anything this document does not
mention behaves exactly as the corresponding Python construct does, because it
*is* that construct after compilation.

---

## 1. Source files

A Pyra source file uses the extension **`.pa`** and is UTF-8 encoded.

Pyra files may import Python modules, Python files may import Pyra modules
(once the import hook is installed), and both may live in the same package.

## 2. Lexical structure

Pyra's tokens are Python's tokens: names, numbers, strings, operators and
comments, with identical spelling.

- All Python numeric literal forms are supported, including `0x`/`0o`/`0b`
  bases, underscores as digit separators, exponents and the `j` suffix.
- All Python string forms are supported, including the `r`, `b`, `u` and `f`
  prefixes in any legal combination, and triple-quoted strings.
- Comments begin with `#` and run to the end of the line.
- A backslash at the end of a line joins it to the next.

**Indentation is not significant.** The lexer produces no `INDENT` or `DEDENT`
tokens. Leading whitespace is free formatting; the compiler generates correct
Python indentation on your behalf.

Newlines terminate statements at statement level and are ignored inside
brackets, exactly as in Python.

## 3. Statements and blocks

### 3.1 No colon

A block header never ends with `:`. Writing one is a syntax error with a
dedicated diagnostic.

```pyra
def f(x) {          # correct
def f(x): {         # error: Pyra does not use ':' to open a block
def f(x):           # error: Pyra does not end block headers with ':'
```

### 3.2 Braces delimit blocks

Every compound statement takes a braced body. The statements that require one:

`if`, `elif`, `else`, `for`, `while`, `def`, `class`, `try`, `except`,
`finally`, `with`, and their `async` forms.

```pyra
while queue {
    item = queue.pop()
    handle(item)
}
```

The opening brace may appear at the end of the header line or on the line that
follows it. Both styles compile identically.

```pyra
if ready { go() }

if ready
{
    go()
}
```

### 3.3 Empty blocks

An empty block is legal and compiles to `pass`. A block containing only
comments is also empty for this purpose.

```pyra
class Sentinel { }

def todo() {
    # later
}
```

### 3.4 `else if`

`else if` is accepted as an alternative spelling of `elif` and compiles to it.
`elif` remains available and is the canonical form.

### 3.5 Statement separators

A newline ends a statement. A `;` separates several statements on one line, as
in Python.

## 4. Braces as literals

`{` also introduces a dict display, a set display, or a dict/set comprehension.
Pyra decides which meaning applies from the position of the brace in the token
stream. The rule is total — there is no ambiguity and no lookahead needed:

A `{` is a **block brace** if and only if **all** of the following hold:

1. It is not inside `(`, `[`, or another literal `{`; **and**
2. The preceding token is one of:
   - a name that is not a reserved word (`if flag {`, `class A {`);
   - `True`, `False` or `None` (`while True {`);
   - a number or string literal;
   - a closing `)`, `]` or `}` (`def f() {`, `if d == {"a": 1} {`);
   - a bare `try`, `else`, `except` or `finally` **that begins the statement**.

Otherwise the `{` opens a literal. In particular it is a literal after `=`,
`,`, `(`, `[`, `return`, `yield`, `in`, `not`, `:`, any operator, at the start
of a statement, and after a statement-initial `match` or `case`.

The consequences are the ones you would want:

```pyra
config = {"retries": 3}              # literal
tags = {"a", "b"}                    # literal
squares = {n: n * n for n in ns}     # literal

if config == {"retries": 3} {        # literal, then block
    print("defaults")
}

for tag in {"a", "b"} {              # literal, then block
    print(tag)
}

match command {                      # block
    case {"op": op} {                # literal, then block
        run(op)
    }
}

f = lambda x: {"v": x}               # literal
```

`pyra tokens file.pa` prints the classification the compiler made for every
brace, which settles any doubt about a particular line.

## 5. Colons that remain

Only *block-header* colons are removed. Every other use of `:` is unchanged:

| Use | Example |
| --- | --- |
| Dict literal | `{"a": 1}` |
| Slice | `xs[1:9]`, `xs[::2]` |
| Annotation | `count: int = 0`, `def f(x: int) -> str` |
| Lambda | `lambda x: x + 1` |
| Walrus | `if (n := len(xs)) { ... }` |
| Format spec | `f"{value:>10.2f}"` |

## 6. Everything else

Unchanged from Python: expressions and operator precedence; the data model;
`import` semantics; comprehensions and generator expressions; decorators;
`global` / `nonlocal`; `lambda`; `yield` and `yield from`; `async def`,
`await`, `async for`, `async with`; `match` statements and all pattern forms;
exception groups and `except*`; type annotations and `type` statements;
f-strings; the standard library; and the C API.

## 7. Compilation model

Pyra compiles to Python source, which CPython then compiles to bytecode.

```
.pa → tokens → brace classification → Python source (+ line map) → code object
```

The line map records, for every generated Python line, the `.pa` line it came
from. It is used to report syntax errors from the Python backend at Pyra
positions, and to rewrite tracebacks so every frame names a `.pa` file and
line.

Because the target is Python source rather than a bespoke runtime, Pyra's
semantics are Python's by construction rather than by imitation.

## 8. Diagnostics

Pyra reports errors with a file, line, column, the offending source line, a
caret, and where possible a hint.

```
app.pa:2:5: error: expected '{' to open the body of this `if` statement
     2 |     if x > 1
       |     ^
  hint: Pyra blocks are braced: write `if ... { ... }`
```

Errors raised by Pyra itself:

| Message | Cause |
| --- | --- |
| `expected '{' to open the body of this ... statement` | A compound statement with no braced body |
| `Pyra does not end block headers with ':'` | Python's colon syntax |
| `Pyra does not use ':' to open a block` | `if x: { ... }` |
| `unclosed '{'` / `unclosed '('` | A bracket is never closed |
| `unmatched '}'` / `unmatched ')'` | A closing bracket with no opener |
| `unterminated string literal` | A string runs past the end of its line |
| `unexpected character` | A character that is not part of any token |

Errors the Python backend detects on the generated code (for example
`y = = 2`) are reported at the Pyra line that produced them, and are marked as
coming from the backend.

## 9. Grammar delta

In Python's reference grammar, every rule of the form

```
compound_stmt: HEADER ':' block
block: NEWLINE INDENT statements DEDENT | simple_stmts
```

becomes, in Pyra:

```
compound_stmt: HEADER block
block: '{' statements? '}'
```

and `INDENT` / `DEDENT` are removed from the token set. No other rule changes.
