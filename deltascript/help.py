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
  help("map")        map methods         help("set")     set methods
  help("modules")    json, file, folder, http, math

Prompt commands (type these at δ>, no brackets needed):
  help [topic]        this help            advhelp           everything, in detail
  add 2 3 4           add numbers          color red         change text color
  clear               clear the screen     term              close this terminal tab
  encrypt FILE        lock a file          decrypt FILE      unlock a file
  -z erase FILE       empty a file         sleep             put the computer to sleep
  explain WORD        explain + example    define NAME CODE  make your own command
  undefine NAME       delete your command  hdisplay          look like a movie hacker
  hckdisplay          ...forever, crazier  diag              35 diagnostic commands
  run FILE.ds         run a script         files             list (or manage) files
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
    ("explain <word>", "Explain a keyword, function, method, symbol, or your own command or variable, with a worked example."),
    ("define <name> <code>", "Make your own command. Typing '<name> a b' runs the code with args = [\"a\", \"b\"]. Saved for next time. 'define' alone lists yours."),
    ("undefine <name>", "Delete a command you made with define."),
    ("run <file.ds> [args]", "Run a DeltaScript file. Words after the file name go into its 'args' list."),
    ("files [folder]", "List the files here. In the browser version it opens the file manager (also Ctrl+O)."),
    ("hckdisplay", "The extreme version of hdisplay: faster, glitchier, with flashing red alerts. Runs forever until you press Ctrl-C."),
    ("hdisplay [seconds]", "Make the screen look like a movie hacker is at work (just for show; nothing real happens). Default 15 seconds; Ctrl-C stops it."),
    ("exit", "Leave DeltaScript. Ctrl-D (Mac/Linux) or Ctrl-Z then Enter (Windows) also works."),
]

PROMPT_COMMAND_DOCS = {usage.split()[0]: (usage, text) for usage, text in PROMPT_COMMANDS}


def _diagnostic_docs():
    from .diagnostics import DIAGNOSTICS
    return [(usage, text) for _, usage, text, _ in DIAGNOSTICS.values()]


for _usage, _text in _diagnostic_docs():
    PROMPT_COMMAND_DOCS.setdefault(_usage.split()[0], (_usage, _text))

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
  ??                             a unless it's nil, then b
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
    "match": ("match value { pattern => result, a | b => result, 1..10 => result, _ => otherwise }\n  match { cond => result, _ => otherwise }",
              "Pick a result by comparing a value with patterns, top to bottom. '|' means 'or', a range matches numbers inside it, '_' matches anything. With no value, each pattern is a condition. Use { } after => to run statements instead."),
    "struct": ("struct Name { field, field = default, fn method(args) { ... } }",
               "Define your own kind of value with named fields. Name(a, b) makes one; fields with defaults can be left out. Inside methods, 'self' is the value the method was called on."),
    "enum": ("enum Name { first, second, third }",
             "A fixed set of named options. Use Name.first; each has .name and .index. Name.values() lists them, and 'for x in Name' loops over them."),
    "defer": ("defer statement   defer { ... }",
              "Run something when the current function ends, even if it ends with an error. Several defers run last-first. Handy for cleanup."),
    "import": ("import \"file.ds\"   import \"folder/file.ds\" as name",
               "Run another DeltaScript file and use what it defines: import \"utils.ds\" gives you utils.add(...). Paths are relative to the importing file. Names starting with _ stay private."),
    "test": ("test \"what it checks\" { ... }",
             "A test. Normal runs skip tests; 'delta test file.ds' (or 'test file.ds' at the prompt) runs them and reports PASS/FAIL. At the prompt a test runs straight away."),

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
    "list": ("list(x)", "Make a list from a string (its letters), range, set, or map (its keys)."),
    "set": ("set()  set(list)", "A collection of unique values: duplicates are dropped. Use 'x in s', s.add(x), s.union(other) ..."),
    "assert_eq": ("assert_eq(actual, expected, message?)", "Stop with an error like 'expected 5, got 4' if the two values aren't equal. Made for tests."),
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
    "math": ("math.name", "Maths module: pi e tau inf sin cos tan asin acos atan atan2 hypot exp log log10 log2 abs floor ceil sqrt round min max clamp lerp sign"),
    "json": ("json.parse(text)  json.stringify(value, indent?)", "Turn JSON text into DeltaScript values and back."),
    "file": ("file.read  write  append  lines  exists  size  delete  copy  move", "Work with files. Try help(\"file.read\")."),
    "folder": ("folder.create  list  exists  delete  current", "Work with folders. Try help(\"folder.list\")."),
    "http": ("http.get(url, headers?)  http.post(url, body, headers?)", "Talk to websites and web APIs. Returns a map with status, ok, text, headers and json()."),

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

    # set methods
    "set.add": ("set.add(x)", "Add x (nothing happens if it's already there)."),
    "set.remove": ("set.remove(x)", "Remove x. Returns true if it was there."),
    "set.has": ("set.has(x)", "True if x is in the set (same as 'x in s')."),
    "set.len": ("set.len()", "Number of items."),
    "set.is_empty": ("set.is_empty()", "True if there are no items."),
    "set.union": ("set.union(other)", "A new set with the items of both."),
    "set.intersection": ("set.intersection(other)", "A new set with only the items in both."),
    "set.difference": ("set.difference(other)", "A new set with the items not in other."),
    "set.to_list": ("set.to_list()", "The items as a list."),
    "set.copy": ("set.copy()", "A separate copy of the set."),
    "set.clear": ("set.clear()", "Remove all items."),
}

# Functions that live inside the built-in modules.
MODULE_DOCS = {
    "json.parse": ("json.parse(text)", "Turn JSON text into maps, lists, strings, numbers, bools and nil."),
    "json.stringify": ("json.stringify(value, indent?)", "Turn a value into JSON text. Pass an indent like 2 for pretty, multi-line output. Structs become maps."),
    "file.read": ("file.read(path)", "The whole file as a string."),
    "file.write": ("file.write(path, text)", "Replace the file's contents (creates it if needed)."),
    "file.append": ("file.append(path, text)", "Add text to the end of the file (creates it if needed)."),
    "file.lines": ("file.lines(path)", "The file as a list of lines."),
    "file.exists": ("file.exists(path)", "True if the file exists."),
    "file.size": ("file.size(path)", "The file's size in bytes."),
    "file.delete": ("file.delete(path)", "Delete the file."),
    "file.copy": ("file.copy(from, to)", "Copy a file."),
    "file.move": ("file.move(from, to)", "Move or rename a file."),
    "folder.create": ("folder.create(path)", "Make a folder (and any folders above it that are missing)."),
    "folder.list": ("folder.list(path?)", "Names of the files and folders inside (default: the current folder)."),
    "folder.exists": ("folder.exists(path)", "True if the folder exists."),
    "folder.delete": ("folder.delete(path, everything?)", "Delete an empty folder. Pass true as the second value to delete it with everything inside."),
    "folder.current": ("folder.current()", "The folder you're working in."),
    "http.get": ("http.get(url, headers?)", "Fetch a web page or API. Gives {status, ok, text, headers, json()}."),
    "http.post": ("http.post(url, body, headers?)", "Send data to a website. Maps and lists are sent as JSON."),
    "math.clamp": ("math.clamp(x, low, high)", "Keep x between low and high."),
    "math.lerp": ("math.lerp(a, b, t)", "The value t of the way from a to b: lerp(0, 10, 0.25) is 2.5."),
    "math.sign": ("math.sign(x)", "-1, 0 or 1 depending on whether x is negative, zero or positive."),
}

ALIASES = {
    "&&": "and", "||": "or", "!": "not", "function": "fn", "func": "fn",
    "def": "fn", "var": "let", "elif": "if", "strings": "string",
    "lists": "list", "array": "list", "maps": "map", "dict": "map",
}

TYPE_TOPICS = {"list": "list", "string": "string", "map": "map", "range": "list", "set": "set"}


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
    if kind == "set":
        return ("Set methods (use as s.name(...)), e.g. tags.add(\"new\")\n"
                "Check membership with 'x in s'.\n\n"
                + _columns(_method_names("set"))
                + "\n\nMore: help(\"set.union\")")
    if kind == "modules":
        lines = ["Built-in modules (use as module.name(...))", ""]
        for mod in ("json", "file", "folder", "http", "math"):
            names = sorted(k.split(".", 1)[1] for k in MODULE_DOCS if k.startswith(mod + "."))
            extra = "  + pi e sin cos sqrt round ..." if mod == "math" else ""
            lines.append(f"  {mod.ljust(7)} {', '.join(names)}{extra}")
        lines.append("")
        lines.append("More: help(\"json.parse\"), help(\"file.read\"), explain http.get")
        return "\n".join(lines)
    if kind == "functions":
        names = [k for k in DOCS if "." not in k and k not in GUIDES and k not in _KEYWORDS
                 and k not in _MODULES]
        return ("Built-in functions\n\n" + _columns(names)
                + "\n\nModules: json, file, folder, http, math (help(\"modules\")). More: help(\"print\")")
    if kind == "math":
        return _entry("math")
    return None


_KEYWORDS = {
    "let", "const", "fn", "return", "if", "else", "while", "for", "in", "break",
    "continue", "try", "catch", "throw", "and", "or", "not", "true", "false", "nil",
    "match", "struct", "enum", "defer", "import", "test",
}
_MODULES = {"json", "file", "folder", "http", "math", "args"}


def topic_help(topic):
    topic = topic.strip()
    if topic == "":
        return OVERVIEW
    key = topic.lower()
    key = ALIASES.get(key, key)
    if key in GUIDES:
        return GUIDES[key]
    if key in ("list", "string", "map", "set", "functions", "math", "modules"):
        return type_help(key)
    if key in MODULE_DOCS:
        usage, text = MODULE_DOCS[key]
        return f"{usage}\n  {text}"
    if key in DOCS:
        return _entry(key)
    if key in PROMPT_COMMAND_DOCS:
        usage, text = PROMPT_COMMAND_DOCS[key]
        return f"{usage}   (prompt command)\n  {text}"
    if key.startswith("math."):
        return _entry("math")

    # A bare method name: show it for every type that has it.
    matches = [k for k in DOCS if k.endswith("." + key)]
    if matches:
        return "\n\n".join(_entry(k) for k in matches)

    candidates = (list(DOCS) + list(GUIDES) + list(MODULE_DOCS)
                  + [k.split(".", 1)[1] for k in DOCS if "." in k])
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
    functions = sorted(k for k in DOCS if "." not in k and k not in _KEYWORDS and k not in _MODULES)
    parts = [
        "DeltaScript advanced help",
        section("Prompt commands (at δ>)", PROMPT_COMMANDS),
        section("Diagnostic commands (at δ>)", _diagnostic_docs()),
        section("Terminal commands (PowerShell / cmd)", COMMAND_LINE),
        GUIDES["basics"],
        GUIDES["operators"],
        section("Keywords", docs(keywords)),
        section("Built-in functions", docs(functions)),
        section("List methods", docs(sorted(k for k in DOCS if k.startswith("list.")))),
        section("String methods", docs(sorted(k for k in DOCS if k.startswith("string.")))),
        section("Map methods", docs(sorted(k for k in DOCS if k.startswith("map.")))),
        section("Set methods", docs(sorted(k for k in DOCS if k.startswith("set.")))),
        section("Modules", [MODULE_DOCS[k] for k in MODULE_DOCS]),
    ]
    return "\n\n".join(parts)


def help_text(*args):
    if not args:
        return OVERVIEW
    value = args[0]
    if type(value) is str:
        return topic_help(value)
    return value_help(value)


# -- explain -------------------------------------------------------------

OPERATOR_DOCS = {
    "+": ("a + b", "Adds numbers, or joins two strings or two lists."),
    "-": ("a - b", "Subtracts. Put it in front of a number to make it negative."),
    "*": ("a * b", "Multiplies. A string or list times a number repeats it."),
    "/": ("a / b", "Divides. Gives a whole number when it divides exactly."),
    "%": ("a % b", "The remainder after dividing. Handy for 'is this even?'."),
    "**": ("a ** b", "Raises a to the power b."),
    "==": ("a == b", "True if both sides are equal. Lists and maps compare their contents."),
    "!=": ("a != b", "True if the two sides are different."),
    "<": ("a < b", "True if a is smaller. Works on numbers and on strings (alphabetical)."),
    ">": ("a > b", "True if a is bigger."),
    "<=": ("a <= b", "True if a is smaller or equal."),
    ">=": ("a >= b", "True if a is bigger or equal."),
    "..": ("start..end", "A range of whole numbers from start up to, but not including, end."),
    "..=": ("start..=end", "A range of whole numbers from start up to and including end."),
    "?": ("cond ? a : b", "Picks a if the condition is true, otherwise b."),
    "=>": ("fn(x) => expr", "A short function whose body is one expression."),
    "??": ("a ?? b", "Use a, unless it is nil, then use b. Unlike 'or', false and 0 are kept."),
    "...": ("fn f(...rest)   f(...list)   [...a, ...b]",
            "In a function's parameters, collects any extra arguments into a list. In a call or list, spreads a list's items out."),
    "=": ("name = value", "Changes a variable (create it first with let)."),
    "+=": ("x += n", "Shortcut for x = x + n. Also -=  *=  /=  %=  **=."),
    "//": ("// comment", "A comment: DeltaScript ignores the rest of the line."),
    "/*": ("/* comment */", "A comment that can span several lines."),
    "{}": ("\"text {expr}\"", "Inside double quotes, {...} is replaced by the value of the expression."),
    "[]": ("[a, b]   xs[i]   m[key]", "Makes a list, or reads an item by position (from 0) or by map key."),
    ".": ("value.name", "Reads a map field or calls a method."),
    ";": ("a; b", "Separates two statements on one line."),
}

EXAMPLES = {
    # keywords
    "let": 'let x = 5\nprint(x * 2)',
    "const": 'const MAX = 3\nprint(MAX + 1)',
    "fn": 'fn double(n) => n * 2\nprint(double(4))',
    "return": 'fn half(n) {\n    return n / 2\n}\nprint(half(9))',
    "if": 'let age = 20\nif age >= 18 { print("adult") } else { print("child") }',
    "else": 'let age = 9\nif age >= 18 { print("adult") } else { print("child") }',
    "while": 'let n = 1\nwhile n < 50 { n *= 3 }\nprint(n)',
    "for": 'for i, name in ["Ada", "Max"] {\n    print(i, name)\n}',
    "in": '"b" in ["a", "b", "c"]',
    "break": 'for n in 1..10 {\n    if n > 3 { break }\n    print(n)\n}',
    "continue": 'for n in 1..6 {\n    if n % 2 == 0 { continue }\n    print(n)\n}',
    "try": 'try {\n    throw "oops"\n} catch e {\n    print("caught:", e)\n}',
    "catch": 'try { [1, 2][5] } catch e { print(e) }',
    "throw": 'try { throw {code: 404} } catch e { print(e.code) }',
    "and": 'let age = 30\nage > 18 and age < 65',
    "or": 'let name = nil\nname or "anonymous"',
    "not": 'not true',
    "true": '2 > 1',
    "false": '2 < 1',
    "nil": 'let m = {a: 1}\nm.b',
    "match": 'fn grade(score) => match score {\n    100 => "perfect"\n    90..100 => "A"\n    80..90 => "B"\n    _ => "keep going"\n}\nprint(grade(100), grade(93), grade(42))',
    "struct": 'struct Player {\n    name\n    health = 100\n    fn heal(n) { self.health += n }\n}\nlet p = Player("Max")\np.health -= 30\np.heal(10)\nprint(p)',
    "enum": 'enum Direction { north, south, east, west }\nlet d = Direction.east\nprint(d, d.index)\nprint(Direction.values())',
    "defer": 'fn work() {\n    defer print("cleaned up")\n    print("working...")\n}\nwork()',
    "import": '// utils.ds contains:  fn double(n) => n * 2\nimport "utils.ds"\nprint(utils.double(4))',
    "test": 'fn add(a, b) => a + b\ntest "addition works" {\n    assert_eq(add(2, 3), 5)\n}',

    # functions
    "help": 'help("len")',
    "print": 'print("Hi", 42, [1, 2])',
    "input": 'let name = input("Name? ")\nprint("Hi {name}")',
    "len": 'len("hello")',
    "type": 'type([1, 2])',
    "str": 'str(42) + "!"',
    "repr": 'repr("hi")',
    "num": 'num("3.5") + 1',
    "int": 'int(7.9)',
    "bool": 'bool(0)',
    "list": 'list("abc")',
    "set": 'let tags = set(["game", "web", "game"])\ntags.add("app")\nprint(tags, tags.len())',
    "assert_eq": 'assert_eq(2 + 2, 4)\nprint("ok")',
    "json": 'let text = json.stringify({name: "Ada", langs: ["en", "fr"]})\nprint(text)\nprint(json.parse(text).langs[1])',
    "file": 'file.write("notes.txt", "hello")\nfile.append("notes.txt", " world")\nprint(file.read("notes.txt"), file.exists("notes.txt"))',
    "folder": 'folder.create("photos/2026")\nprint(folder.list("photos"))',
    "http": 'let r = http.get("https://example.com")\nprint(r.status, r.ok, r.text.len())',
    "range": 'list(range(0, 10, 3))',
    "abs": 'abs(-7)',
    "floor": 'floor(2.9)',
    "ceil": 'ceil(2.1)',
    "sqrt": 'sqrt(81)',
    "round": 'round(3.14159, 2)',
    "min": 'min(4, 2, 8)',
    "max": 'max([4, 2, 8])',
    "sum": 'sum([1, 2, 3])',
    "random": 'random()',
    "random_int": 'random_int(1, 6)',
    "choice": 'choice(["rock", "paper", "scissors"])',
    "chr": 'chr(65)',
    "ord": 'ord("A")',
    "time": 'let start = time()\nlet total = sum(0..100000)\nprint("took", round(time() - start, 3), "seconds")',
    "sleep": 'print("wait...")\nsleep(2)\nprint("done")',
    "read_file": 'let text = read_file("notes.txt")\nprint(text.lines().len(), "lines")',
    "write_file": 'write_file("hello.txt", "Hello!")',
    "assert": 'assert(1 + 1 == 2, "maths is broken")\nprint("all good")',
    "exit": 'if args.is_empty() {\n    print("usage: greet.ds NAME")\n    exit(1)\n}',
    "args": '// run with:  py -m deltascript greet.ds Max\nprint("Hi", args[0])',
    "math": 'math.round(math.pi, 3)',

    # list methods
    "list.push": 'let xs = [1, 2]\nxs.push(3)\nprint(xs)',
    "list.pop": 'let xs = [1, 2, 3]\nprint(xs.pop(), xs)',
    "list.insert": 'let xs = ["a", "c"]\nxs.insert(1, "b")\nprint(xs)',
    "list.remove_at": 'let xs = ["a", "b", "c"]\nprint(xs.remove_at(0), xs)',
    "list.remove": 'let xs = [1, 2, 1]\nxs.remove(1)\nprint(xs)',
    "list.extend": 'let xs = [1]\nxs.extend([2, 3])\nprint(xs)',
    "list.clear": 'let xs = [1, 2]\nxs.clear()\nprint(xs)',
    "list.len": '[1, 2, 3].len()',
    "list.is_empty": '[].is_empty()',
    "list.contains": '[1, 2, 3].contains(2)',
    "list.index_of": '["a", "b"].index_of("b")',
    "list.first": '[5, 6, 7].first()',
    "list.last": '[5, 6, 7].last()',
    "list.slice": '[10, 20, 30, 40].slice(1, 3)',
    "list.copy": 'let a = [1]\nlet b = a.copy()\nb.push(2)\nprint(a, b)',
    "list.reverse": '[1, 2, 3].reverse()',
    "list.sort": '["pear", "fig", "apple"].sort()',
    "list.join": '["a", "b", "c"].join("-")',
    "list.sum": '[1, 2, 3].sum()',
    "list.map": '[1, 2, 3].map(fn(x) => x * 10)',
    "list.filter": '[1, 2, 3, 4].filter(fn(x) => x % 2 == 0)',
    "list.each": '["a", "b"].each(fn(x) { print(x) })',
    "list.reduce": '[1, 2, 3, 4].reduce(fn(total, x) => total * x)',
    "list.find": '[3, 8, 12].find(fn(x) => x > 5)',
    "list.any": '[1, 5, 9].any(fn(x) => x > 8)',
    "list.all": '[1, 5, 9].all(fn(x) => x > 0)',

    # string methods
    "string.len": '"hello".len()',
    "string.is_empty": '"".is_empty()',
    "string.upper": '"hi".upper()',
    "string.lower": '"HI".lower()',
    "string.trim": '"   hi   ".trim()',
    "string.split": '"a,b,c".split(",")',
    "string.lines": '"one\\ntwo".lines()',
    "string.chars": '"hey".chars()',
    "string.contains": '"hello".contains("ell")',
    "string.starts_with": '"hello".starts_with("he")',
    "string.ends_with": '"hello".ends_with("lo")',
    "string.index_of": '"hello".index_of("l")',
    "string.replace": '"hello".replace("l", "L")',
    "string.slice": '"hello".slice(1, 4)',
    "string.repeat": '"ab".repeat(3)',
    "string.reverse": '"hello".reverse()',
    "string.pad_left": '"7".pad_left(3, "0")',
    "string.pad_right": '"hi".pad_right(5, ".")',

    # map methods
    "map.len": 'let m = {a: 1, b: 2}\nm.len()',
    "map.is_empty": 'let m = {}\nm.is_empty()',
    "map.keys": 'let m = {a: 1, b: 2}\nm.keys()',
    "map.values": 'let m = {a: 1, b: 2}\nm.values()',
    "map.items": 'let m = {a: 1, b: 2}\nm.items()',
    "map.has": 'let m = {a: 1}\nm.has("a")',
    "map.get": 'let m = {a: 1}\nm.get("z", 0)',
    "map.remove": 'let m = {a: 1, b: 2}\nm.remove("a")\nm',
    "map.copy": 'let a = {x: 1}\nlet b = a.copy()\nb.x = 99\nprint(a, b)',
    "map.merge": 'let m = {a: 1}\nm.merge({b: 2})',
    "map.clear": 'let m = {a: 1}\nm.clear()\nm',

    # set methods
    "set.add": 'let s = set([1, 2])\ns.add(3)\ns.add(1)\nprint(s)',
    "set.remove": 'let s = set([1, 2])\nprint(s.remove(1), s)',
    "set.has": 'set(["a", "b"]).has("b")',
    "set.len": 'set([1, 1, 2]).len()',
    "set.is_empty": 'set().is_empty()',
    "set.union": 'set([1, 2]).union([2, 3])',
    "set.intersection": 'set([1, 2, 3]).intersection([2, 3, 4])',
    "set.difference": 'set([1, 2, 3]).difference([2])',
    "set.to_list": 'set("hello").to_list()',
    "set.copy": 'let a = set([1])\nlet b = a.copy()\nb.add(2)\nprint(a, b)',
    "set.clear": 'let s = set([1, 2])\ns.clear()\nprint(s)',

    # module functions
    "json.parse": 'json.parse("[1, 2, \\{\\"ok\\": true}]")',
    "json.stringify": 'json.stringify({name: "Ada", age: 36})',
    "math.clamp": 'math.clamp(150, 0, 100)',
    "math.lerp": 'math.lerp(0, 10, 0.25)',
    "math.sign": 'math.sign(-7)',

    # operators
    "+": '"ab" + "cd"',
    "-": '10 - 4',
    "*": '"ha" * 3',
    "/": '7 / 2',
    "%": '10 % 3',
    "**": '2 ** 10',
    "==": '[1, 2] == [1, 2]',
    "!=": '1 != 2',
    "<": '"apple" < "banana"',
    ">": '5 > 3',
    "<=": '3 <= 3',
    ">=": '2 >= 3',
    "..": 'list(1..4)',
    "..=": 'list(1..=4)',
    "?": 'let age = 20\nage >= 18 ? "adult" : "child"',
    "=>": 'let square = fn(x) => x * x\nsquare(5)',
    "??": 'let name = nil\nlet shown = false\nprint(name ?? "anonymous", shown ?? true, shown or true)',
    "...": 'fn total(...nums) => nums.sum()\nlet more = [4, 5]\nprint(total(1, 2), total(...more), [0, ...more, 6])',
    "=": 'let x = 1\nx = 2\nx',
    "+=": 'let score = 5\nscore += 3\nscore',
    "//": '// this line is ignored\nprint("hi")  // so is this part',
    "/*": '/* ignored\n   too */\nprint("hi")',
    "{}": 'let name = "Max"\n"Hi {name}, 2 + 2 is {2 + 2}"',
    "[]": '["a", "b", "c"][1]',
    ".": 'let p = {name: "Ada"}\np.name',
    ";": 'let a = 1; let b = 2; a + b',
}

# Examples that would wait for typing, touch files, pause, or quit: shown but not run.
NO_RUN = {"input", "sleep", "read_file", "write_file", "exit", "args", "help", "import",
          "file", "folder", "http"}

KIND = {"list": "list method", "string": "string method", "map": "map method", "set": "set method"}


def run_example(code):
    """Run example code in a fresh interpreter; return its output lines."""
    import io
    from .errors import DeltaError
    from .interpreter import _NOTHING, Interpreter
    from .values import repr_value

    out = io.StringIO()
    try:
        value = Interpreter(out=out).run_repl(code)
    except DeltaError as err:
        return [f"error: {err.message}"]
    lines = out.getvalue().splitlines()
    if value is not _NOTHING and (value is not None or not lines):
        lines.append(repr_value(value))
    return lines


def _example_block(key):
    code = EXAMPLES.get(key)
    if code is None:
        return ""
    indent = lambda text: "\n".join("    " + line for line in text.splitlines())
    text = "\n\n  Example:\n" + indent(code)
    if key not in NO_RUN:
        text += "\n  Result:\n" + indent("\n".join(run_example(code)))
    return text


def _explain_entry(key, label, usage, text):
    return f"{label}\n  {usage}\n  {text}{_example_block(key)}"


def _describe_value(name, value):
    if isinstance(value, DSFunction):
        params = ", ".join(value.params)
        return (f"{name}  (your function)\n  {name}({params})\n"
                f"  A function you made. It takes {len(value.params)} input(s).")
    from .values import repr_value
    shown = repr_value(value)
    if len(shown) > 200:
        shown = shown[:200] + "..."
    return f"{name}  (your variable)\n  A {type_name(value)}: {shown}"


def explain_text(word, interp=None, user_commands=None, prompt_commands=None):
    """A short explanation of one DeltaScript word, with a worked example."""
    word = word.strip()
    if not word:
        return "usage: explain <word>     e.g.  explain split   explain for   explain +"
    key = word.lower() if word.isidentifier() else word
    key = ALIASES.get(key, key)
    user_commands = user_commands or {}
    prompt_commands = PROMPT_COMMAND_DOCS if prompt_commands is None else prompt_commands

    if word in user_commands:
        code = "\n".join("    " + line for line in user_commands[word].splitlines())
        return f"{word}  (your command, made with define)\n  Runs this code (the words after it are in 'args'):\n{code}"

    if interp is not None and word.isidentifier():
        env_vars = interp.globals.vars
        builtin_names = set(DOCS)
        if word in env_vars and word not in builtin_names:
            return _describe_value(word, env_vars[word])

    sections = []
    if key in OPERATOR_DOCS:
        usage, text = OPERATOR_DOCS[key]
        sections.append(_explain_entry(key, f"{key}  (operator)", usage, text))
    elif key in DOCS and "." not in key:
        usage, text = DOCS[key]
        label = "keyword" if key in _KEYWORDS else "built-in function"
        if key in _MODULES:
            label = "built-in module" if key != "args" else "built-in variable"
        sections.append(_explain_entry(key, f"{key}  ({label})", usage, text))
    elif key in MODULE_DOCS:
        usage, text = MODULE_DOCS[key]
        sections.append(_explain_entry(key, f"{key}  (function in the {key.split('.')[0]} module)", usage, text))
    elif key.startswith("math.") and key[5:].isidentifier():
        usage, text = DOCS["math"]
        sections.append(_explain_entry("math", "math  (built-in module)", usage, text))

    for doc_key in list(DOCS) + list(MODULE_DOCS):
        if doc_key in MODULE_DOCS and doc_key.split(".", 1)[1] == key:
            usage, text = MODULE_DOCS[doc_key]
            sections.append(_explain_entry(doc_key, f"{doc_key}  (function in the {doc_key.split('.')[0]} module)",
                                           usage, text))
            continue
        if doc_key in MODULE_DOCS:
            continue
        if "." in doc_key and (doc_key.split(".", 1)[1] == key or doc_key == key):
            kind = KIND[doc_key.split(".", 1)[0]]
            usage, text = DOCS[doc_key]
            sections.append(_explain_entry(doc_key, f"{doc_key.split('.', 1)[1]}  ({kind})", usage, text))

    if key in prompt_commands:
        usage, text = prompt_commands[key]
        sections.append(f"{key}  (prompt command, type it at δ>)\n  {usage}\n  {text}")

    if sections:
        return "\n\n".join(sections)

    if key in ("string", "map", "set"):
        return f"{key}  (type)\n  Type 'help {key}' to see what you can do with it."
    if key in ("number", "bool", "range", "function"):
        return f"{key}  (type)\n  Type 'help basics' to read about types."

    candidates = (list(DOCS) + list(OPERATOR_DOCS) + list(user_commands) + list(prompt_commands)
                  + [k.split(".", 1)[1] for k in DOCS if "." in k])
    close = difflib.get_close_matches(key, candidates, n=3, cutoff=0.6)
    hint = f" Did you mean {', '.join(repr(c) for c in close)}?" if close else ""
    return f"I don't know '{word}'.{hint}\nType 'help' to see what's available."
