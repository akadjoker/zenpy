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
  `continue`, an exception), `a.__exit__(type, exc, trace)`, with three `None` when no exception is leaving; a true
  answer stops the exception. The files `open()` and `io.File` return have both methods (`__exit__` closes the file).
  After `as` stands any target (`x`, `self.x`, `(a, b)`), and the items can be in brackets (`with (a as x, b as y):`).
- A file or directory that cannot be opened is the class Python picks (`FileNotFoundError`, `FileExistsError`,
  `IsADirectoryError`, `NotADirectoryError`, `PermissionError`, else `OSError`), with its text: `[Errno 2] No such file or
  directory: 'x'`. A closed file is a `RuntimeError`, not a `ValueError`.
- A nested function that reads a variable its outer function may not have set (`if c: v = 1`) gets `None`, not a `NameError`.
- Not there: `if`, `for` and other statements in the body of a class, `except*`, `__context__` (always `None`; `raise ... from` sets `__cause__`, which an uncaught error does not print).

## Functions and calls

```python
def f(a, b=2, *args, **kw): ...
f(1, 2, 3, x=4)            # kw == {"x": 4}
f(*pair, **options)        # the same, with a list and a dict
g = lambda x, k=2: x * k   # also lambda *a, **k
def h(x, *, flag=False): ... # flag by name only; a bare / is accepted, what stands before it can still be named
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
- Parameters after `*args` or a bare `*` are keyword-only, with or without a default.
- A `def` takes as many parameters and default values as it can have locals (200); a second `*name` is a
  `SyntaxError`. At most 32 defaults that are not literals, and 16 defaults in a `lambda`: more is a compile error.
- The first parameter of a method is the receiver, whatever it is called: `def __init__(s): s.x = 1`,
  `this`, `cls`, `me` all work, and `self` too. A method is always called with the object in front, so a
  method written without a receiver (`def area(w, h)` in a class, which used to mean `self` plus `w` and `h`)
  now takes `w` as the object: write `def area(self, w, h)`. The receiver takes no default and no `*`.
- `self` can be the first parameter of a function outside a class, as in the wrapper of a method decorator:
  `def run(self, *args)`.
- In a class body a name the body already defined wins over a local or a global of that name, as in Python: after
  `SIZE = 8`, `CELLS = SIZE * SIZE` is 64 and `def f(self, k=SIZE)` takes 8, whatever the global `SIZE` is. A method,
  a `lambda` and a comprehension (but for its first iterable) do not see the names of the class.
- A class is a function for a native too: `map(P, xs)`, `sorted(xs, key=P)`, `map(ValueError, texts)`.
- A class has one parent: `class C(A, B)` (mixins) is a compile error that says there is no multiple inheritance.
  A class is closed once it is defined: `A.method = f` is `RuntimeError: class 'A' is closed`. An instance whose class has
  `__call__` is called like a function.
- `@property`, `@x.setter` and your own decorators work on methods, also above or below `@staticmethod` and
  `@classmethod`, and `x = property(get, set, delete)` in the class body. Not there: a decorator on `__init__`, metaclasses.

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
  `del a.b[k]`, `del a[i][j]`, `del x` and `del a, b[0]` work.
- Annotations are read and dropped: `-> None`, `-> A | B`, `a: list[int] | None = None`, `x: int | None = 5` and
  `self.x: int = 5` (an attribute annotation needs its value). A single class name is a speed hint; a union
  (`A | B`) is not. `list[int]` and `Cls[T]` as values give the type itself, `int | None` a list of the types (what
  `isinstance` takes), and `type X = ...` binds a plain name. Unary `+x` is the number itself, or what `__pos__` gives. A backslash before
  a newline inside a string (`"a \` + newline + `b"`) continues the line, as in Python.
- `/ // % **`, `+`, `-` and unary minus on operands they do not take are a `TypeError`. A class can define
  the operator methods, their reflected (`__radd__`, `__rpow__`...) and in-place (`__iadd__`...) forms, `__matmul__`,
  `__invert__`, `__int__`, `__float__` and `__round__`.
- `d[k]` and `del d[k]` of a missing key are a `KeyError` (use `d.get(k)` for `None`) and `xs.index(v)` of a missing value a `ValueError`.
- `*` and `**` unpack in calls, assignment targets and literals: `[0, *xs]`, `(a, *b)`, `{*s}`, `{**d, 'k': 1}`.
- A statement ends at the end of its line, at `;`, or at the end of its block: `x = 1 2` or `retrun x` are errors.
  A decorator takes a line of its own.
- `=`, `+=` and friends are statements: `if x = 5:`, `y = (x = 7)` or `y = x += 1` are errors. `x = y = 0` works,
  also with attributes and indices (they are assigned right to left, CPython does left to right).
- `t = 1, 2`, `return a, b` and `yield a, b` make a tuple (a list, see below).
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
- `import a.b.c` binds `a`, with `b` and `c` reachable in it, and runs the `__init__.py` of `a` and `a.b` first, as in
  Python (it used to bind `c`); `import a.b.c as m` binds the module itself. `from a import x` finds the module `a/x.py`,
  `from . import x` and `from ..b import y` work inside a package, and a name that is not there is an `ImportError`.
- `os.path` has `exists`, `isfile`, `isdir`, `join`, `basename`, `dirname`, `split`, `splitext`, `abspath`, `realpath`,
  `samefile`, `normpath`, `isabs`, `expanduser`, `getsize`, and `ext`, `stem`, `norm` of the `path` module;
  `import os.path`, `import os.path as p` and `from os.path import join` work. `split` and `splitext` return a list (a tuple
  in Python). A `\` separates folders on every system, and results are joined with `/`.
- `os.environ` is a plain dict made when `os` is imported: writing to it does not change the environment. `os.remove` also
  removes an empty folder. `os.walk` takes no `onerror`; `time.strptime` does not know `%U %W %G %V`; `heapq.merge` reads
  all its inputs at once.
- `abc`: a class with an `@abstractmethod` left makes no instances, as in Python. The names of `typing` stand for
  nothing. `asyncio` is not there; the `ModuleNotFoundError` says what to write.
- `enum` has `Enum`, `IntEnum`, `StrEnum`, `Flag`, `IntFlag`, `auto`, `unique`, `class C(str, Enum)`, `class C(int, Enum)`,
  `_missing_` and `_generate_next_value_`, not `Enum("Name", "A B")`. A member of an `IntEnum` compares, counts, formats and
  indexes as its number but `isinstance(member, int)` is `False`.
- `dataclasses` has `@dataclass` (`init`, `repr`, `eq`, `order`, `frozen`, `unsafe_hash`, `kw_only`), `field`, `fields`,
  `asdict`, `astuple`, `replace`, `is_dataclass`, `InitVar` and `KW_ONLY`, not `make_dataclass` or `slots=`. The methods are written when the
  file is compiled, so a base that is a dataclass has to be in the same file. The fields of a `frozen=True` class are
  properties: `Point.x` on the class is not the default, and `object.__setattr__(self, "x", v)` does not exist.
- `contextlib` has `contextmanager`, `closing`, `suppress`, `nullcontext`, `ContextDecorator`, `redirect_stdout` and
  `redirect_stderr`. `sys.stdout = obj` sends `print` to `obj.write`; another name set on a native module (`time.time = f`) is
  what the script reads there, and the module's own functions do not see it.
- `globals()` and `sys.modules` are copies: they read the names and the modules, and what is written in them changes nothing.
- `f.__defaults__` is there when every default is a literal, `f.__annotations__` for a function of a file that has that name in
  it; there is no `__kwdefaults__` or `__module__`, and a class has no `__annotations__`.
- `errno` has the common codes and no `errorcode`. `io` has `StringIO` (positions count bytes), not `BytesIO`.
- `__doc__` is there for the file and for classes, not for functions. `Cls.__bases__` and `Cls.__mro__` are lists.
- `__file__` starts at the root, also in an imported module. With a host that reads files its own way it is the path the host gave.
- `random`, `heapq`, and the rest of Python's `math` (see their pages).
- `sys` has `argv`, `stdin`, `stdout`, `stderr`, `exit`, `platform`, `maxsize`, `version`, `version_info` (a list) and
  `byteorder` ([zenpy_sys.md](zenpy_sys.md)). A host such as the animator has it only if it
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
  There is no `bytes`: `s.encode()` and `s.decode()` give the string itself (`utf-8` and `ascii` only). `casefold()` is
  `lower()`; the `is...()` tests take any character outside ASCII for a letter.
- `s.startswith(...)` and `s.endswith(...)` take a string or a tuple of them, with start and end. A tuple is a list here, so a
  real list is accepted as well: `s.startswith(["a", "b"])` answers as for the tuple, where CPython raises `TypeError`.
- Ints have 64 bits. A result past them is an `OverflowError` where CPython goes on with a longer int: `+`, `-`, unary `-`, `*`
  (`2**40 * 2**40`), `//` (`-2**63 // -1`), `divmod`, `sum()`, `math.prod`, `int("9" * 40)` and `1 << 64`. When the same
  expression cuts it at once (`(h * 31 + c) % m`, `(a + b) & mask`), the value is CPython's.
  `**` is the same: `9 ** 20` is an error, and `2 ** 63 - 1`, `10 ** 30 % 7`, `-2 ** 63` and `1 / 2 ** 100` are right. An integer literal past
  64 bits is a compile error ("Integer literal too large"); `-9223372036854775808` is fine.
- `math.dist` and `math.hypot` can differ from CPython in the last digit: CPython rounds the norm correctly, zen sums
  scaled squares (`dist`) or uses the C library's `hypot`.
- In `obj.missing_name(f())` the argument `f()` runs before the `AttributeError` (CPython looks the method up first):
  only what a failing program prints before the error changes.
- `len`, `range`, `super`, `iter` and `next` with the wrong number of arguments (`len()`, `len(x, 0)`) are compile
  errors, not a `TypeError` when the line runs.
- `map`, `filter`, `zip`, `enumerate` and `reversed` give iterators, as in Python, but they are functions and not classes
  (`isinstance(x, map)` is an error). A `zip` that ended does not read its arguments again. `for x in map(f, gen()): break`
  leaves `gen()` open until it is collected, so a `finally` in it runs later.
- A float result past the double range (`10.0 ** 400`,
  `math.exp(1000)`, `math.pow`, `sinh`, `cosh`, `exp2`, `expm1`) is an `OverflowError`, as in CPython.
- A `*` width or precision in `%` formatting (`"%*d"`) is a `ValueError` (build the format string or use `str.format`);
  `frozenset` is a `set`: it can be changed and prints as one; a set can be a key, by
  value.
- `collect()` called under a native (a callback of `map` or `sorted`) returns 0
  and collects nothing.
- `vars(obj)` and `obj.__dict__` are a new dict: writing to `d = vars(obj)` does not change `obj`; `obj.__dict__[k] = v` and
  `obj.__dict__.update(...)` written like that do. An attribute whose value is still the one the class body gave is not in it.
  `vars()` without an object is a `TypeError`.
- A function takes attributes (`f.calls = 0`) and has `__name__`, `__qualname__`, `__doc__`, `__dict__` and, after
  `functools.wraps`, `__wrapped__`.
- `self.__name` is a plain attribute called `__name`: `obj.__name` from outside reads it too (Python hides it), and
  `obj._Cls__name` reads it as in Python.
- `del x` of a name makes a later read a `NameError` or `UnboundLocalError`; `del` takes several targets.
- `id(x)` is the address of an object; for an int, a float, a bool and `None`, which have none, a number made from the value.
- `map` and `filter` used as a value give a list, made when they are called: an endless generator as the only iterable does
  not end.
- `set.pop()` takes some item, not the one CPython takes. `random.choice` and the others take a `range` too.
- Numbers have no identity: `x is y` of two floats compares the values, so `nan is nan` is `False`.
- `obj.__class__` is `type(obj)`; it cannot be assigned.
- `match`, `enum`, `const`, `record`, `using` and `print` are names wherever the line is not their statement.
- The fill character of `center`, `ljust` and `rjust` must be one byte: `"ab".center(6, "é")` is a `TypeError`.
- A generator expression that is the only argument of a builtin that reads all of it (`sum`, `list`, `join`...) is built as a
  list first.
- `%d`/`%i`/`%u` of something that is not a number, `%x`/`%o` of a float and `%f`/`%e`/`%g` of a non-number are a
  `TypeError`, as in Python (it used to print 0).
- A `for` over a dict that gains keys goes through the keys it had at the start and then raises `RuntimeError`
  (Python raises on the next step). A set raises only when its table has to grow; until then the walk may visit the
  new items, and it ends. `clear()` keeps the table's memory.
- A nested function reads the variables of the function around it when it runs, as in Python, also the ones assigned after
  the `def` (two local functions can call each other). Reading one too early is Python's `NameError`. A module or a class
  that a function imports or defines is a global.
- A keyword argument to a method of a receiver the compiler cannot type (`self.f.line(x, z=7)`, `mod.Cls().m(k=1)`) is
  matched by name when the call runs; it is never placed by looking at another class that has a method of that name.
- A generator left by a `break` or a `return` out of the `for` that called it runs its `finally` (and the `__exit__` of a
  `with` it is inside) at once, as in Python. When another name held it, or an exception ended the loop, it runs at the
  next collection that finds it unreachable (`gc.collect()` is one), or at the end of the program.
- A file opened for writing and not closed is closed when the collector frees it or when the VM ends, not when the last
  reference goes. What was written goes to the disk before the script's next look at it (`open`, `os.stat`, `shutil`, a
  subprocess...), so `open(p, "w").write(s)` and then reading `p` works. The same holds for a file that is still open, whose
  text CPython keeps back until `flush()`. A native module of the host that opens the path itself does not see it: use `with`.
  A write that the disk refused is raised by the file's own `flush()` or `close()`, and says nothing when the collector closes the
  file. After it, both raise until the file is closed: the text is gone, where CPython keeps it and tries again.
- `repr`, `==` and dict-key comparison of lists nested more than 1000 levels deep raise `RecursionError` (as CPython's
  recursion limit), and so do `json.loads` / `json.dumps` past 1000 levels. Two lists that each hold themselves are
  equal (CPython overflows its recursion).
- An integer outside int64 read by `json.loads` is a `ValueError`.
- Deleting keys of a dict while a `for` walks it is allowed: the walk skips them and ends (Python raises).
- A key's `__eq__` that adds to or removes from the dict or set it is being looked up in raises `RuntimeError:
  dictionary changed size during a key comparison` (CPython restarts the lookup).
- `throw()` on a generator stopped in a `yield from` raises at that line, not inside the generator it reads from.
- A local read before it has a value (`n += 1` with no `n`, `if a: x = 1` and then `x`) is an `UnboundLocalError`, as in
  Python. The compiler finds these reads in the text of the function: one that only follows a `with` whose object
  swallowed an exception, or a loop taken again after a `del`, is not found and may give `None`.
- A generator runs on its own 256-register stack: recursion inside a generator stops near 60 levels with
  `RecursionError` (Python: 1000). Generators resumed inside generators stop when the thread's C stack is nearly used
  up, also with `RecursionError`.
- When memory runs out the VM writes `MemoryError: out of memory` and the process ends with exit code 1; a size that is
  known too large before allocating (`"ab" * 2**62`, a 3 GB `str.replace`) is a `MemoryError` the script can catch.
- `match` takes up to 128 cases, 32 `|` alternatives in one pattern; loops nest 16 deep and functions (with lambdas)
  64 deep. Past that it is a compile error.
- A subclass of `random.Random` is seeded from the arguments of the constructor, whether or not its `__init__`
  passes them on.
- `readline(size)` counts bytes.
- A module is a dict: `math["pi"]` reads the name, where Python raises `TypeError`.
- A metaclass, a subclass of `int`, `float`, `str` or `set` and descriptors (`__get__`,
  `__set__`, `__set_name__`) are compile errors or a `TypeError` that says so.
- `class C(dict)`, `class C(list)` and `class C(tuple)` hold a plain dict, list or tuple in the attribute `_held_`, which
  `vars(obj)` shows. They work where the plain one does in scripts (`**obj`, `json.dumps`, `isinstance`, `match`, `==`, `sorted`...),
  with `__missing__`; a native function of a host that asks for a dict or a list does not take them.
- A class inside a class body is a global named `Outer.Inner`: its methods read it as `Outer.Inner` or `self.Inner`, as in Python.
- `Stack[int]` of a class is the class itself, unless it has a `__class_getitem__`.
- `__new__` and `__init_subclass__` work, also through `super()` and with the keywords of the class statement; `object.__new__` of a
  class over a native one (an exception) is a `TypeError`.
- `__getattr__` is asked only for an attribute that does not exist; `__getattribute__` is never called.
- A `for` straight over `d.keys()`, `d.values()` or `d.items()` walks the dict itself and raises when its size changes; kept in a
  name or given to a function (`enumerate(d.items())`) they are what the dict held at that moment.
- `for k in d` where new keys take the place of old ones (the size stays) is a `RuntimeError` when a key more than the dict had
  would come, as in CPython; in which small dicts CPython lets it pass depends on its table. Over `d.keys()`, `d.values()` and
  `d.items()` the loop just ends there.
- `d.keys()` and `d.items()` are lists that take `&`, `|`, `-`, `^` and `==` as Python's views do. They print as lists
  and do not follow later changes of the dict.
- `class P(NamedTuple)` (from `typing`) gives a class with the methods of a namedtuple: `isinstance(p, tuple)` is `False`
  and a field can be assigned. The call form `NamedTuple("P", [...])` is a `TypeError`: use `collections.namedtuple`.
- The classes nothing in the VM raises (`UnicodeDecodeError`, `ConnectionError`, `UserWarning`...) exist, to be named in
  `except`, raised and subclassed. `ExceptionGroup` does not.
- `self` is an ordinary name in a function, a `@staticmethod` or a `@classmethod`; in a method that has it as its receiver
  it cannot be assigned.
- A bare name on a line of a class body (`class C:` then `n`) declares a field that starts as `None` (Python: `NameError`).
- The register limit is 250 per function. A function that needs more is `Too many registers needed in function 'f'
  (defined at line N): split the function or the literal`. Literals of any length are fine (a list of 300 tuples
  compiles); the limit is hit by one expression nested very deep next to very many locals.
- A `set` is walked in insertion order (CPython walks its hash table, so small ints mostly come out sorted). Neither
  promises an order: sort a set before printing or walking it when the order matters.
- A tuple is a list with a mark: it prints as `(1, 2)` and `(1,)`, `type(t).__name__` is `"tuple"`, `isinstance` tells the
  two apart, `t + u`, `t * n` and slices give tuples, and `t += u` makes a new one. The mark is not looked at anywhere
  else, so three things differ: `(1, 2) == [1, 2]` is `True`, `t.append(x)` and `t[0] = x` change it and raise nothing,
  and a list hashes and compares by value as a dict key or set member, as a tuple does (`d[[x, y]]` finds `d[(x, y)]`);
  mutating it after is not detected.
- A list of two values or more on the right of `%` may also be the list of arguments: `"%d %d" % [1, 2]` is `1 2` (a
  `TypeError` in Python). `"%s" % [1, 2]` is `[1, 2]`, as in Python.
- Integers are 64 bits: no big integers.
- A `for` variable keeps its last value after the loop, as in Python (after a loop that did not run it is not defined).
  A function that sets the variable of a top-level loop with `global` (`global i; i = 9`) is seen by the loop's body, and
  by the code after it, when the `def` comes before the loop in the file. It is not seen when the loop is inside a function
  that declares the name `global` (the body keeps reading the loop's own value): there, pass the value through a
  parameter and the return value instead.
- `math.sqrt(-1)` is `nan`; `math.random` exists.
- `struct` packs without native alignment: `struct.calcsize("BHI")` is 7 (8 in Python, which pads when the format has
  no `<`, `>`, `=` or `!`); see `zenpy_struct.md`.
- Each read of `obj.method` makes a new bound method, equal to the others of the same object (`c.get in callbacks`
  finds one stored before). A method of a builtin type read as a value (`xs.append`) is equal only to itself.
- `@staticmethod` and `@classmethod` work as in Python: on the class (`Unit.from_dict(d)`), on an instance, through a
  subclass (`cls` is the subclass), with keywords, from `super()` in a class method, and read as a value
  (`f = Unit.make`). They take a line of their own right above the `def`, one per method; a special method
  (`__init__`, `__add__`, ...) cannot be one.
- `inst[k] = v` calls `__setitem__`; without one it is Python's `TypeError: 'X' object does not support item assignment`.
- **A class variable is one variable, shared by the class and its instances, when the file of the class writes it through
  the class**: `Enemy.count += 1`, `cls.count = 0`, `type(self).count += 1`, `setattr(Enemy, "count", 0)`, or through a name
  assigned from `type(...)`. The compiler reads the file for these. Any other class variable is the value each new
  instance's field starts with, which costs nothing and reads the same; writing one through the class from another file, or
  through a name the compiler does not know to be a class, raises `AttributeError: cannot assign 'Enemy.speed': ...`.
  A new name (`Enemy.extra = 1`) can be added from anywhere, but not a function: the methods of a finished class are fixed.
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
- `type(x)` of a value that is not an instance is the type name as a string (`type([1]) == "list"`), and prints
  as one: `list`, not `<class 'list'>`. `type(x) is int`, `== int` and `in (int, float)` answer as in Python.
  A range prints as `range(0, 5)`, `type(range(5)).__name__` is `"range"` and `isinstance(r, range)` works.
- `dir(x)` lists the names the script gave (no dunders) and works only for modules, classes and instances.

## Bytecode files (.zbc)
From bytecode minor 25 a `.zbc` ends with the CRC-32 of the rest; a damaged or cut file is refused with an error
before anything in it runs. A file built to pass the check is trusted: the VM does not verify the instructions.
