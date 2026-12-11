# Changelog

All notable changes to Zen are documented in this file.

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
