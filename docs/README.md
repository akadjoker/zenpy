# Zen Programming Language — Standard Library Reference

API documentation for the modules built into the Zen VM.

The graphics, audio and engine modules (`canvas`, `audio`, `gl`, `raylib`,
`sdl2`, `glm`, `sqlite`, the ZenEngine API, …) are built by the runners in
**zenpy_projects** and documented there — this repository ships the VM, the CLI
and the tests.

---

## Core Modules (50)

Always available in the `zen` binary.

| Module | Description | Functions |
|--------|-------------|-----------|
| [**base**](zenpy_base.md) | Core functions, arrays, maps | 41 functions + 2 classes |
| [**math**](zenpy_math.md) | Mathematics, trigonometry, and Python's `math` functions | 67 functions + 5 constants |
| [**random**](zenpy_random.md) | Python's `random`, same numbers for the same seed | 16 functions + `Random` |
| [**heapq**](zenpy_heapq.md) | Python's `heapq`: a priority queue in a list | 5 functions |
| [**struct**](zenpy_struct.md) | Binary packing/unpacking | 5 functions |
| [**json**](zenpy_json.md) | JSON parsing and serialization | 6 functions + patterns |
| [**re**](zenpy_re.md) | Regular expressions with Python's syntax | 11 functions + 2 classes |
| [**time**](zenpy_time.md) | Timing, delays, performance | 4 functions + patterns |
| [**io**](zenpy_io.md) | File and stream I/O | 8 functions + 1 class |
| [**path**](zenpy_path.md) | Path manipulation | 7 functions + patterns |
| [**os**](zenpy_os.md) | Operating system interface | 10 functions + patterns |
| [**glob**](zenpy_glob.md) | The paths that match a pattern, `**` too | 3 functions |
| [**fnmatch**](zenpy_fnmatch.md) | Names against shell patterns | 3 functions |
| [**sys**](zenpy_sys.md) | Arguments, stdout and stderr, exit status | 1 function + `argv`, `stdout`, `stderr` |
| [**numpy**](zenpy_numpy.md) | Numerical computing | 40 functions + patterns |
| [**xml**](zenpy_xml.md) | XML parsing and writing | |
| [**collections**](zenpy_collections.md) | Python's `Counter`, `defaultdict`, `OrderedDict`, `namedtuple`, `ChainMap` | 5 classes |
| [**deque**](zenpy_deque.md) | `from collections import deque`: a list with two ends | 1 class |
| [**itertools**](zenpy_itertools.md) | Python's `itertools`, lazy | |
| [**functools**](zenpy_functools.md) | `reduce`, `partial`, `cmp_to_key`, `lru_cache`, `cache` | |
| [**dataclasses, enum, contextlib, abc, errno**](zenpy_python_compat.md) | The usual part of Python's modules; the page says what is missing | |
| [**operator**](zenpy_operator.md) | The operators as functions, `itemgetter`, `attrgetter` | |
| [**copy**](zenpy_copy.md) | `copy` and `deepcopy` | 2 functions |
| [**bisect**](zenpy_bisect.md) | Search and insert in a sorted list | |
| [**string**](zenpy_string.md) | Python's constants, `Template`, `capwords` | |
| [**textwrap**](zenpy_textwrap.md) | `wrap`, `fill`, `dedent`, `indent`, `shorten` | |
| [**argparse**](zenpy_argparse.md) | Python's command lines, with its help and messages | |
| [**optparse**](zenpy_optparse.md) | The older command lines, for scripts that use them | |
| [**unittest**](zenpy_unittest.md) | `TestCase`, the assertions and the runner of Python | |
| [**urllib.parse**](zenpy_urllib_parse.md) | Addresses and their `%xx` texts, `urlencode`, `parse_qs` | |
| [**pathlib, shutil, tempfile**](zenpy_pathlib.md) | `Path`; copy, move and remove folders; temporary files | |
| [**fractions**](zenpy_fractions.md) | `Fraction` | 1 class |
| [**threading**](zenpy_threading.md) | The locks, for one thread | |
| [**warnings, traceback, gc, types, platform, timeit, pprint, html, shlex, getopt, queue, binascii**](zenpy_small_modules.md) | The used part of each | |
| [**datetime**](zenpy_datetime.md) | Dates, times and intervals | |
| [**csv**](zenpy_csv.md) | Reading and writing CSV | |
| [**statistics**](zenpy_statistics.md) | Mean, median, deviation, quantiles | |
| [**logging**](zenpy_logging.md) | Python's `logging`: loggers, handlers, formats | |
| [**base64**](zenpy_base64.md) | Base64, base32 and base16 | |
| [**hashlib**](zenpy_hashlib.md) | `md5`, `sha1`, `sha256`, `sha512` | |
| [**zlib**](zenpy_zlib.md) | `crc32`, `adler32` and `decompress` (no `compress`) | 3 functions |
| [**http**](zenpy_http.md) | HTTP client operations | 5 functions + patterns |
| [**net**](zenpy_net.md) | Network sockets & UDP | 13 functions + patterns |

Optional, off by default (`-DZEN_MODULE_IMAGE=ON`, needs zen_plataform):

| Module | Description | Functions |
|--------|-------------|-----------|
| [**image**](zenpy_image.md) | Draw, load, edit and save PNG/BMP images, no window | 3 functions + `Image` (36 methods) |

---

### Which modules a build has

`zen --modules` lists the ones inside the binary. A build chooses a profile and changes single modules:

```bash
cmake -B build -DZEN_MODULES_PROFILE=small       # the language and its builtin functions, nothing to import
cmake -B build                                   # standard: every module above
cmake -B build -DZEN_MODULES_PROFILE=full        # and image
cmake -B build -DZEN_MODULE_NET=OFF -DZEN_MODULE_HTTP=OFF
```

The list, with the profile of each module and what it imports, is `libzen/modules.cmake`. The import of a module that was
left out is a `ModuleNotFoundError` that says so.

The modules written in zenpy itself (`libzen/stdlib/*.py`) are kept packed in the binary (`-DZEN_PACK_MODULES=OFF`: as text): nothing is read from the disk,
the first `import` compiles them, and a file of that name beside the program is used instead, as in Python. In an error
they are `<zen>/name.py`. A host gives them to its scripts with `vm.set_script_libs(zen_script_libs)`.

### Options for size and start-up

| Option | Default | What it does |
|--------|---------|--------------|
| `ZEN_PACK_MODULES` | ON | the modules written in zenpy are kept packed; an import unpacks its own |
| `ZEN_COLD_SMALL` | ON | Release: the compiler and the modules that wait for the system are built with `-Os`, the interpreter keeps `-O3` |
| `ZEN_NO_UNWIND` | ON for this repository's Release `zen`, OFF in a host | no exceptions, RTTI and unwind tables. A native that throws a C++ exception through a script call needs it OFF |
| `ZEN_EXPORT_LIST` | the same | plugins see only the functions in `cli/exports.txt` |
| `ZEN_NO_LIBSTDCXX` | OFF | `zen` needs only the C library (gcc 13 or clang, with `ZEN_NO_UNWIND`) |
| `ZEN_STRIP` | OFF | Release: no symbol table |
| `ZEN_SMALL_FIBERS` | OFF | a coroutine takes as many call frames as its stack can hold |
| `ZEN_GC_SKIP_MAIN_FIBER` | OFF | the first collection does not count the stack of the main program |

---

## A module the host registers

- [**subprocess**](zenpy_subprocess.md): `run`, `Popen`, pipes, timeouts, Linux and Windows. Only the `zen` command line registers it.

---

## Language and embedding

- [Python the way plugins write it](zenpy_python_compat.md): exceptions, `**kw`, `:=`, `a, *b = x`, formats, messages
- [Running scripts you do not trust](zenpy_sandbox.md): instruction budget, stop request, memory limit, imports, threads

---

## Quick Navigation

**Data processing:** [numpy](zenpy_numpy.md) · [json](zenpy_json.md) · [struct](zenpy_struct.md)

**Network applications:** [http](zenpy_http.md) · [net](zenpy_net.md)

**System scripts:** [os](zenpy_os.md) · [io](zenpy_io.md) · [path](zenpy_path.md) · [time](zenpy_time.md)

---

## Import Syntax

```python
import base     // Core (always available)
import math
import struct
import json
import time
import io
import path
import os
import numpy
import http
import net
```

---

## Common Patterns

### Hello World
```python
print("Hello, World!")
```

### File I/O
```python
import io

f = io.open("data.txt", "w")
f.write("Hello")
f.close()

data = io.read_all("data.txt")
```

### JSON
```python
import json

data = {name: "Alice", score: 100}
json_str = json.stringify(data)
parsed = json.parse(json_str)
```

### HTTP Request
```python
import http

response = http.get("https://api.example.com/data")
print(response)
```

---

## Error Handling

Most functions return `nil` or throw exceptions on error. Check documentation for specific error behavior.

```python
import io

f = io.open("missing.txt", "r")
if f == nil:
    print("File not found")
```

---

## Memory Management

- Automatic garbage collection
- No manual memory management needed
- Arrays and maps resize dynamically

---

## Thread Safety

**Note:** Zen is single-threaded. Use explicit serialization for multi-threaded code.

---

## Platform Support

Every row below is built and checked by CI on each push
(see [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)).

| Platform | Build | Test suite | Notes |
|----------|-------|------------|-------|
| Linux x86-64 | ✅ gcc + clang | ✅ | Debug builds run under ASan/UBSan |
| Windows x86-64 | ✅ MSVC + mingw | ✅ (MSVC) | mingw job cross-compiles from Linux |
| macOS arm64 | ✅ | ✅ | |
| Web (wasm) | ✅ emscripten | ✅ under node | `zen.js` + `zen.wasm`, NODERAWFS |
| Android | ✅ NDK, arm64-v8a / armeabi-v7a / x86_64 | — | artifact only, no device in CI |

---

**Total Coverage:** 31 modules
