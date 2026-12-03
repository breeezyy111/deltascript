# DeltaScript

A small, friendly scripting language with brace syntax, closures, string
interpolation, and a useful standard library. The interpreter is written in
plain Python with no dependencies.

```js
fn greet(name) {
    return "Hello, {name}!"
}

let people = ["Ada", "Grace", "Linus"]
for i, person in people {
    print("{i + 1}. {greet(person)}")
}

let evens = (1..=10).filter(fn(n) => n % 2 == 0)
print("evens: {evens}, total: {evens.sum()}")
```

## Getting started

Requires Python 3.10+.

```bash
python3 -m deltascript examples/hello.ds
```

```bash
python3 -m deltascript
```

The second command, with no file, starts an interactive prompt (REPL).
Type `help` there for a guide, `help("split")` to explain one function or
method, or `help([1, 2])` to see what you can do with a value.

To get a `delta` command on your PATH:

```bash
pip install -e .
```

Other options:

```bash
delta -e 'print(2 ** 10)'
```

```bash
delta script.ds arg1 arg2
```

Script arguments are available in the global `args` list.

## Browser version

`web/deltascript.html` is DeltaScript in a single web page. Double-click it
(or put it on any web host, such as GitHub Pages) and you get the same `δ>`
prompt in a browser tab. It runs the real interpreter using
[Pyodide](https://pyodide.org) (Python compiled for the browser), so the
language and commands behave exactly like the desktop version.

- **Files live in the page's storage** and are still there next time you
  open it. Press **Ctrl+O** (or the *Files* button, or type `files`) for the
  built-in file manager: upload (or drag files onto the page), download,
  create, edit (Ctrl+S saves), rename and delete.
- `encrypt`, `decrypt`, `-z erase`, `fileinfo`, `dirsize`, `run`,
  `read_file`/`write_file` and `define` all work on those files. Passwords show
  as `*`.
- **Ctrl+C** stops a running program (even `while true { }`) and keeps your
  variables. Ctrl+D ends the session; Up/Down recall earlier lines.
- Needs internet the first time (Python is about 10 MB, then cached) and a
  current browser: Chrome or Edge 137+, or a recent Firefox.
- Not available in a browser, because web pages aren't allowed to: `sleep`,
  `term`, and diagnostics about your computer (`mem`, `cpu`, `drives`, `net`,
  `procs`...). `diag` marks which ones. Functions can recurse about 400 deep
  (the desktop allows far more).

After changing anything in `deltascript/`, rebuild the page:

```bash
python web/build.py
```

## Prompt commands

At the `δ>` prompt you can also type these commands, as words with no brackets:

| Command | What it does |
|---|---|
| `help` / `help split` | Overview, or help on one topic |
| `advhelp` | Full reference: every command, keyword, function and method |
| `add 2 3.5 10` | Add numbers and print the total |
| `color red` | Color what you type and what's printed (`color` lists colors, `color reset` undoes it) |
| `clear` | Clear the screen and scrollback of this terminal tab |
| `term` | Close this terminal tab |
| `sleep` | Put the computer to sleep immediately |
| `encrypt notes.txt` | Lock a file with a password, creating `notes.txt.dsenc` |
| `decrypt notes.txt` | Unlock `notes.txt.dsenc` back into `notes.txt` |
| `-z erase notes.txt` | Empty a file (asks first; can't be undone) |
| `explain split` | Explain a word or symbol with an example that's run for real |
| `define hi print("Hi {args[0]}")` | Make your own command, then type `hi Max` |
| `undefine hi` | Delete a command you made |
| `hckdisplay` | The extreme version: faster, glitchier, with flashing red alerts. Runs until you press Ctrl-C |
| `hdisplay` / `hdisplay 30` | Movie-style "hacking" screen for 15 (or 30) seconds. Just for show: it only prints text. Ctrl-C stops it |
| `exit` | Leave DeltaScript |

Paths with spaces need quotes: `encrypt "my notes.txt"`.

### Diagnostic commands

35 commands for checking the computer and DeltaScript. Type `diag` to list
them or `diag all` for a full report. They work on Windows, macOS and Linux
using only Python's standard library; anything a computer can't report
shows as "not available".

| Area | Commands |
|---|---|
| System | `sysinfo`, `os`, `cpu`, `cpuload`, `mem`, `uptime`, `battery`, `screen`, `bench` |
| Storage | `disk [path]`, `drives`, `dirsize [folder]`, `fileinfo <file>`, `cwd` |
| Network | `hostname`, `ip`, `net`, `ping <host>`, `dns <name>`, `ports` |
| Processes & user | `procs`, `selfmem`, `whoami`, `env [name]`, `path`, `tools`, `locale`, `clock` |
| Terminal | `encoding`, `termsize`, `colortest` |
| DeltaScript | `pyinfo`, `dsinfo`, `selftest`, `diag` |

`ping` measures how long a TCP connection takes (port 443 by default),
because a normal ping needs administrator rights. `env` hides variables whose
names look secret (KEY, TOKEN, PASSWORD...) unless you ask for one by name.
If you make a variable with the same name as a command (like `let path = ...`),
typing that name alone shows your variable.

### Making your own commands

`define NAME CODE` saves a command. The words you type after its name are in
the `args` list, and if the code is an expression its value is printed:

```
δ> define double num(args[0]) * 2
δ> double 21
42
```

Start the code with `{` to write several lines:

```
δ> define countdown {
...   let n = num(args[0])
...   while n > 0 {
...     print(n)
...     n -= 1
...   }
...   print("liftoff!")
... }
δ> countdown 3
```

Type `define` alone to list your commands, `define NAME` to see one, and
`undefine NAME` to delete it. They're saved in `.deltascript/commands.json`
in your user folder (set `DELTASCRIPT_HOME` to use another folder).

### Explain

`explain` works on keywords (`explain for`), functions (`explain round`),
methods (`explain split`), symbols (`explain ..`, `explain ?`, `explain {}`),
prompt commands, and your own commands and variables.

These are prompt-only. In code, `sleep(2)` still pauses for 2 seconds, and
if you make a variable named `add` or `color`, writing `add = 5` or
`add(1, 2)` uses your variable.

Encryption uses PBKDF2-SHA256 to turn the password into keys, a BLAKE2b
stream cipher, and an HMAC-SHA256 check that catches wrong passwords and
changed files. It's built from standard parts but hasn't been independently
audited, so don't rely on it for high-stakes secrets. **A forgotten password
can't be recovered.**

## Language tour

### Basics

```js
// line comment
/* block comment */

let x = 10          // variable
const LIMIT = 100   // constant: reassigning it is an error
x += 5              // also -=, *=, /=, %=, **=
let nothing         // starts as nil
```

Statements end at a newline; `;` is optional and lets you put several on one
line. Inside `( )`, `[ ]` and `{ }` map literals, newlines are ignored, so long
expressions can wrap. A line starting with `.` continues a method chain.

### Types

| Type       | Examples                          |
|------------|-----------------------------------|
| `number`   | `42`, `3.14`, `1_000_000`, `2e-3` |
| `string`   | `"double {interpolated}"`, `'single, raw braces'` |
| `bool`     | `true`, `false`                   |
| `nil`      | `nil`                             |
| `list`     | `[1, "two", [3]]`                 |
| `map`      | `{name: "Ada", "key with space": 1, [expr]: 2}` |
| `range`    | `0..5` (0 to 4), `0..=5` (0 to 5) |
| `function` | `fn(x) => x * 2`                  |

Only `nil` and `false` are falsy. `0`, `""` and `[]` are truthy.

`/` gives a whole number when the division is exact (`6 / 2` is `3`) and a
decimal otherwise (`7 / 2` is `3.5`).

### Operators

From loosest to tightest binding:

| Operators                     | Meaning |
|-------------------------------|---------|
| `=` `+=` `-=` `*=` `/=` `%=` `**=` | assignment |
| `cond ? a : b`                | ternary |
| `or` / `\|\|`                 | logical or (returns an operand) |
| `and` / `&&`                  | logical and (returns an operand) |
| `not`                         | logical not |
| `==` `!=`                     | deep equality |
| `<` `<=` `>` `>=` `in`        | comparison, membership |
| `..` `..=`                    | ranges |
| `+` `-`                       | add / concatenate strings and lists |
| `*` `/` `%`                   | multiply (`"ab" * 3`, `[0] * 5`), divide, modulo |
| `-x` `!x`                     | negate, not |
| `**`                          | power (right-associative) |
| `f()` `a[i]` `a.b`            | call, index, field / method |

### Strings

Double-quoted strings interpolate any expression inside `{ }`:

```js
let n = 3
print("{n} squared is {n * n}")   // 3 squared is 9
print("literal brace: \{")         // escape with \{
print('single quotes: {not interpolated}')
```

Escapes: `\n \t \r \0 \\ \" \' \{ \}`.

### Control flow

```js
if score >= 90 {
    print("A")
} else if score >= 80 {
    print("B")
} else {
    print("C")
}

while running { ... }

for item in list { ... }
for i, item in list { ... }      // index and value
for key, value in map { ... }
for i in 0..10 { ... }
for ch in "text" { ... }
```

`break` and `continue` work in both kinds of loop.

### Functions

```js
fn add(a, b) {
    return a + b
}

fn square(x) => x * x            // single-expression body

let triple = fn(x) => x * 3      // anonymous function

fn make_counter() {              // closures capture variables
    let count = 0
    return fn() {
        count += 1
        return count
    }
}
```

A function without `return` returns `nil`. Calling with the wrong number of
arguments is an error.

### Errors

`throw` any value. `catch` receives the thrown value, or a message string
for built-in runtime errors.

```js
try {
    throw {code: 404, message: "not found"}
} catch err {
    print(err.code)
}

try {
    print([1, 2][5])
} catch message {
    print(message)   // index 5 out of range for list of length 2
}
```

Uncaught errors stop the program and point at the line:

```
runtime error: cannot add number and string (use str() or "{...}" interpolation to build strings)
  --> script.ds:3
   |
 3 | print(total + " points")
```

## Standard library

### Global functions

| Function | Description |
|----------|-------------|
| `help()`, `help("topic")`, `help(value)` | built-in help: overview, one topic, or what a value can do |
| `print(...)` | print values separated by spaces |
| `input(prompt?)` | read a line from the user (`nil` at end of input) |
| `len(x)` | length of a string, list, map or range |
| `type(x)` | `"number"`, `"string"`, `"bool"`, `"nil"`, `"list"`, `"map"`, `"range"`, `"function"` |
| `str(x)` / `repr(x)` | convert to a string / to a source-like string |
| `num(x)` / `int(x)` / `bool(x)` | conversions (`num("3.5")`, `int(3.9)` is `3`) |
| `list(x)` | list from a string, range or map keys |
| `range(end)`, `range(start, end, step?)` | a range |
| `abs` `floor` `ceil` `sqrt` `round(x, digits?)` | math (`round` rounds halves away from zero) |
| `min(...)` `max(...)` `sum(list)` | accept several numbers or one list |
| `random()` `random_int(lo, hi)` `choice(list)` | randomness |
| `chr(n)` `ord(c)` | character codes |
| `time()` `sleep(seconds)` | clock |
| `read_file(path)` `write_file(path, text)` | files |
| `assert(cond, message?)` | throw if `cond` is falsy |
| `exit(code?)` | stop the program |

`math` holds `pi`, `e`, `tau`, `inf`, `sin`, `cos`, `tan`, `asin`, `acos`,
`atan`, `atan2`, `hypot`, `exp`, `log`, `log10`, `log2`, plus the rounding
helpers above.

### List methods

`push(x)`, `pop()`, `insert(i, x)`, `remove_at(i)`, `remove(x)`,
`extend(list)`, `clear()`. These change the list.

`len()`, `is_empty()`, `contains(x)`, `index_of(x)`, `first()`, `last()`,
`slice(start, end?)`, `copy()`, `reverse()`, `sort(key_fn?)`, `join(sep?)`,
`sum()`, `map(fn)`, `filter(fn)`, `each(fn)`, `reduce(fn, start?)`,
`find(fn)`, `any(fn)`, `all(fn)`. These return new values. Note that
`sort()` and `reverse()` return a new list and leave the original alone.

Callbacks may take `(item)` or `(item, index)`. Ranges support the same
methods: `(1..=5).map(fn(n) => n * n)`.

### String methods

`len()`, `is_empty()`, `upper()`, `lower()`, `trim()`, `split(sep?)`,
`lines()`, `chars()`, `contains(s)`, `starts_with(s)`, `ends_with(s)`,
`index_of(s)`, `replace(old, new)`, `slice(start, end?)`, `repeat(n)`,
`reverse()`, `pad_left(width, fill?)`, `pad_right(width, fill?)`.

Strings can't be changed in place; these methods return new strings.

### Map methods

`len()`, `is_empty()`, `keys()`, `values()`, `items()`, `has(key)`,
`get(key, default?)`, `remove(key)`, `copy()`, `merge(other)`, `clear()`.

`map.field` reads a key (or `nil` if missing); a real key always wins over a
method of the same name. Reading a missing key with `map[key]` also gives `nil`.

## Project layout

```
deltascript/
  lexer.py        source text -> tokens
  parser.py       tokens -> syntax tree (Pratt parser)
  nodes.py        syntax tree node types
  interpreter.py  tree-walking evaluator, scopes, control flow
  values.py       runtime values, operators, equality, printing
  stdlib.py       built-in functions and methods
  cli.py          command line and REPL
  commands.py     prompt commands (add, color, encrypt, ...)
  help.py         help() and advhelp text
  crypto.py       file encryption
  hacker.py       the hdisplay / hckdisplay effects
  diagnostics.py  the 35 diagnostic commands
  system.py       sleep / close terminal / clear screen
  browser.py      glue for the browser version
web/              browser version: template.html + build.py -> deltascript.html
examples/         sample programs
tests/            unit tests
```

## Running the tests

```bash
python3 -m unittest discover -s tests -t .
```

## Ideas for next steps

- `import "other.ds"` modules
- default and rest parameters: `fn f(a, b = 2, ...rest)`
- classes or structs with methods
- `match` expressions
- a bytecode VM for speed
- a syntax-highlighting extension for editors
