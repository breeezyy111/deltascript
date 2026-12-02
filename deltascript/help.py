"""Help text for the `help()` built-in."""

import difflib

from .values import Builtin, DSFunction, type_name

OVERVIEW = """\
DeltaScript help

  help("topic")      explain a function, method or keyword, e.g. help("split")
  help(value)        what you can do with a value, e.g. help([1, 2])

Topics:
  help("basics")     variables, comments, types
  help("keywords")   let, fn, if, for, while, try ...
  help("operators")  + - * / ** == and or in .. ?:
  help("functions")  all built-in functions
  help("list")       list methods        help("string")  string methods
  help("map")        map methods         help("math")    the math module

Prompt commands (type these at δ>, no brackets needed):
  help [topic]        this help            advhelp           everything, in detail
  add 2 3 4           add numbers          color red         change text color
  clear               clear the screen     term              close this terminal tab
  encrypt FILE        lock a file          decrypt FILE      unlock a file
  -z erase FILE       empty a file         sleep             put the computer to sleep
  exit                leave DeltaScript

Run a file from your terminal (not this prompt):  py -m deltascript file.ds"""

PROMPT_COMMANDS = [
    ("help", "Show the overview. 'help split' or help(\"split\") explains one thing."),
    ("advhelp", "Show this full reference."),
    ("add <n> <n> ...", "Add numbers and print the total: add 2 3.5 10 prints 15.5."),
    ("color <name>", "Change the color of what you type and what's printed. 'color' lists colors; 'color reset' goes back to normal."),
    ("clear", "Clear the screen and the scrollback in this terminal tab."),
    ("term", "Close this terminal tab (and the shell running in it)."),
    ("sleep", "Put the computer to sleep immediately. (In code, sleep(seconds) pauses instead.)"),
    ("encrypt <file>", "Lock a file with a password. Creates <file>.dsenc and asks whether to delete the original."),
    ("decrypt <file>", "Unlock a .dsenc file with its password, restoring the original file."),
    ("-z erase <file>", "Empty a file, after asking you to confirm. Can't be undone."),
    ("exit", "Leave DeltaScript. Ctrl-D (Mac/Linux) or Ctrl-Z then Enter (Windows) also works."),
]

COMMAND_LINE = [
    ("py -m deltascript", "Start the δ> prompt."),
    ("py -m deltascript file.ds [args...]", "Run a file. Extra words go into the 'args' list."),
    ("py -m deltascript -e \"code\"", "Run one line of code."),
    ("py -m deltascript --help", "Show command-line options."),
    ("py -m deltascript --version", "Show the version."),
]

GUIDES = {
    "basics": """\
Basics

  let x = 10            a variable
  const MAX = 100       a constant (can't be reassigned)
  x += 5                also -=  *=  /=  %=  **=
  // comment            /* block comment */

  Types: number (42, 3.5), string ("hi {x}"), bool (true/false), nil,
         list ([1, 2]), map ({name: "Ada"}), range (0..5), function

  "Hello {name}"        double quotes fill in {expressions}
  'Hello {name}'        single quotes don't

  Only nil and false count as false. 0, "" and [] count as true.
  Statements end at a newline; use ; to put several on one line.""",

    "keywords": """\
Keywords

  let const fn return if else while for in break continue
  try catch throw and or not true false nil

  Try help("if"), help("for"), help("fn"), help("try") ...""",

    "operators": """\
Operators (loosest to tightest)

  =  +=  -=  *=  /=  %=  **=     assignment
  cond ? a : b                   pick a or b
  or  ||                         either (returns the first true-ish value)
  and &&                         both
  not                            opposite
  ==  !=                         equal / not equal (compares contents)
  <  <=  >  >=  in               compare; in checks membership
  ..  ..=                        ranges: 0..3 is 0,1,2   0..=3 is 0,1,2,3
  +  -                           add; + also joins strings and lists
  *  /  %                        multiply ("ab" * 2, [0] * 3), divide, remainder
  -x  !x                         negate, not
  **                             power
  f(x)  a[i]  a.b                call, index, field or method""",
}

# name -> (usage, description)
DOCS = {
    # keywords
    "let": ("let name = value", "Create a variable. 'let x' alone starts it as nil."),
    "const": ("const NAME = value", "Create a constant that can't be reassigned."),
    "fn": ("fn name(a, b) { ... }\n  fn name(a) => expr\n  let f = fn(x) => x * 2",
           "Define a function. '=> expr' is a one-expression function. Functions can be stored in variables and passed around."),
    "return": ("return value", "Leave the current function, giving back a value (nil if none)."),
    "if": ("if cond { ... } else if cond { ... } else { ... }", "Run code only when a condition is true."),
    "else": ("if cond { ... } else { ... }", "The branch that runs when the 'if' condition is false."),
    "while": ("while cond { ... }", "Repeat while a condition is true."),
    "for": ("for x in list { ... }\n  for i, x in list { ... }\n  for key, value in map { ... }\n  for i in 0..10 { ... }",
            "Loop over a list, string, map or range."),
    "in": ("x in collection", "True if x is in a list, string, map (as a key) or range. Also used in 'for'."),
    "break": ("break", "Leave the innermost loop."),
    "continue": ("continue", "Skip to the next round of the innermost loop."),
    "try": ("try { ... } catch err { ... }",
            "Run code and catch errors. 'err' is the thrown value, or a message string for built-in errors."),
    "catch": ("try { ... } catch err { ... }", "Handles errors from the 'try' block. The name is optional."),
    "throw": ("throw value", "Raise an error. Any value can be thrown, e.g. throw {code: 404}."),
    "and": ("a and b", "True if both are true. Returns a if a is false-ish, otherwise b. Also written &&."),
    "or": ("a or b", "True if either is true. Returns a if a is true-ish, otherwise b. Handy for defaults: name or \"anon\". Also written ||."),
    "not": ("not x", "The opposite: not true is false. Also written !x."),
    "true": ("true", "The bool value true."),
    "false": ("false", "The bool value false."),
    "nil": ("nil", "Means 'nothing'. Missing map keys and functions without return give nil."),

    # global functions
    "help": ("help()  help(\"topic\")  help(value)", "Show help. You're using it now."),
    "print": ("print(a, b, ...)", "Print values separated by spaces, then a new line."),
    "input": ("input(prompt?)", "Ask the user to type a line and return it as a string (nil at end of input)."),
    "len": ("len(x)", "Length of a string, list, map or range."),
    "type": ("type(x)", "Name of a value's type: \"number\", \"string\", \"bool\", \"nil\", \"list\", \"map\", \"range\", \"function\"."),
    "str": ("str(x)", "Turn any value into a string."),
    "repr": ("repr(x)", "Turn a value into a string as you'd write it in code (strings get quotes)."),
    "num": ("num(x)", "Turn a string like \"3.5\" into a number. Errors if it isn't one."),
    "int": ("int(x)", "Turn into a whole number, dropping any fraction: int(3.9) is 3."),
    "bool": ("bool(x)", "false for nil and false, true for everything else."),
    "list": ("list(x)", "Make a list from a string (its letters), range, or map (its keys)."),
    "range": ("range(end)  range(start, end)  range(start, end, step)",
              "Numbers from start up to (not including) end. range(5) is the same as 0..5."),
    "abs": ("abs(x)", "Distance from zero: abs(-3) is 3."),
    "floor": ("floor(x)", "Round down: floor(2.7) is 2."),
    "ceil": ("ceil(x)", "Round up: ceil(2.1) is 3."),
    "sqrt": ("sqrt(x)", "Square root."),
    "round": ("round(x, digits?)", "Round to the nearest whole number, or to 'digits' decimal places. Halves round away from zero."),
    "min": ("min(a, b, ...)  min(list)", "The smallest number."),
    "max": ("max(a, b, ...)  max(list)", "The largest number."),
    "sum": ("sum(list)", "Add up a list of numbers."),
    "random": ("random()", "A random decimal between 0 and 1."),
    "random_int": ("random_int(lo, hi)", "A random whole number from lo to hi, including both."),
    "choice": ("choice(list)", "A random item from a list."),
    "chr": ("chr(code)", "The character for a code: chr(65) is \"A\"."),
    "ord": ("ord(char)", "The code for a character: ord(\"A\") is 65."),
    "time": ("time()", "Seconds since 1970, as a decimal. Subtract two to time something."),
    "sleep": ("sleep(seconds)", "Pause the program."),
    "read_file": ("read_file(path)", "Read a whole text file into a string."),
    "write_file": ("write_file(path, text)", "Write a string to a file, replacing what was there."),
    "assert": ("assert(cond, message?)", "Stop with an error if cond is false."),
    "exit": ("exit(code?)", "Stop the program. A non-zero code signals failure."),
    "args": ("args", "List of the extra words given after the file name: py -m deltascript file.ds a b"),
    "math": ("math.name", "Maths module: pi e tau inf sin cos tan asin acos atan atan2 hypot exp log log10 log2 abs floor ceil sqrt round min max"),

    # list methods
    "list.push": ("list.push(x)", "Add x to the end."),
    "list.pop": ("list.pop()", "Remove and return the last item."),
    "list.insert": ("list.insert(index, x)", "Put x at a position, moving later items along."),
    "list.remove_at": ("list.remove_at(index)", "Remove and return the item at a position."),
    "list.remove": ("list.remove(x)", "Remove the first item equal to x. Returns true if one was found."),
    "list.extend": ("list.extend(other)", "Add every item from another list to the end."),
    "list.clear": ("list.clear()", "Remove all items."),
    "list.len": ("list.len()", "Number of items."),
    "list.is_empty": ("list.is_empty()", "True if there are no items."),
    "list.contains": ("list.contains(x)", "True if x is in the list."),
    "list.index_of": ("list.index_of(x)", "Position of the first x, or nil."),
    "list.first": ("list.first()", "The first item, or nil if empty."),
    "list.last": ("list.last()", "The last item, or nil if empty."),
    "list.slice": ("list.slice(start, end?)", "A new list of items from start up to (not including) end. Negative numbers count from the end."),
    "list.copy": ("list.copy()", "A separate copy of the list."),
    "list.reverse": ("list.reverse()", "A new list in reverse order (the original is unchanged)."),
    "list.sort": ("list.sort()  list.sort(fn(x) => key)", "A new sorted list (the original is unchanged). Pass a function to sort by a key."),
    "list.join": ("list.join(separator?)", "Glue items into one string: [1, 2].join(\", \") is \"1, 2\"."),
    "list.sum": ("list.sum()", "Add up the numbers."),
    "list.map": ("list.map(fn(x) => ...)", "A new list with the function applied to each item."),
    "list.filter": ("list.filter(fn(x) => cond)", "A new list of the items where the function returns true."),
    "list.each": ("list.each(fn(x) { ... })", "Call the function for each item."),
    "list.reduce": ("list.reduce(fn(total, x) => ..., start?)", "Combine all items into one value."),
    "list.find": ("list.find(fn(x) => cond)", "The first item where the function returns true, or nil."),
    "list.any": ("list.any(fn(x) => cond)", "True if the function is true for at least one item."),
    "list.all": ("list.all(fn(x) => cond)", "True if the function is true for every item."),

    # string methods
    "string.len": ("string.len()", "Number of characters."),
    "string.is_empty": ("string.is_empty()", "True for \"\"."),
    "string.upper": ("string.upper()", "UPPERCASE copy."),
    "string.lower": ("string.lower()", "lowercase copy."),
    "string.trim": ("string.trim()", "Copy without spaces or new lines at either end."),
    "string.split": ("string.split(separator?)", "Break into a list: \"a,b\".split(\",\") is [\"a\", \"b\"]. No separator splits on spaces."),
    "string.lines": ("string.lines()", "Break into a list of lines."),
    "string.chars": ("string.chars()", "A list of single characters."),
    "string.contains": ("string.contains(text)", "True if text appears in the string."),
    "string.starts_with": ("string.starts_with(text)", "True if the string begins with text."),
    "string.ends_with": ("string.ends_with(text)", "True if the string ends with text."),
    "string.index_of": ("string.index_of(text)", "Position where text first appears, or nil."),
    "string.replace": ("string.replace(old, new)", "Copy with every 'old' replaced by 'new'."),
    "string.slice": ("string.slice(start, end?)", "Part of the string from start up to (not including) end."),
    "string.repeat": ("string.repeat(n)", "The string n times over."),
    "string.reverse": ("string.reverse()", "The string backwards."),
    "string.pad_left": ("string.pad_left(width, fill?)", "Add fill (default space) on the left up to width: \"7\".pad_left(3, \"0\") is \"007\"."),
    "string.pad_right": ("string.pad_right(width, fill?)", "Add fill (default space) on the right up to width."),

    # map methods
    "map.len": ("map.len()", "Number of keys."),
    "map.is_empty": ("map.is_empty()", "True if there are no keys."),
    "map.keys": ("map.keys()", "A list of the keys."),
    "map.values": ("map.values()", "A list of the values."),
    "map.items": ("map.items()", "A list of [key, value] pairs."),
    "map.has": ("map.has(key)", "True if the key exists."),
    "map.get": ("map.get(key, default?)", "The value for key, or default (nil) if it's missing."),
    "map.remove": ("map.remove(key)", "Remove a key and return its value."),
    "map.copy": ("map.copy()", "A separate copy of the map."),
    "map.merge": ("map.merge(other)", "A new map with the other map's keys added (or replacing)."),
    "map.clear": ("map.clear()", "Remove all keys."),
}

ALIASES = {
    "&&": "and", "||": "or", "!": "not", "function": "fn", "func": "fn",
    "def": "fn", "var": "let", "elif": "if", "strings": "string",
    "lists": "list", "array": "list", "maps": "map", "dict": "map",
}

TYPE_TOPICS = {"list": "list", "string": "string", "map": "map", "range": "list"}


def _method_names(prefix):
    return [k.split(".", 1)[1] for k in DOCS if k.startswith(prefix + ".")]


def _columns(names, width=4):
    names = sorted(names)
    col = max(len(n) for n in names) + 2
    rows = [names[i:i + width] for i in range(0, len(names), width)]
    return "\n".join("  " + "".join(n.ljust(col) for n in row).rstrip() for row in rows)


def _entry(key):
    usage, text = DOCS[key]
    return f"{usage}\n  {text}"


def type_help(kind):
    if kind == "list":
        return ("List methods (use as xs.name(...)), e.g. [3, 1].sort()\n\n"
                + _columns(_method_names("list"))
                + "\n\nRanges like 0..5 have these too. More: help(\"list.map\")")
    if kind == "string":
        return ("String methods (use as s.name(...)), e.g. \"hi\".upper()\n\n"
                + _columns(_method_names("string"))
                + "\n\nMore: help(\"string.split\")")
    if kind == "map":
        return ("Map methods (use as m.name(...)), e.g. m.keys()\n"
                "Read a key with m.key or m[\"key\"]; missing keys give nil.\n\n"
                + _columns(_method_names("map"))
                + "\n\nMore: help(\"map.get\")")
    if kind == "functions":
        names = [k for k in DOCS if "." not in k and k not in GUIDES and k not in _KEYWORDS]
        return "Built-in functions\n\n" + _columns(names) + "\n\nMore: help(\"print\")"
    if kind == "math":
        return _entry("math")
    return None


_KEYWORDS = {
    "let", "const", "fn", "return", "if", "else", "while", "for", "in", "break",
    "continue", "try", "catch", "throw", "and", "or", "not", "true", "false", "nil",
}


def topic_help(topic):
    topic = topic.strip()
    if topic == "":
        return OVERVIEW
    key = topic.lower()
    key = ALIASES.get(key, key)
    if key in GUIDES:
        return GUIDES[key]
    if key in ("list", "string", "map", "functions", "math"):
        return type_help(key)
    if key in DOCS:
        return _entry(key)
    if key.startswith("math."):
        return _entry("math")

    # A bare method name: show it for every type that has it.
    matches = [k for k in DOCS if k.endswith("." + key)]
    if matches:
        return "\n\n".join(_entry(k) for k in matches)

    candidates = list(DOCS) + list(GUIDES) + [k.split(".", 1)[1] for k in DOCS if "." in k]
    close = difflib.get_close_matches(key, candidates, n=3, cutoff=0.6)
    hint = f" Did you mean {', '.join(repr(c) for c in close)}?" if close else ""
    return f"No help for {topic!r}.{hint}\nType help() for a list of topics."


def value_help(value):
    if isinstance(value, Builtin):
        if value.name in DOCS:
            return _entry(value.name)
        if value.name.startswith("math."):
            return _entry("math")
        return f"{value.name}() is a built-in function."
    if isinstance(value, DSFunction):
        name = value.name or "fn"
        return (f"{name}({', '.join(value.params)})\n"
                f"  A function you defined. It takes {len(value.params)} argument(s).")
    kind = type_name(value)
    topic = TYPE_TOPICS.get(kind)
    if topic:
        return type_help(topic)
    if type(value) is dict:
        return type_help("map")
    return f"This is a {kind}. Try help(\"basics\") or help(\"operators\")."


def advanced_help():
    def section(title, rows):
        lines = [title, "=" * len(title)]
        for usage, text in rows:
            lines.append(f"  {usage}")
            lines.append(f"      {text}")
        return "\n".join(lines)

    def docs(keys):
        return [DOCS[key] for key in keys]

    keywords = sorted(k for k in DOCS if k in _KEYWORDS)
    functions = sorted(k for k in DOCS if "." not in k and k not in _KEYWORDS)
    parts = [
        "DeltaScript advanced help",
        section("Prompt commands (at δ>)", PROMPT_COMMANDS),
        section("Terminal commands (PowerShell / cmd)", COMMAND_LINE),
        GUIDES["basics"],
        GUIDES["operators"],
        section("Keywords", docs(keywords)),
        section("Built-in functions", docs(functions)),
        section("List methods", docs(sorted(k for k in DOCS if k.startswith("list.")))),
        section("String methods", docs(sorted(k for k in DOCS if k.startswith("string.")))),
        section("Map methods", docs(sorted(k for k in DOCS if k.startswith("map.")))),
    ]
    return "\n\n".join(parts)


def help_text(*args):
    if not args:
        return OVERVIEW
    value = args[0]
    if type(value) is str:
        return topic_help(value)
    return value_help(value)
