# Python the way plugins write it

What a script written as ordinary Python 3 can use, and how Zen words its errors. Everything here
runs the same under `python3`, apart from the points listed last.

## Exceptions

```python
try:
    value = parse(text)
except (ValueError, KeyError) as e:
    print("bad input:", e)
except Exception:
    raise
else:
    print("fine")
finally:
    cleanup()

raise ValueError("what was wrong")      # an instance, or a class: raise ValueError
raise                                   # inside an except clause: the same exception again
```

- The builtin classes are `BaseException`, `Exception`, `ArithmeticError`, `ZeroDivisionError`,
  `OverflowError`, `AssertionError`, `AttributeError`, `EOFError`, `ImportError`,
  `ModuleNotFoundError`, `LookupError`, `IndexError`, `KeyError`, `MemoryError`, `NameError`,
  `OSError` (`IOError`, `EnvironmentError`), `FileNotFoundError`, `PermissionError`,
  `TimeoutError`, `RuntimeError`, `NotImplementedError`, `RecursionError`, `StopIteration`,
  `SyntaxError`, `TypeError`, `ValueError`, `KeyboardInterrupt`, `SystemExit`. A script can
  subclass them (`class MyError(Exception): ...`) and gets `e.args` and `str(e)`.
- A runtime error of the VM is the exception Python would raise: `1/0` is a `ZeroDivisionError`,
  `[1][5]` an `IndexError`, `int("x")` a `ValueError`, a call on `None` a `TypeError`. A native
  function picks the class by starting its message with the name: `ValueError: empty range`.
- `return`, `break` and `continue` inside a `try` with a `finally` run the `finally` first.
- A `try` costs nothing until something is raised: the compiler leaves a table of ranges in the
  function (`ObjFunc::handlers`), not instructions. `OP_RAISE` is the only new instruction.
- An exception nothing catches prints `[zen runtime error] ValueError: text` and the frames
  (`File "x.py", line 3, in f`), and the run ends.
- Errors the host forces (instruction budget, stop request, memory limit) cannot be caught by the
  script, so a `while True: try: ... except: pass` does not hold the host.
- `with a as x, b as y: ...` runs `x = a.__enter__()` and, however the block ends (end, `return`, `break`,
  `continue`, an exception), `a.__exit__(None, None, None)`; the files `open()` and `io.File` return have both
  methods (`__exit__` closes the file). Not as in Python: `__exit__` gets three `None` also when an
  exception is leaving (the exception is not passed) and what it returns does not swallow the exception;
  the name after `as` must be a plain name (no tuple, attribute or index); `with` is now a reserved word.
- A file or directory that cannot be opened is `FileNotFoundError` (reading: `open`, `io.read`, `os.listdir`, ...) or
  `OSError` (writing, `os.mkdir`, `os.remove`), so `except OSError as e:` catches it, as in Python. The messages are
  Zen's own (`File: cannot open 'x' (mode 'r')`), not `[Errno 2] ...`. A closed file is still a `RuntimeError`, not a
  `ValueError`.
- Not there: `except*`, exception chaining (`raise ... from` evaluates the cause and drops it),
  `return a, b` inside a `try` that has a `finally` (return a list).

## Functions and calls

```python
def f(a, b=2, *args, **kw): ...
f(1, 2, 3, x=4)            # kw == {"x": 4}
f(*pair, **options)        # the same, with a list and a dict
g = lambda x, k=2: x * k   # also lambda *a, **k
def h(x, *, flag=False): ... # a bare * or / is accepted; the parameters after it stay positional too
```

- Keyword arguments to a function the compiler can see are placed at compile time, as before. To
  any other (a function from another file, a variable holding one, `cls(...)`, `super().__init__(...)`)
  they travel as a dict and are matched to the parameter names when the call runs, with Python's
  messages: `f() got an unexpected keyword argument 'z'`, `f() missing 1 required positional
  argument: 'b'`, `f() got multiple values for argument 'a'`.
- A default that is not a literal (`up=(0, 1, 0)`, `rng=random`, `n=LIMIT * 2`, `c=[]`) is evaluated once,
  when the `def` runs, as in Python; `lambda x, i=i: ...` in a loop keeps each `i`.
- `*args` now works in `__init__`, and a class's methods inherit the operator methods
  (`__str__`, `__add__`, ...) of the class they extend.
- Not there: a required keyword-only parameter after one with a default, and any named parameter after `*args`
  (`def f(*words, sep="-")` is a compile error): put it before (`def f(sep, *words)`) or take it from `**kw`
  (`sep = kw.get("sep", "-")`).
- A `def` takes as many parameters and default values as it can have locals (200); a second `*name` is a
  `SyntaxError`. At most 32 defaults that are not literals, and 16 defaults in a `lambda`: more is a compile error.
- The first parameter of a method is the receiver, whatever it is called: `def __init__(s): s.x = 1`,
  `this`, `cls`, `me` all work, and `self` too. A method is always called with the object in front, so a
  method written without a receiver (`def area(w, h)` in a class, which used to mean `self` plus `w` and `h`)
  now takes `w` as the object: write `def area(self, w, h)`. The receiver takes no default and no `*`.
- `self` is only the receiver of a method: a function outside a class or a lambda cannot have a parameter called
  `self` (a compile error says so; call it `obj`).
- In a class body a name the body already defined wins over a local or a global of that name, as in Python: after
  `SIZE = 8`, `CELLS = SIZE * SIZE` is 64 and `def f(self, k=SIZE)` takes 8, whatever the global `SIZE` is. A method,
  a `lambda` and a comprehension (but for its first iterable) do not see the names of the class.
- A class is a function for a native too: `map(P, xs)`, `sorted(xs, key=P)`, `map(ValueError, texts)`.
- A class has one parent: `class C(A, B)` (mixins) is a compile error that says there is no multiple inheritance.
  A class is closed once it is defined: `A.method = f` is `RuntimeError: class 'A' is closed`, and an instance is
  not callable (`__call__` is not there: `'V' object is not callable`); give the class a method and call it.

## Assignments and expressions

- `a, *rest = seq`, `*init, last = seq`, `a, *mid, z = seq`, also with attributes and indices as targets.
- `xs += ys` on a list extends the list itself (`ys` a list or a string), so every name that holds it sees the new
  items; also `obj.items += ys` and `d[k] += ys`. Tuples are lists, so `t += (x,)` changes `t` in place too (see below).
- `s |= t`, `s &= t`, `s -= t` and `s ^= t` on a set change the set itself, as in Python: another name for it, or the caller of a
  function that got it as a parameter, sees the change. `xs.insert(i, v)` clips `i` to `[0, len]` (a negative one counts from
  the end). `xs.append(a, b)` is a `TypeError` (`xs.push(a, b)` takes several), and so is an extra argument to a builtin function
  (`abs(x, 0)`, `round(x, 1, 0)`), to the methods that take none (`s.upper(1)`, `xs.copy(9)`, `d.keys(1)`, `d.copy(5)`,
  `xs.reverse(1)`, `xs.clear(1)`, `st.copy(1)`, the `str.is*` ones) and to `xs.pop(0, 1)`, `xs.sort(1, 2)`,
  `random.randint(1, 2, 3)` and `os.getcwd(1)`. A few calls still ignore extra arguments, where Python raises `TypeError`:
  `d.clear(1)`, `st.clear(1)`, `s.strip(chars, 1)` (and `lstrip`, `rstrip`), the zen-only `len`, `size` and `sub`
  methods, `time.time(1)`, `time.sleep(0, 1)` and `json.loads(s, 1, 2)`: do not pass what the call does not take.
  `del a.b[k]` and `del a[i][j]` work.
- Annotations are read and dropped: `-> None`, `-> A | B`, `a: list[int] | None = None`, `x: int | None = 5` and
  `self.x: int = 5` (an attribute annotation needs its value). A single class name is a speed hint; a union
  (`A | B`) is not. Unary `+x` is `-(-x)`: the number itself, a `TypeError` for anything else. A backslash before
  a newline inside a string (`"a \` + newline + `b"`) continues the line, as in Python.
- `/ // % **`, `+`, `-` and unary minus on operands they do not take are a `TypeError`. A class can define
  `__truediv__` (or `__div__`), `__floordiv__`, `__mod__` and `__pow__`; there is no `__rtruediv__`, `__rfloordiv__`
  or `__rpow__`.
- `del d[k]` of a missing key is a `KeyError` and `xs.index(v)` of a missing value a `ValueError`, in both modes.
  `list.index` takes only the value, without `start`/`end`: search a slice, `xs[i:].index(v) + i`.
- `*`/`**` unpacking goes into call arguments and assignment targets only: `[0, *xs]`, `(a, *b)`, `{*s}` and
  `{**d, 'k': 1}` are compile errors that say so (`[0] + list(xs)`; `m = dict(d); m.update({'k': 1})`).
- A statement ends at the end of its line, at `;`, or at the end of its block: `x = 1 2` or `retrun x` are errors.
  A decorator takes a line of its own.
- `=`, `+=` and friends are statements: `if x = 5:`, `y = (x = 7)` or `y = x += 1` are errors. `x = y = 0` works,
  also with attributes and indices (they are assigned right to left, CPython does left to right).
- A tuple on the right of `=` takes parentheses: `t = (1, 2)`. `t = 1, 2` is a compile error that says so.
  `a, b = 1, 2` and `return a, b` work. `yield a, b` is the same error: write `yield (a, b)`.
- There is no `var`: `var x = 1`, which compiled by accident, is an error.
- The `{}` of an f-string holds one expression and nothing after it; a bare tuple (`f"{a, b}"`) is not there.
- A source file with a NUL byte does not compile. Embedding: give `Compiler::compile` and `VM::add_module_source`
  the length of the buffer to get that error; the forms that take only a C string stop at the first NUL.
- `(n := len(xs)) > 3` makes `n` a local of the function that holds it (a global at module level).
- `1_000`, `.5`, `5.`, `0o17`, `0b101`, `0xff_ff`.
- `from module import *` for a module that is a `.py` file (it already worked for native modules).

## Formatting

`f"{x:.2f}"`, `f"{n:>8,d}"`, `f"{s!r:^10}"`, `f"{x=}"`, `f"{w:{width}.{prec}f}"`, `format(x, spec)` and
`"{:>8.2f} {name}".format(x, name=n)` use one implementation of the format mini-language (fill, align,
sign, `#`, `0`, width, `,` and `_`, precision, types `b c d e E f F g G n o s x X %`). The printf form
`format("%5.2f", x)` is still there: a first argument holding a `%` is read as a printf format.

## Modules

- `import a, b` and `import a as b`.
- `module.attr = v` on an imported `.py` module works as in Python: the module's own functions see the new value
  (`m.SCALE = 5`, `m.helper = other`), and `m.counter` reads what the module's functions changed with `global counter`.
  A new attribute (`m.extra = 1`) can be read as `m.extra` but is not a name the module's code can use.
- `os.path` exists (`exists`, `isfile`, `isdir`, `join`, `basename`, `dirname`, `splitext`, and `ext`, `stem`, `isabs`,
  `norm` of the `path` module); `import os.path`, `import os.path as p` and `from os.path import join` work. `splitext`
  returns a list `[root, ext]` (a tuple in Python).
- `random`, `heapq`, and the rest of Python's `math` (see their pages).
- `sys` has `argv`, `stdout`, `stderr` and `exit` ([zenpy_sys.md](zenpy_sys.md)). A host such as the animator has it only if it
  registers it.
- `print(..., file=obj)` calls `obj.write(text)` once for each value, separator and end, on a file, `sys.stderr` or any
  object with a `write` method; `file=None` is the standard output. `flush=` does not exist: `print` to the standard output
  flushes at each newline, and `sys.stdout.flush()` does it after `end=""`.
- A native module wins over a `.py` file of its name, so a file beside the program called `path.py`, `json.py`,
  `random.py`... would be ignored. `import path` with such a file there is a compile error that names the file: rename
  it.
- `json.JSONDecodeError` is `ValueError` itself (no `msg`, `pos`, `lineno`).
- A name a module does not have is `AttributeError`-style: `module 'math' has no attribute 'nope'`, for a read and for a
  call. `import nothere` says `ModuleNotFoundError: No module named 'nothere'` on the line of the import.
- `__name__` is `"__main__"` in the script that runs and the module's name in an imported one.

## Messages

The common runtime errors are worded as Python 3.12 words them: `list index out of range`, `pop from empty list`,
`integer division or modulo by zero`, `'NoneType' object has no attribute 'x'`, `'int' object is not callable`,
`unsupported operand type(s) for +: 'int' and 'str'`, `invalid literal for int() with base 10: 'abc'`. A compile error
shows the file, the line, the function, the line of source and a caret under the token.

## Where it still differs from Python

- Strings are UTF-8 bytes: `len`, indexing, slicing, iteration and the position `index()` returns count bytes,
  `upper()`/`lower()` change ASCII only, and `ord()` of a lone byte of a longer character is not its code point.
  Widths count characters, as in Python: `"%6s"`, `"%.2s"`, `ljust`/`rjust`/`center`/`zfill`, `format()` and f-strings.
  `"%c" % 233` is the character `é` (UTF-8). `title()` does not start a new word after an accented letter
  (`"ação".title()` is `Ação`), but it does not uppercase one (`"órgão".title()` is `órgão`).
  `str.encode`/`bytes.decode` do not exist, and `startswith`/`endswith` take no start/end (`s[i:].startswith(p)`).
- Integer overflow is not uniform. `*` past 64 bits is an `OverflowError` (`2**40 * 2**40`), as are `//` (`-2**63 // -1`), `divmod`,
  `math.prod`, `int("9" * 40)` and `1 << 64`. `+`, `-`, unary `-` and `sum()` still wrap around silently: testing them
  too made the benchmarks 1% slower on average and tight counting loops 4%. `**` and `2 ** 63 - 1` become floats (an `OverflowError` past the double range). An integer literal past
  64 bits is a compile error ("Integer literal too large"); `-9223372036854775808` is fine.
- A hash or a random generator that counted on `*` wrapping around must keep its numbers small. Cut before the product, and
  use a multiplier that fits in 64 bits with the mask:

  ```python
  h = 2166136261                                # FNV-1a, 32 bits: the same value as in CPython
  for c in text:
      h = ((h ^ ord(c)) * 16777619) & 0xFFFFFFFF
  seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
  ```

  With `h` below 2**32 and a multiplier below 2**31 the product always fits. A mask after the product does not help
  when the product itself is past 64 bits: `(h * 1000003) % (1 << 61)` needs `h` below 2**43.
- `sum()` of floats is plain addition (`sum([0.1] * 10)` is `0.9999999999999999`).
- `math.dist` and `math.hypot` can differ from CPython in the last digit: CPython rounds the norm correctly, zen sums
  scaled squares (`dist`) or uses the C library's `hypot`.
- In `obj.missing_name(f())` the argument `f()` runs before the `AttributeError` (CPython looks the method up first):
  only what a failing program prints before the error changes.
- `len`, `range`, `super`, `iter` and `next` with the wrong number of arguments (`len()`, `len(x, 0)`) are compile
  errors, not a `TypeError` when the line runs.
- `zip()` and `enumerate()` used as a value (`z = zip(a, b)`, `enumerate(zip(a, b))`, `list(zip(a, b))`) take the items
  when they are called: a change to `b` before `z` is read is not seen (CPython reads the lists as it goes). As the
  iterable of a `for`, of a list, set or dict comprehension or of a generator expression passed to a call
  (`sum(x * y for x, y in zip(a, b))`) they are live, as in Python.
- `**` past 64 bits becomes a float, and a float result past the double range (`10.0 ** 400`, `10 ** 400`,
  `math.exp(1000)`, `math.pow`, `sinh`, `cosh`, `exp2`, `expm1`) is an `OverflowError`, as in CPython.
- Not there, each with a clear error: decorators on methods other than `@staticmethod` and `@classmethod` (`@property`,
  your own: use a plain method; decorators on functions and on classes work), `yield from` (yield each item in a loop), `filter(None, xs)` (use
  `[x for x in xs if x]`), `str.lower` and other methods taken from `str`/`list`/`dict`/`int`/`float` as functions
  (`key=lambda s: s.lower()`), `startswith`/`endswith` with a tuple (test each one), `xs.extend(range(...))` (extend
  takes a list or a string: `xs.extend(list(r))`), `os.getenv(name, default)` (`os.getenv(name)` returns `None`
  when unset: `os.getenv(name) or default`).
- Missing (an `AttributeError` or a `ValueError` says so): `int.bit_length()`, `str.expandtabs()`,
  `str.isidentifier()`, `str.istitle()`, `dict.popitem()`, a `*` width or precision in `%` formatting (`"%*d"`; build the format
  string or use `str.format`), `set.update`/`pop`/`intersection_update`/`difference_update` (`s = s | t`),
  `frozenset`, `dict.fromkeys`, `str.format_map`/`casefold`/`removeprefix`/`translate`/`maketrans`;
  `issubset`/`issuperset`/`isdisjoint` take a set, not a list. There is no `sys` module: read settings with `os.getenv`.
  Nor `collections`: for `defaultdict`/`Counter` write `d[k] = d.get(k, 0) + 1` or `d.setdefault(k, []).append(v)`.
  Nor `vars(obj)` (use `dir(obj)` and `getattr`), `id(x)` (use `a is b`; a dict takes any object as a key) or `map` with two
  iterables (`[f(a, b) for a, b in zip(xs, ys)]`). `d1 | d2` and `d1 |= d2` on dicts are a `TypeError`: use
  `m = dict(d1); m.update(d2)`.
  Nor `os.environ` (`os.getenv(name) or default`), `os.path.getsize` (read the file and take `len`), `object()` (a
  sentinel can be a list of its own, `_MISSING = ["<missing>"]`, tested with `is`) or `Cls.__mro__`.
- `sum()` adds numbers and lists only: a list of objects with `__add__`/`__radd__` is a `TypeError` (add them with `+`
  in a loop).
- Assigning to a slice (`xs[1:3] = ys`, `xs[:n] += ys`) and `del xs[i:j]` are compile errors: build a new list
  (`xs = xs[:i] + new + xs[j:]`) or use `pop()`.
- `obj.__class__` is a compile error: use `type(obj)` (`type(obj).__name__` for the name).
- `for ... else` and `while ... else` are compile errors: set a flag before the loop, set it where you `break`, and
  test it after.
- `match`, `enum`, `const`, `record`, `using` and `print` are keywords: they cannot be names (a method `match`, a
  parameter `record`, `log = print`). The compile error says which word it is.
- An open file is not iterable: `for line in f` is a `TypeError` that points to `f.readlines()` or
  `f.read().splitlines()`.
- The fill character of `center`, `ljust` and `rjust` must be one byte: `"ab".center(6, "é")` is a `TypeError`.
- A method alias in a class body (`surface = area`) is a compile error: define `surface` as a method that calls
  `self.area()`.
- A generator expression passed to a call is built as a list. Anywhere else (`g = (x for x in xs)`, or in its own
  parentheses inside a call) it is a compile error: use a list comprehension or a generator function.
- `%d`/`%i`/`%u` of something that is not a number, `%x`/`%o` of a float and `%f`/`%e`/`%g` of a non-number are a
  `TypeError`, as in Python (it used to print 0).
- Outside strict mode `+` of a string and something else converts the other side (`"a" + None` is `"anil"`,
  `1 + "a"` is `"1a"`, `"a" + obj` uses `__str__`); with no string on either side it is a `TypeError`; with `set_strict` (`zen --strict`) it is the `TypeError` Python gives.
- `os.path.join`, `basename` and `dirname` are those of the `path` module (`zenpy_path.md`): empty parts and
  trailing slashes are removed, and a name with no directory has `"."` as its `dirname`.
- A `for` over a dict that gains keys goes through the keys it had at the start and then raises `RuntimeError`
  (Python raises on the next step). A set raises only when its table has to grow; until then the walk may visit the
  new items, and it ends. `clear()` keeps the table's memory.
- **A nested function binds the names of the function around it when the `def` is compiled.** A variable the outer
  function already has is shared, so a later `x = 2` is seen when the inner function runs (and `nonlocal` works). A name
  the outer function only assigns *after* the `def` is not there yet: Python would read it from the outer function when
  the inner one runs, Zen would read a global. That is now a compile error naming the nested function, the line and the
  name ("define it before the nested function"), not a silent `None`. The same for two nested functions that call each
  other: define the one that is called first.
- A keyword argument to a method of a receiver the compiler cannot type (`self.f.line(x, z=7)`, `mod.Cls().m(k=1)`) is
  matched by name when the call runs; it is never placed by looking at another class that has a method of that name.
- A generator that is abandoned (a `break` out of the `for` over it, or the last reference gone) never runs
  its `finally` or the `__exit__` of a `with` it is inside: there are no finalizers that run script code.
- A file opened for writing and not closed is flushed when the collector frees it or when the VM ends, not when
  the last reference goes: use `with` or `close()` before reading it back.
- `repr`, `==` and dict-key comparison of lists nested more than 1000 levels deep raise `RecursionError` (as CPython's
  recursion limit), and so do `json.loads` / `json.dumps` past 1000 levels. Two lists that each hold themselves are
  equal (CPython overflows its recursion).
- An integer outside int64 read by `json.loads` is a `ValueError`.
- Deleting keys of a dict while a `for` walks it is allowed: the walk skips them and ends (Python raises).
- A key's `__eq__` that adds to or removes from the dict or set it is being looked up in raises `RuntimeError:
  dictionary changed size during a key comparison` (CPython restarts the lookup).
- A generator has `next()` and `for`, not `send`, `close` or `throw` (an `AttributeError` on a `'generator'`
  object). `yield` takes a value: a bare `yield` is a compile error that says to write `yield None`.
- A generator runs on its own 256-register stack: recursion inside a generator stops near 60 levels with
  `RecursionError` (Python: 1000). Generators resumed inside generators stop when the thread's C stack is nearly used
  up, also with `RecursionError`.
- When memory runs out the VM writes `MemoryError: out of memory` and the process ends with exit code 1; a size that is
  known too large before allocating (`"ab" * 2**62`, a 3 GB `str.replace`) is a `MemoryError` the script can catch.
- `match` takes up to 128 cases, 32 `|` alternatives in one pattern; loops nest 16 deep and functions (with lambdas)
  64 deep. Past that it is a compile error.
- A subclass of `random.Random` is seeded from the arguments of the constructor, whether or not its `__init__`
  passes them on.
- `File.readlines()` returns the lines without their line breaks; `readline()` keeps the `"\n"`, as in Python, and
  counts `size` in bytes.
- A module is a dict: `math["pi"]` reads the name, where Python raises `TypeError`.
- A bare name on a line of a class body (`class C:` then `n`) declares a field that starts as `None` (Python: `NameError`).
- The register limit is 250 per function. A function that needs more is `Too many registers needed in function 'f'
  (defined at line N): split the function or the literal`. Literals of any length are fine (a list of 300 tuples
  compiles); the limit is hit by one expression nested very deep next to very many locals.
- A `set` is walked in insertion order (CPython walks its hash table, so small ints mostly come out sorted). Neither
  promises an order: sort a set before printing or walking it when the order matters.
- Tuples are lists: `print((1, 2))` writes `[1, 2]`, `type((1,))` is `list`. As a dict key or set member a list hashes and
  compares by value, as a tuple does (`d[(x, y)]`, `(x, y) in s`); mutating it after is not detected.
- For the same reason a list on the right of `%` is the list of arguments: `"%s" % [1]` is `1` and `"%s" % [1, 2]` is
  a `TypeError` (not all arguments converted). To print a list put it in a tuple: `"%s" % (xs,)`, or use an
  f-string.
- Because of that, `+=` cannot tell a tuple from a list. With a tuple literal on the right (`t += (x,)`) it builds a
  new value, as for a tuple in Python (so `xs += (a, b)` on a list does not change the other names of `xs`). With
  anything else on the right (`t += u`, `t += (x,) * n`) it extends in place: another name for the same tuple sees
  it, and a default `acc=()` keeps what earlier calls added. Write `t = t + u` for a new one.
- Integers are 64 bits: no big integers.
- `d[k]` of a missing key is `None`, not a `KeyError` (`d.get(k)` is the same), unless the host turned on `set_strict`
  (the animator does: there it is a `KeyError`, an undefined name is a `NameError` and `1 + 'a'` a `TypeError`; see
  `zenpy_sandbox.md`).
- A `for` variable keeps its last value after the loop, as in Python (after a loop that did not run it is not defined).
  A function that sets the variable of a top-level loop with `global` (`global i; i = 9`) is seen by the loop's body, and
  by the code after it, when the `def` comes before the loop in the file. It is not seen when the loop is inside a function
  that declares the name `global` (the body keeps reading the loop's own value): there, pass the value through a
  parameter and the return value instead.
- `math.sqrt(-1)` is `nan`; `math.random` exists.
- No `dataclasses`, `match` is Zen's own.
- `struct` packs without native alignment: `struct.calcsize("BHI")` is 7 (8 in Python, which pads when the format has
  no `<`, `>`, `=` or `!`); see `zenpy_struct.md`.
- Each read of `obj.method` makes a new bound method and `==` is identity: `c.get == c.get` is `False`, and
  `c.get in callbacks` does not find a `c.get` stored before. Keep the value you stored and compare with it.
- `@staticmethod` and `@classmethod` work as in Python: on the class (`Unit.from_dict(d)`), on an instance, through a
  subclass (`cls` is the subclass), with keywords, from `super()` in a class method, and read as a value
  (`f = Unit.make`). They take a line of their own right above the `def`, one per method; a special method
  (`__init__`, `__add__`, ...) cannot be one.
- `inst[k] = v` calls `__setitem__`; without one it is Python's `TypeError: 'X' object does not support item assignment`.
- **A class variable cannot be written through its class.** It is the value each new instance's field starts with,
  so `Enemy.speed = 2` would not reach the instances that already exist, nor a subclass's. `Enemy.speed = v` and
  `Enemy.speed += v` are a compile error; `cls.speed = v`, `type(self).speed *= 2` and `setattr(Enemy, "speed", v)`
  raise `AttributeError` when they run. Keep a shared setting in a module variable or a config object. Reading
  `Enemy.speed` and redefining `speed` in a subclass work as in Python.
- **An instance attribute never hides a method.** `self.shoot = f`, `p.shoot = f` or `setattr(p, "shoot", f)`, where
  `shoot` is a method of the class or of a parent, raises `AttributeError: 'P.shoot' is a method; zenpy instance
  attributes cannot hide methods` (Python would make `p.shoot()` call `f`). The compiler reports it when it sees both;
  otherwise the store raises when it runs. A class variable with the name of a method, and a method with the name of a
  field a parent declares, are the same error, when the class is compiled or, with a parent from another file, when it
  is made. A base class that sets `self.name` while only a subclass has a method `name` works on a base instance and
  raises on a subclass one. A native property (`zen_bind` `.property`) is not a method here: a script field can stand
  over it, as before.
- `Cls.method(obj, ...)` and `f = Cls.method; f(obj, ...)` need `obj` to be an instance of `Cls` or of a subclass when
  it is an instance at all (`TypeError: A.set() needs an instance of A as self, got B`): the method reads its fields by
  the class's slots. A value that is not an instance can still be passed, as for a class used as a namespace of functions.
- A dict can be a dict key or set member, by identity (Python rejects it).
- An instance whose class has `__eq__` and no `__hash__` can be a key too (Python rejects it). All of them share one
  bucket, so a big set of them is slow: give the class a `__hash__`.
- `hash(n)` of an int is `n` and `hash(obj)` is what `obj.__hash__()` returns, as in Python, so an instance that
  equals `2` and hashes as `hash(2)` finds the key `2` of a dict or set, and the other way round. CPython turns
  `hash(-1)` into `-2` (and reduces ints past 2**61); Zen does not. `hash` of a string or tuple is Zen's own number.
- `abs(obj)` does not call `__abs__` (a `TypeError` says so): call the method, `obj.__abs__()`.
- `type(x)` of a value that is not an instance is the type name as a string (`type([1]) == "list"`).
  A range prints as `range(0, 5)`, `type(range(5)).__name__` is `"range"` and `isinstance(r, range)` works.
- `dir(x)` lists the names the script gave (no dunders) and works only for modules, classes and instances.

## Bytecode files (.zbc)
From bytecode minor 25 a `.zbc` ends with the CRC-32 of the rest; a damaged or cut file is refused with an error
before anything in it runs. A file built to pass the check is trusted: the VM does not verify the instructions.
