# blood-repl

An interactive REPL for the [Blood](https://github.com/anomalyco/blood) language.
Type a line, see the result — no project, no `fn main()`, no build step.

```
$ blood-repl
blood-repl 0.1.0 (blood 0.0.19) — :help for commands, :quit to exit
blood> 2u64 + 2u64
==> 4
blood> fn sq(n: u64) -> u64 { n * n }
blood> let x: u64 = 7
blood> sq(x)
==> 49
blood> :quit
```

Unofficial community tool. Blood is early pre-alpha and its syntax changes
between releases; this was built and tested against Blood 0.0.19.

## How it works

The REPL keeps a session file (`main.blood` in a temporary folder):

- top-level items (`fn`, `struct`, `enum`, `trait`, `impl`, `type`, `const`,
  `layer`, `service`, `@derive`) are placed above `pub fn main()`; a new
  definition with the same name replaces the earlier one, while `impl` blocks
  are appended;
- `let` lines, assignments (`c = 2u64`, `c += 1`), and blocks or loops that
  assign (`if true { c = 5u64 }`, `for i in 0u64..3u64 { c += i }`) are placed
  inside `main` and persist for later inputs; a failed one is rolled back;
  expressions that return a value still print it and keep any assignment inside;
- any other line is evaluated as an expression through `dbg(expr)`, which
  prints values whose type supports `Show` (numbers, `str`, `bool`, `Vec`,
  `Option`, and structs with `@derive(Show)`);
- each input rewrites the file and calls `blood run`; Blood's warm store
  keeps a step to roughly 0.7 s.

It does not change the Blood compiler or depend on its internals — only on
`blood run`.

## Requirements

- [Blood](https://github.com/anomalyco/blood) 0.0.19+ on `PATH` (or pass
  `--blood PATH`, or set `BLOOD_BIN`)
- Python 3.9+ (standard library only)

## Install

```sh
install -m 755 blood-repl ~/.local/bin/blood-repl
```

`~/.local/bin` is usually already on `PATH`. Check with `blood-repl --help`.

## Usage

```
blood-repl [--blood PATH] [--timeout SECONDS] [--no-history]
```

- Expressions: `2u64 + 2u64`, `"hi".len()`, `Point { x: 1u64, y: 2u64 }`
- Values and updates: `let x: u64 = 7`, `x = 8u64`, `x += 1u64`
- Definitions: `fn sq(n: u64) -> u64 { n * n }`, `@derive(Show)` + `struct ...`;
  defining the same name again replaces the earlier definition
- Multi-line input: a line with an open `{`, `(`, `[` continues on the next
  line until brackets balance; a bare `@derive(...)` waits for the next line
- Commands:
  - `:help` — help
  - `:show` — print the current session as Blood code
  - `:reset` — forget everything defined so far
  - `:quit` / `:q` / `:exit` / Ctrl-D — exit

History is saved to `~/.blood-repl-history` (when Python's `readline` is
available).

## Limitations

- Blood's integer literals need a type: write `2u64 + 2u64`, not `2 + 2`;
  the REPL shows Blood's `untyped_literal` diagnostic instead of guessing.
- An expression is printed with `dbg()`, so its type needs `Show`.
- `return` is not supported in REPL inputs (only inside item definitions).
- Expressions are re-evaluated from the current definitions on every input:
  side effects inside earlier `let`, assignment, and state-changing block lines
  run again, and earlier assignments are replayed before the new expression.
- `main` does not declare `needs` services; calls such as `std.sys.Fs` need a
  program with its own `needs` clause, not the REPL.
- One-line items only per input unless brackets stay open.

## Development

```sh
python3 -m unittest discover -s tests -v
```

The tests run the real `blood` compiler (they are skipped when it is not on
`PATH`).
