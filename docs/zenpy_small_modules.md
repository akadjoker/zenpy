# Small modules: warnings, traceback, gc, types, platform, timeit, pprint, html, shlex, getopt, queue, binascii

Written in zen (`libzen/stdlib/`), with the names of Python's modules.

| Module | What it has | Differences |
|--------|-------------|-------------|
| `warnings` | `warn`, `simplefilter`, `filterwarnings`, `resetwarnings`, `catch_warnings(record=...)` | the line on stderr is `UserWarning: text`, with no file or line; one filter for all categories |
| `traceback` | `print_exc`, `format_exc`, `print_exception`, `format_exception`, `format_exception_only`, `extract_tb`, `format_list`, `format_tb`, `print_tb` | no `^^^^` line, no `print_stack`; `e.__traceback__` is a list (file, line, function, ...) |
| `gc` | `collect`, `enable`, `disable`, `isenabled` | `collect()` answers 0 |
| `types` | `SimpleNamespace`, `FunctionType`, `LambdaType`, `MethodType`, `GeneratorType`, `NoneType` | the types are only for `isinstance` |
| `platform` | `system`, `python_version`, `python_version_tuple`, `python_implementation`, `platform` | `platform()` is `system()` |
| `timeit` | `timeit`, `repeat`, `Timer`, `default_timer` | text sees the names of the program, with or without `globals=`; an error in it is a `RuntimeError` |
| `pprint` | `pprint`, `pformat`, `pp` | long strings are not cut; no `depth`, no `compact` |
| `html` | `escape`, `unescape` | `unescape` knows the numbers and the most used names |
| `shlex` | `split`, `join`, `quote` | |
| `getopt` | `getopt`, `gnu_getopt`, `GetoptError` | |
| `queue` | `Queue`, `LifoQueue`, `PriorityQueue`, `SimpleQueue`, `Empty`, `Full` | one thread: what would wait raises at once |
| `binascii` | `hexlify`, `unhexlify`, `b2a_base64`, `a2b_base64`, `crc32` | bytes are `str` |
