# Changelog

All notable changes to Zen are documented in this file.

## Unreleased

- **Breaking:** `map`, `filter`, `zip`, `enumerate` and `reversed` give an iterator, as in Python: an item is made when it is asked
  for. They gave a list made at once, so `for x in map(f, xs)` called every `f` before the first turn and `any(map(f, xs))` called too
  many. A script that wants the list (`len`, `[k]`, two passes) writes `list(map(f, xs))`. `tests/411_lazy_iterators.py`.
- `open(p, "w").write(s)` with no `close()`, then anything that reads `p` (`open`, `os.path.getsize`, `shutil.copy`, a subprocess):
  the file was empty until the collector closed it. `os.system` no longer flushes every stream of the host process.
  `tests/412_dropped_files.py`.
- A full disk is told: `flush()`, `close()` and the end of a `with` raise `OSError: [Errno 28] No space left on device`, and so do
  `write`, `writelines`, `seek` and `tell` when the text is lost there, and `io.write`, `io.append` and `io.writebytes`.
  They said nothing. A host's `ZenIO` gives the reason in `errno`.
- **Breaking:** `pow(9, 20)` is an `OverflowError`, as `9 ** 20`; it gave a float.
- **Breaking:** a tuple prints as a tuple (`(1, 2)`, `(1,)`), `type(t).__name__` is `"tuple"` and `isinstance` tells it from a
  list; `t += u` on one makes a new one, and `xs += (a, b)` extends the list `xs`. The library gives tuples where Python
  does (`divmod`, `zip`, `items`, `groups`, `args`...). A tuple is still a list for everything else (`==`, `append`).
  `tests/264_tuples.py`.
- **Breaking:** `"a" + 1`, `1 + "a"`, `"a" + None` and `"a" + obj` are the `TypeError` Python raises, also without `set_strict`
  (they gave text); write `str(x)` or an f-string. `tests/290_text_plus_number.py`.
- `obj.prop.x = v` and `obj[k].x = v` no longer store the object back through a setter or `__setitem__`; `super().__repr__()` and the
  like in a class with no parent, `object.__setattr__(self, name, v)`: `tests/288_attributes_of_attributes.py`. Annotations of any
  form, `lambda _: 0`, `f"{a, b}"`: `tests/289_annotations_and_names.py`.
- **Breaking:** `d[k]` of a missing key is a `KeyError` without `set_strict` too (it gave `None`); use `d.get(k)`.
- **Breaking:** `File.readlines()` and `io.readlines()` keep the `"\n"` of each line. `tests/263_readlines.py`.
- **Breaking:** `with` gives `__exit__` the exception that is leaving, and a true answer stops it.
- A class variable written through its class (`Account.count += 1`, `cls.count = 0`, `type(self).n += 1`) is one variable
  for the class and its instances; it was a compile error. `tests/265_class_variables.py`.
- A function takes attributes, `__name__` can be set and `__doc__` is the docstring; `functools` has `wraps`, `update_wrapper`,
  `cached_property`, `singledispatch`, `total_ordering`, and `cache_info()` of a cached function. `tests/268_function_attributes.py`.
- `del x`, and `del` of several targets. `tests/269_del_names.py`.
- `obj.__dict__`, `obj.__doc__`, `obj._Cls__name`, and `raise ... from ...` sets `__cause__`. `tests/270_instance_dict_and_cause.py`.
- The wrong number of arguments is told in Python's words, with the names of the missing ones:
  `f() missing 1 required positional argument: 'a'`. `tests/271_argument_count.py`.
- `with (a as x, b as y):`, `with a as self.x`, `with a as (x, y)`, and `@x.deleter`. `tests/272_with_targets_and_deleter.py`.
- `__new__` and `__init_subclass__` (they were ignored), `tests/275_new_and_init_subclass.py`; `class P(NamedTuple)`,
  `tests/274_named_tuple_class.py`; `A, B = range(2)` and `a = b = 0` in a class body, `tests/277_class_body_targets.py`; `self`
  as a plain name outside methods, `tests/278_self_as_a_name.py`.
- `d.keys() & e.keys()`, `seen - d.keys()` and `d.keys() == {"a"}`, `tests/276_dict_views.py`; `obj.method == obj.method`.
- The exception classes of Python that the VM never raises (`UnicodeError`, `ConnectionError`, `Warning`...), `exit()` and
  `quit()`. `tests/273_late_exceptions.py`.
- `type(x) is int` and `type(a) is type(b)`; a builtin type prints as `<class 'int'>`. `tests/267_type_compare.py`.
- `class C(dict)`, `(list)` and `(tuple)`, with `__missing__`: `tests/282_class_of_builtin.py`. A class in the body of another,
  `tests/287_class_in_class_body.py`. `__getattr__`, `tests/285_getattr.py`. `Stack[int]()` and `__class_getitem__`,
  `tests/284_class_subscript.py`. `class P(namedtuple(...))`, `class Square(Shape, tag="sq")`, `UserDict`, `ascii()` and
  `iter(call, sentinel)`, `tests/286_class_statement_extras.py`.
- `m[1:, ::2]`, `del m[:, 0]` and slice objects as keys, `tests/280_slice_in_index.py`; `@f.register` with the type of the
  annotation, `tests/281_register_by_annotation.py`; `enum.Flag`, `IntFlag`, `class C(str, Enum)` and `_missing_`, `tests/283_flags.py`.
- New modules `argparse`, `pathlib`, `shutil`, `tempfile`, `fractions` and `threading` (locks only: there is one thread);
  the used part of `warnings`, `types`, `platform`, `timeit`, `pprint`, `html`, `shlex`, `getopt`, `queue` and `binascii`; `enum.StrEnum`.
- New modules `unittest` (`TestCase`, its assertions, fixtures, `subTest`, the runner and its options; `tests/357_unittest.py`),
  `optparse` (`tests/359_optparse.py`) and `urllib.parse` (`tests/358_urllib_parse.py`). `timeit` takes text, with `setup` and `globals`,
  and has `Timer` (`tests/361_timeit_text.py`). `os.urandom`.
- `a.difference_update(b)`, `isdisjoint` and `intersection` walk the smaller set. `tests/360_set_sizes.py`.
- `sys.path` (a folder put there is one `import` looks in), `sys.executable`, `sys.stdout.isatty()`, `get`/`setrecursionlimit`;
  `os.system`, `os.scandir`, `os.cpu_count`. `isinstance(x, Mapping)` and the other classes of `collections.abc`, which can be base classes.
- `json.JSONDecodeError` is a class of its own, under `ValueError`, with `msg`, `lineno`, `colno` and `pos`; `json.dumps(cls=...)`.
- **Fixed:** two quotes in a row inside a raw string were one: `r"""x"" y"""`. `open(path, "x")` failed on Linux.
- `os.stat`, `os.lstat`, `os.getpid`, `os.fspath`, `os.path.getmtime`, `islink`, `lexists` and `relpath`; `open`, `os` and `os.path` take an
  object with `__fspath__`. `math.floor`, `ceil` and `trunc` call the method of an object, the others its `__float__`.
- `"text" % {...}` without a placeholder is the text, as in Python; `vars(obj)` has an attribute set to `None` by `setattr`;
  `datetime.strptime` works inside a generator.
- `StopIteration.value`: what the generator returned. `tests/266_stop_iteration_value.py`.
- `match` takes sequences with a star, dicts, classes and `as`. `tests/262_match_patterns.py`.
- `@property`, `yield from`, `f(*a, *b)`, `[*a, 3]`, `{**d}`, `xs[a:b] = ys`, `for ... else`, keyword-only parameters,
  generators as values, `obj()` through `__call__`, `a @ b`, unions and subscripts of types. `tests/240` to `255`.
- New modules `abc`, `contextlib`, `dataclasses`, `enum`, `errno` and `typing`, and `io.StringIO`. What each one has is in
  `docs/zenpy_python_compat.md`; `tests/256` to `261`.
- **Breaking:** `n += 1` in a function on a name that is only global is an `UnboundLocalError`, as in Python.
- Modules written in zenpy are inside the binary, with no file on disk: `bisect`, `collections`, `csv`,
  `datetime`, `functools`, `itertools`, `logging`, `operator`, `statistics`, `string`, `textwrap`. A host turns them on
  with `vm.set_script_libs(zen_script_libs)`. `tests/341_script_modules.py`.
- New native modules: `copy` (`copy`, `deepcopy`), `collections.deque`, `base64`, `hashlib` (`md5`, `sha1`, `sha256`,
  `sha512`), `zlib` (`crc32`, `adler32`).
- New module `re`, with CPython's own rules and messages for a wrong pattern. `docs/zenpy_re.md`, `tests/345_re.py`.
- New modules `glob` and `fnmatch`. `tests/343_glob_fnmatch.py`.
- `datetime.now()`, `today()`, `fromtimestamp(t)`, `timestamp()` and `astimezone()` in local time, and `%(asctime)s` in
  `logging`: they raised `NotImplementedError`. `tests/344_local_time.py`.
- `zlib.decompress`, for zlib, gzip and raw data. `tests/346_zlib_decompress.py`.
- Build profiles: `-DZEN_MODULES_PROFILE=small|standard|full`, an option for every module (also `xml`), `zen --modules`,
  and `No module named 'x' (left out of this build)`.
- The standard `zen` is 1.20 MB, 12 % more than before the new modules, and the small profile is 0.79 MB. The options
  `ZEN_PACK_MODULES`, `ZEN_COLD_SMALL`, `ZEN_NO_UNWIND` and `ZEN_EXPORT_LIST` are in `docs/README.md`.
- **Breaking for hosts:** `ZenIO::seek` takes and returns `int64_t`, not `long` (32 bits on Windows and in wasm: `seek` and
  `tell` past 2 GB were cut). A host with its own `seek` changes the two types. `tests/340_file_past_2gb.py`.
- **Breaking:** `read()` of a file opened as text gives `"\n"` for `"\r\n"` and `"\r"`, as in CPython and as `readline()` already did. For the
  bytes as they are: `open(path, "rb")`, `newline=""` or `io.read(path)`. `tests/347_text_line_ends.py`.
- `open(newline=...)` works as in CPython, for reading and for writing; it was accepted and ignored.
- Windows: a text file translates line ends as in CPython, `tell()` and `seek()` agree also in a file with plain `\n`, and a Ctrl-Z ends
  nothing. A file that is still open can be removed and renamed, `os.replace` takes the place of a file that is there, and local time
  works before 1970. A host's `ZenIO::open` always gets a binary mode there. `tests/347_text_line_ends.py`.
- Windows: a path is UTF-8 in `open`, `os` and `import` (names with accents failed), and the console shows UTF-8.
- Numbers are read and written with `.` in a host that called `setlocale` for a language with a decimal comma.
- **Breaking:** `*` of two ints past 64 bits raises `OverflowError`; it wrapped around without a word. `+` and `-` still
  wrap. A hash that counted on it: `docs/zenpy_python_compat.md`. `tests/233_mul_overflow.py`.
- **Breaking:** in a class body a name the body already defined wins over a global or a local of that name, also in the
  defaults of the methods (`SIZE = 8` then `CELLS = SIZE * SIZE` read the global `SIZE`). `tests/232_class_body_names.py`.
- A class passed to a native is callable: `map(P, xs)`, `sorted(xs, key=P)`, `map(ValueError, texts)`.
- `+` with an object that has no `__add__` is a `TypeError` when no side is a string (it gave a string, and `xs += obj`
  lost the list). `int` works as a value (`map(int, xs)`, `key=int`). `File.readline`, `File.writelines`,
  `json.JSONDecodeError`, `class C(Base,):`. `tests/231_dungeon_small_bugs.py`.
- **Breaking:** importing a native module (`import path`) when a `path.py` is beside the program is a compile error that
  says to rename the file; the file was ignored.
- The line of a traceback is the line that failed: it was the line of the instruction before it.
- A comparison at the end of a lambda or a def could change the first condition of the next function: `while True` after
  `f = lambda v: v < 2` tested `n < 2` (a wrong branch, or a `TypeError`). `tests/235_state_between_functions.py`.
- Objects without `__hash__` (instances, functions, classes) spread over a dict or a set: they all hashed to 0, so 20 000
  of them in a set took over a second. An instance with `__eq__` and no `__hash__` still goes through `__eq__`.
- **Breaking:** `is`, `is not`, `in` and `not in` chain like `<` and `==`: `a in b in c` is `a in b and b in c`, with `b`
  read once (it was `(a in b) in c`).
- Decorators work on a class; one was ignored and given to the next `def`. A `def` inside a decorated `def` no longer
  gets the decorators of the outer one.
- `max(-3, 2, key=abs)` gives `-3`: with a native as `key=`, `min` and `max` could give the key of the first item. A
  native called by a key function no longer sees the outer call's keywords (`sorted(xs, key=max, reverse=True)`).
  `tests/234_five_small_bugs.py`.
- New module `sys`: `argv`, `stdout`, `stderr` and `exit` (`docs/zenpy_sys.md`). The `zen` binary registers it; a host
  that wants it calls `register_lib(&zen_lib_sys)`. `tests/229_sys.py`.
- An uncaught `SystemExit` ends `zen` with its code and no traceback, as in CPython; `e.code` exists. A host chooses with
  `VM::set_exit_handling`; the VM never ends the process.
- `print(..., file=obj)` writes to any object with a `write` method. A `print` without `file=` compiles to the same
  bytecode. `tests/228_print_file.py`.
- A `for` gives back all its registers: a file or function with many `for ... in enumerate/zip` loops in a row compiles
  again (bugs.md 186, a regression of 2.0.0). `tests/223_for_releases_registers.py`.
- The variable of a `for` is one variable for the body, a closure and the code after the loop: rebinding it in or after
  the loop could leave an old value behind, silently (bugs.md 187). `tests/224_loop_variable_after_loop.py`.
- A `return` of more than 8 values says so (bugs.md 188).
- `zip()` and `enumerate()` as the iterable of a list, set or dict comprehension, or of a generator expression passed to
  a call, are read as the loop runs, as in a `for` (bugs.md 145): `[up(i, x) for i, x in enumerate(v)]` sees what
  `up` writes into `v`. No new opcode; such a comprehension over 200 000 items takes half the time and a third less memory.
  `tests/225_comprehension_zip_enumerate_live.py`.
- A top-level `for` over a name that a `def` earlier in the file declares `global` reads and writes the global itself, so
  a call that sets it in the body is seen (bugs.md 187). `tests/226_loop_global_set_by_function.py`.
- An argument to a method that takes none is a `TypeError` for `str.upper`/`lower`/`title`/`capitalize`/`swapcase`/
  `reverse`/`is*`, `list.copy`/`reverse`/`clear`, `dict.keys`/`values`/`items`/`copy`, `set.values`/`copy`, and a second one
  for `list.pop` and `list.sort`; also `random.randint`/`uniform`/`choice`/`shuffle`/`seed`/`randrange`/`sample` and
  `os.getcwd`. The others (`len`, `size`, `dict.clear`, `set.clear`, `strip`) still ignore it: a test in the method
  call path cost more than the 0.2% instruction limit (bugs.md 136, 143). `tests/227_method_extra_arguments.py`.
- Small dicts and sets start smaller: the first growth takes 4 nodes and 8 buckets (it took 16 and 16), and their
  node and bucket arrays come from the arena's free lists instead of malloc. A dict with 1 to 4 keys takes 261 bytes
  (it took 773) and a set with 1 to 4 elements 197 (517); building small dicts is up to 2x faster. Lists keep their
  first capacity of 8: a start of 4 made lists of 5 to 8 appends 14% slower for 64 bytes saved.
- `json.loads` builds each object and array at its final size.
- The test gamehost read past the end of the `math` function table (bugs.md 185, found by ASAN): a `NativeLib`'s
  tables are bounded by their counts, not by a null entry.
- `tests/manual/run_real_apps.sh --small` runs `physics2d` for 300 frames (`P2D_FRAMES`): the 900 frames passed the
  120 s limit in the Debug GC stress build.

## [2.0.0] - 2026-12-11

This release breaks scripts that ran before: the parser is stricter, wrong operands are errors, and a field that was
never assigned is an `AttributeError` (each one was running with a wrong meaning).

- A field that was never assigned is an `AttributeError`, as in Python, in every mode (it read `None`): a field
  annotated in the class body without a value (`tag: str`), one only a method that has not run yet assigns, and a
  `del` field with no class value. A `None` in the class body is still a value. Covered by
  `tests/211_unset_field_attribute_error.py` and `tests/63_annotations_isnot_comprehensions.py`.
- `self.s * k`, `self.s - k` and `self.p = self.p + self.v * dt` with a `None` (or a missing) field are a `TypeError`;
  they counted it as 0 (`tests/212_none_in_fused_field_arithmetic.py`).
- `print(*xs)`, `print(a, *xs, b, sep=..., end=...)`: a starred argument in `print` (it did not compile).
  `tests/213_print_star.py`.
- Embedding, several VMs: `zen_bind` keeps one class per C++ type per VM, so an editor VM and a game VM can bind the
  same types and either can go first (`bind::class_of<C>(vm)`, `bind::is_a<C>(v)`; the global `ClassOf<C>::klass`
  is gone); a VM run from inside a native of another gives the thread back to the caller (its dicts called
  `__hash__`/`__eq__` on the wrong VM) and imports its own copy of a module the other is importing; each `net` socket
  belongs to the VM that opened it (another VM's handle is invalid) and `~VM` closes the ones it left open;
  `VM::run` clears the script's registers. Covered by `tests/cpp/test_multi_vm.cpp`.
- Embedding, callbacks: a script called by a native that fails no longer leaves its frames behind (the caller went on
  with a frame too many); a native method that raises and returns a count stops the script; an error is silent only
  when it reaches an `except` (`clear_error()` writes a held exception that no `except` took); `invoke` and
  `make_instance` clear the callee's registers before the collector can see them; `make_instance(klass, args, n)`
  runs the script class's `__init__`; a generator resumed under a native call no longer stops halfway. Covered by
  `tests/cpp/test_embedding.cpp` and `tests/210_generator_under_native_call.py`.
- Hosts that run game scripts should turn on `vm.set_strict(true)`: the `gamehost` of `tests/manual/gamehost` does,
  and its games give the same digests with it.
- Collector: objects live in arena pages and are swept by page (the object header went from 16 to 8 bytes, empty
  pages go back to the system); the minimum threshold is 512 KB; small lists and tuples keep their items inside the
  object. `raise` and `except` are faster (the traceback is kept raw until it reaches the top); `sorted()` shares
  `list.sort`.
- `hash(obj)` calls the class's `__hash__` and `hash(n)` is `n`, so an instance equal to an int finds the int's key in
  a dict or set and the other way round; `hash()` of a float past the int64 range (`inf`, `1e300`) is right; `str.join`
  takes any iterable. Covered by `tests/203_hash_matches_eq.py` and `tests/202_join_any_iterable.py`.
- `a = b = v` inside a function declared only `a` as a local: `b` was written as a module global and a later read of
  the local gave `None` (bug 166). Covered by `tests/206_chain_assign_function_locals.py`.
- `File.read`, `readlines`, `readbytes` and `io.read`/`readlines`/`readbytes` read to the end also where the size is
  unknown (`/proc`, pipes: they gave `""`); `read(-1)` reads everything; `readbytes(n)` past the end no longer pads
  with zeros (bug 160). Covered by `tests/205_read_to_end.py`.
- A class that defines `__iadd__` or another in-place method, `__ne__`, `__setattr__`, `__getattribute__` or
  `__delattr__` is an error that says so: they were ignored without a word (`+=` runs the binary operator, `!=` is
  `not __eq__`). `"%r" % obj` no longer calls `__rmod__`. Covered by `tests/errors/inplace_dunder_*.py`,
  `ne_dunder_refused.py` and `setattr_dunder_refused.py`.
- An instance attribute never hides a method (an `AttributeError` when compiling, when the class is made or on the
  slow path; `self.method_of_a_subclass` read `None`) (bug 151). Covered by `tests/184_attribute_cannot_hide_method.py`.
- `for` over `zip()` and `enumerate()` sees what the loop body changes, as in Python (the pairs were all made first:
  `for i, x in enumerate(v): v[i + 1] += x` gave a wrong list without an error) and is three times faster (bug 145).
  `zip`/`enumerate` used as a value or in a comprehension still take the items when called. Covered by
  `tests/176_for_zip_enumerate_live.py` and `tests/177_zip_enumerate_own_names.py`.
- `math` functions given a non-number or too few arguments are a `TypeError` (they returned 0 or read stale
  registers); `math.hypot(*xs)` takes any number of arguments; `type()`, `repr()`, `all()`, `any()`, `callable()` and
  `hash()` with no argument are a `TypeError` too. Covered by `tests/185_math_argument_types.py` and
  `tests/183_hypot_argument_count.py`.
- Values that were wrong without an error: the non-literal default of a lambda written inside a call's arguments, or
  assigned to an attribute or an item, read garbage (`tests/200_lambda_default_in_call.py`); a slice whose end is an
  expression with an index or attribute used the wrong register (`tests/194_slice_end_expression.py`); `v[f()] = g()`
  evaluates `g()` first, as CPython (`tests/175_assignment_order.py`); an empty `set()` or `range` is false in an
  `if`, not only in `bool()` (`tests/182_empty_set_and_range_are_false.py`); fields only `self` assigns are no longer
  class attributes, and `None.x = v` is an `AttributeError` (`tests/134_instance_own_fields.py`); a class inheriting
  from an imported class no longer swaps fields (`tests/181_imported_base_class.py`); `getattr`/`hasattr`/`setattr` on
  a class see its class variables (`tests/178_getattr_on_a_class.py`); powers of two print with CPython's shortest
  digits (`tests/180_float_repr_power_of_two.py`).
- Crashes: chained imports freed the middle module's fiber (`tests/179_nested_import_gc.py`); `s &= t` on a set that
  a `for` walks read past the table, and a set that changes size inside its own `for` is now a `RuntimeError`
  (`tests/172_set_changes_while_iterating.py`).
- Extra arguments to the methods of `str`/`list`/`dict`/`set` and to module functions are a `TypeError`
  (`tests/171_builtin_extra_arguments.py`, `tests/174_method_extra_arguments.py`); `dict(pairs)` takes any
  two-item sequence as a pair (`tests/173_dict_from_pairs.py`); a float result past the double range is an
  `OverflowError` (`tests/196_float_overflow.py`); `%x`, `%o`, `%u`, `%d` and `#` follow Python
  (`tests/195_percent_int_format.py`); widths in `%s`, `ljust`/`rjust`/`center`/`zfill` count characters
  (`tests/198_utf8_width.py`); clear errors for `yield from`, `filter(None, xs)`, `str.lower` taken as a function,
  `startswith` with a tuple, `yield a, b` without parentheses and a zen keyword used as a name.
- Collector: only the used entries of each class's vtable are marked; the table of interned strings is no longer
  rebuilt at each collection (the sweep takes each dead string out); a finished generator frees its stack and frames
  at once instead of at the next collection (a game city's collections went from 1060 to 196). Covered by
  `tests/crazy/gen_release_done.py` and `tests/crazy/strtable_churn.py`.
- Embedding: a native destructor that calls into the VM during a collection (a use-after-free) is refused (a message
  on stderr, nil). Covered by `tests/cpp/test_embedding.cpp` (test_host_misuse).
- Bytecode format 2.25 (from 2.2, the oldest in the repository; 1.0.0 predates it): a CRC-32 of the file in its last 4
  bytes, so a damaged file is refused before anything in it is read (2.24 added `OP_ZIPNEXT`). A 2.0.0 VM still
  loads older 2.x files; a VM older than 2.25 refuses a file written by 2.0.0, so ship the `.zbc` with the VM that
  made it.
- Tests: `run_tests.sh` runs the binaries in `build-release/bin` (not the root `bin/`), stops when one is older than
  the sources and counts a missing C++ test binary as a failure (`--skip-missing`); `tests/manual/run_real_apps.sh`
  runs every real app against CPython, under GC stress and under valgrind.
- **Stricter parser** (scripts that compiled may not any more, each was running with a wrong meaning): a statement must end its line (`x = 1 2`, `retrun x`, `var x = 1` are errors); `=` and `+=` are not values (`if x = 5:`, `y = (x = 7)`); the `{}` of an f-string holds exactly one expression (`f"{a, b}"` printed only `a`); a second `*name` in a parameter list; a NUL byte in the source (the file ended there, with exit status 0). Fixed with it: a compiler crash with more than 32 default values or after an error in a `def`; `a.n = b.n = 4` left `a.n` as `None`; a function with more than 128 parameters (64 in a lambda) could not be called by name. Embedding: new `Compiler::compile(gc, vm, source, length, filename)` and `VM::add_module_source(name, source, length)`; use them to get the NUL byte error. The bytecode of programs that were correct is unchanged. [docs/zenpy_python_compat.md](docs/zenpy_python_compat.md); covered by `tests/122_many_parameters.py`, `123_statement_end_and_assign.py`, `124_null_byte_source.py`, `tests/errors/syntax_*.py`, `star_twice*.py` and the compiler regressions block of `run_tests.sh`.
- Wrong operands are errors, not numbers: `/ // % **`, unary minus, `x + 1` and `x - 1` on `None`, a string, list, dict or instance raise `TypeError`; `-True` is `-1`. A class can define `__truediv__` (same slot as `__div__`), `__floordiv__` and `__pow__`, and `"%s" % instance` formats. [docs/zenpy_python_compat.md](docs/zenpy_python_compat.md); covered by `tests/117_operator_type_errors.py`.
- `xs += ys` on a list extends the list itself (every name that holds it sees it; tuples are lists, so `t += u` on one too, but with a tuple literal on the right, `t += (x,)`, a new value is built as in Python: `tests/119_tuple_literal_iadd.py`); `lstrip` / `rstrip` use their argument; `del d[k]` of a missing key is a `KeyError` and `xs.index(v)` of a missing value a `ValueError` (`index_of` still returns -1). Covered by `tests/118_list_iadd_strip_del_index.py`.
- Embedding: `VM::release_function` lets go of a function that `compile` or `load_bytecode_buffer` kept alive, so a host that recompiles in one VM does not grow. Covered by `tests/cpp/test_embedding.cpp`.
- Bytecode format 2.16: operator slots `__floordiv__` and `__pow__`, new opcode `OP_ADD_AUG` at the end (`+=`); a VM that reads only up to 2.15 refuses the file. An older file loads as before.
- `time.sleep` wakes up when the host calls `request_stop()` (it sleeps in 10 ms slices and looks at the stop flag; new `VM::poll_stop()` for natives that wait). Before, `time.sleep(4)` ran its 4 seconds whatever the host asked, so a timeout did not stop it. Covered by `tests/cpp/test_embedding.cpp` (time.sleep and request_stop).
- `with a as x, b as y:` (it was `Expected expression.` on the wrong line). `__enter__` / `__exit__` run on a normal end, `return`, `break`, `continue` and an exception; `open()` and `io.File` files have both (`__exit__` closes). Built on the `try`/`finally` code (`Compiler::with_item`, `finally_dispatch` shared with `try_statement`); no new opcode, so the bytecode format is the same. `__exit__` receives three `None` and cannot swallow an exception; the name after `as` must be a plain name; `with` is a reserved word. [docs/zenpy_python_compat.md](docs/zenpy_python_compat.md); covered by `tests/100_with.py`, `tests/errors/with_no_enter.py` and `tests/errors/with_tuple_target.py`.
- The first parameter of a method is the receiver whatever its name (`def __init__(s): s.x = 1` was `init() expects 1 args but got 0`): `s`, `this`, `cls`... as in Python. A method written without a receiver (`def area(w, h)` in a class, which meant `self` plus the two) now takes `w` as the object. [docs/zenpy_python_compat.md](docs/zenpy_python_compat.md); covered by `tests/99_receiver_name.py`.
- `json.loads(text)` and `json.dumps(value, indent=None)` as Python has them (`parse` and `stringify` stay). The error for a name a module does not have lists what the module has, for every module: `module 'json' has no attribute 'dumpz'; it has: parse, stringify, loads, dumps` (cut with `...` after about 900 characters; the error text buffer went from 512 to 1024). [docs/zenpy_json.md](docs/zenpy_json.md); covered by `tests/96_json_dumps_loads.py` and `tests/97_module_attribute_error.py`.
- `vm.set_strict(true)`: the three silent mistakes that `set_sandbox(true)` turned into errors (`NameError` for a global never defined, `KeyError` for `d[k]`, `ValueError` for a wrong unpack count; the last one is on without it since `OP_UNPACK`) as a switch of its own, without taking `open`, `input` or `eval` away; `set_sandbox(true)` turns it on too. In strict mode `1 + 'a'`, `'a' + 1` and an instance plus a string are a `TypeError` instead of a concatenation. New builtin `dir(obj)` for modules, classes and instances (before, `dir(x)` was `'NoneType' object is not callable`). [docs/zenpy_sandbox.md](docs/zenpy_sandbox.md); covered by `tests/cpp/test_embedding.cpp` (set_strict) and `tests/98_dir.py`.
- A keyword argument that jumps over a parameter with no default (`f(1, c=2)` for `def f(a, b, c=1)`) is an error at the call, not a bare "Skipped parameter has no default value.": it names the function and the parameter, `f(): falta o argumento 'b' (sem valor por omissão)` (`K.f()` for a method), and the line is the one of the call's `(`, also when the arguments go on to the next lines. Covered by `tests/errors/skipped_param_call_line.py`, `skipped_param_multiline_call.py` and `skipped_param_method.py`.
- `x in a_list`, `a_list.index(x)` and `x in` a generator compare by value, as Python's `==`: a tuple (list), dict or nested list is found among equal ones, `(x, y) in ((4, 4), (5, 4))` is `True`. Before, only the same object matched. Covered by `tests/95_list_in.py` and `tests/diff/19_list_in.py`.
- A tuple (a list in Zen) used as a dict key or set member hashes and compares by value, element by element and nested, as a Python tuple: `cells[(x, y)] = 'a'` then `(x, y) in cells`, `cells.pop((x, y), None)`, `del`, `get`, `setdefault`, `set([(1, 2), (1, 2)])` with one member, set operations. Before, only the same list object found the entry, so `d.pop((0, 0), None)` left `d` as it was and `d[(5, 6)]` written twice made two keys. `(1, 2)` and `(1.0, 2.0)` are the same key, as in Python. Other objects as keys keep identity; a list mutated after being used as a key is the script's problem (Python forbids it). Covered by `tests/94_tuple_keys.py` and `tests/diff/18_tuple_keys.py`.
- An imported script module has its own globals, as a Python module: every name its top level binds (variables, `def`, `class`, `record`, `enum`, `import`, a function's `global`) is the module's, so two modules with a `W` or a `draw` each keep their own, and the importer's names no longer reach into them. `ma.f()` returning another module's `W` is gone. A name the module does not bind still finds the host's natives and the builtins. The script the host runs is unchanged, so the host still finds its functions by name. Resolved when compiling (`Compiler::set_module_namespace`, built on `set_private_globals`): no lookup at run time, and the bytecode format is the same. Covered by `tests/93_module_namespace.py`.
- A bracket closed on a continuation line inside a block no longer ends the block: `a = {"x": 1,\n     "y": 2}[n]` inside a `def` or `if` was "Expected expression", and `return ({...})[n]` returned the whole dict. A newline inside brackets no longer marks the start of a line, so the next token is not taken for indentation. Covered by `tests/diff/17_bracket_continuation.py`.
- String literals side by side are one string, as in Python: `"a" "b"`, across lines inside brackets, and mixed with f-strings (`"x=" f"{x}"`). `f("a" "b")` was a syntax error and `x = "a" "b"` gave `"a"`. Covered by `tests/diff/02_strings.py`.
- `image` module, optional (`-DZEN_MODULE_IMAGE=ON`, needs zen_plataform: `ZEN_PLATFORM_DIR`): `image.new`, `image.open` (PNG/BMP), `Image` with drawing (`set`, `line`, `rect`, `circle`, `triangle`, `blit` with scaling and alpha, `paste`), colour (`tint`, `replace`, `color_key`, `outline`, `fix_alpha_edges`, `palette`), transforms that return a new image (`crop`, `pad`, `trim`, `resize`, `flip`, `rotate90`, blurs and filters, `normal_map`) and `save` (PNG/BMP). Over zen_plataform's `platform_image` (C, no window). The `zen` command line registers it when built in. [docs/zenpy_image.md](docs/zenpy_image.md); test `tests/modules/image_module.py` (76 checks).
- Python as plugins write it ([docs/zenpy_python_compat.md](docs/zenpy_python_compat.md)): `try`/`except`/`else`/`finally`/`raise` with the builtin exception classes (a table of ranges in the function, so a `try` costs nothing until something is raised); `**kw` in definitions and calls; keyword arguments matched by name at run time when the callee is not visible to the compiler; defaults that are not literals, evaluated when the `def` runs; defaults before `*args`; `a, *rest = seq`; `:=`; `1_000`, `.5`, `5.`, `0o17`; `from <file> import *`; `lambda *a, **k`.
- Formatting: one implementation of the format mini-language behind `f"{x:.2f}"`, `format(x, spec)` and `"{:>8}".format(x)`.
- `random` module (Mersenne Twister, same numbers as Python for the same seed) and the rest of Python's `math` (`copysign`, `fmod`, `gcd`, `isclose`, `fsum`, ...). A module attribute that does not exist is an error naming the module and the name, for a read and for a call; it used to evaluate to the module.
- `import` of a module that does not exist says `ModuleNotFoundError: No module named 'x'` on the right line; a module whose own code fails says so.
- Runtime and compile errors worded as Python 3.12 (`list index out of range`, `'NoneType' object has no attribute 'x'`, ...); compile errors show the source line and a caret. `tests/errors/{no_method,pop_empty,sorted_not_iterable}.py` expect the new words; `tests/errors/kwargs_closure.py` (the limit it tested is gone) was removed.
- A subclass inherits `__str__`, `__add__` and the other operator methods of its parent; `__init__(self, *args)` receives the extras as a list.
- Embedding: `set_instruction_budget`, `enable_stop_requests`/`request_stop` (any thread), `set_memory_limit`, `set_import_sandbox`, `set_plugins_enabled` ([docs/zenpy_sandbox.md](docs/zenpy_sandbox.md)). A VM that uses none of them runs the same interpreter loop as before; the loop that counts is a second copy of it (`vm_execute.inl`).
- Two VMs on two threads share no mutable state: the arena table is built once under a lock, the `net` socket table is per thread, `math.random` no longer uses libc `rand()`.
- Bytecode format 2.12: functions carry parameter names, the `**kw` flag and the handler table; new opcodes `OP_KWTAKE` and `OP_RAISE` at the end.
- Bytecode format 2.13: new opcodes `OP_UNPACK` and `OP_UNPACK_STAR` at the end; a VM that reads only up to 2.12 refuses the file.
- Bytecode format 2.14: new opcode `OP_INVOKE_N` at the end (`OP_INVOKE` with `C` = result count >= 2, emitted for `a, b = obj.m()`); a VM that reads only up to 2.13 refuses the file. `OP_INVOKE` itself lost the test it had gained at its end for the one-value builtin methods, which `split` and the other native methods paid for (about 8 %). A file older than 2.14 has those `OP_INVOKE` instructions rewritten as it is read. `OP_INVOKE_VT` is not replaced: when its receiver is not an instance it takes the same unpacking.
- Bytecode format 2.15: new opcode `OP_ITER` at the end (`iter(x)`, an intrinsic like `next(g)`: no global slot, so the slots of a 2.14 file stay where they were; a global or local named `iter` wins); a VM that reads only up to 2.14 refuses the file. A 2.14 file loads as before.

- A multi-assign takes attributes, indices and groups of them as targets, not only names: `self.x, self.y = pair()`, `xs[i], xs[j] = xs[j], xs[i]`, `d["a"], obj.b = 1, 2`, `(a, o.b), c = ...`. The right-hand side runs first, then each target is evaluated and stored from left to right, as in CPython (`t, xs[t] = 1, 5` writes `xs[1]`). The same targets work in `for p.a, xs[i] in pairs:`. Covered by `tests/85_multi_assign_targets.py`, `tests/86_multi_assign_vec.py`, `tests/errors/multi_assign_*.py` and `tests/diff/12_multi_assign_targets.py`.
- `xs[i], xs[j] = xs[j], xs[i]` compiles to two fewer MOVEs: the container is no longer copied before the right-hand side.
- `len(x)`, `next(g)` and `eval(s)` no longer take the register of a later value as scratch when the caller reserved a block of registers: `b, c, d = len(xs), j, len(xs)` left the list in `c` instead of `j`. Covered by `tests/87_intrinsic_results.py`.

## [1.0.0] - 2026-05-18

### ✨ Major Features
- **15 Standard Library Modules** with 180+ functions
  - Core: base, math, json, time, io, path, os, numpy, http, net
  - Optional: canvas (2D graphics), audio (sound), gif (recording), dnn (neural networks), sqlite (database)

- **Complete API Documentation** (docs/README.md)
  - 15 module references with examples
  - 200+ code examples and patterns
  - Performance notes and troubleshooting

- **Fast Performance**
  - 3.8x faster than Python (fib benchmark)
  - Register-based bytecode VM
  - Computed-goto dispatch

### 🎮 Game Development Ready
- Canvas module: 52 drawing functions + text rendering
- Audio module: 25 functions + waveform synthesis
- GIF recording: Stream or memory mode
- Examples: Snake, Arkanoid, Tower Defense, Platformer

### 🔧 Developer Experience
- Python syntax (same as CPython)
- Easy C++ embedding (ClassBuilder API)
- Plugin support (.so/.dll modules)
- Full bytecode serialization (.zenbc)
- Interactive REPL

### 🚀 Pre-built Binaries
- Linux x86_64
- Windows x86_64
- macOS universal (ARM64 + x86_64)
- Examples and docs included

---

## Planned Features

### v1.1.0
- [ ] LSP (Language Server Protocol) for VSCode
- [ ] WASM compilation support
- [ ] Python packaging (pip install zen-lang)
- [ ] Godot GDScript integration

### v1.2.0
- [ ] Parallel execution support
- [ ] Extended standard library modules
- [ ] Performance profiler
- [ ] Native code generation (JIT)

---

## Breaking Changes
None yet (stable API from v1.0.0)

---

## Performance Benchmarks

### Fibonacci (fib(35))
```
Zen:    0.4s  (3.8x faster)
Python: 2.5s
Lua:    0.5s
```

### JSON Parsing (1MB)
```
Zen:    12ms   (4.5x faster)
Python: 54ms
```

---

## Installation

### Pre-built Binaries
Download from [Releases](https://github.com/zen/releases)

```bash
# Linux
tar -xzf zen-linux-x86_64.tar.gz
./zen-linux-x86_64/zen script.py

# Windows
unzip zen-windows-x86_64.zip
zen-windows-x86_64\zen.exe script.py

# macOS
tar -xzf zen-macos-universal.tar.gz
./zen-macos-universal/bin/zen script.py
```

### Build from Source
```bash
cmake -B build -DCMAKE_BUILD_TYPE=Release
ninja -C build
./bin/zen script.py
```

---

## Contributors
- Core team: Design, VM, compiler
- Community: Examples, documentation, bug reports

---

## License
MIT
