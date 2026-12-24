# Zen `sys` Library Reference

Import with: `import sys` (or `from sys import argv`)

The part of Python's `sys` that a script run from the command line needs.

| Name | Description |
|------|-------------|
| `sys.argv` | list of strings: the script as it was given, then its arguments (`["-e"]` for `zen -e`) |
| `sys.stdout` | `write(str)` and `flush()`: where `print` writes |
| `sys.stderr` | `write(str)` and `flush()`: where error messages go |
| `sys.stdin` | `read()`, `readline()`, `readlines()` and `for line in sys.stdin` |
| `sys.exit([code])` | raises `SystemExit(code)` |
| `sys.platform` | `"linux"`, `"darwin"`, `"win32"`... |
| `sys.maxsize`, `sys.byteorder` | `2**63 - 1`, `"little"` or `"big"` |
| `sys.version`, `sys.version_info` | the Python it follows: `"3.12.0 (zenpy)"`, `[3, 12, 0]` |

```python
import sys

if len(sys.argv) < 2:
    sys.exit("usage: zen count.py FILE")     # text on stderr, exit status 1

print("reading", sys.argv[1], file=sys.stderr)
sys.stdout.write("no newline")
sys.exit(3)                                  # exit status 3
```

`sys.exit` is an exception, as in Python: `finally` blocks run, `except Exception` does not catch it, `except SystemExit as e`
does (`e.code` is the argument). Not caught, it ends the program with no traceback: no code or `None` is status 0, an
integer is itself, anything else is written to stderr and is status 1. `os.exit(code)` still ends the process at once.

## Differences from Python

- Only the names above: no `path`, `modules`, `getsizeof` or
  `getrecursionlimit`. Each is an `AttributeError`.
- `write` returns the length in bytes, as `len` counts it.
- `print` always goes to the real standard output: putting another object in `sys.stdout` does not redirect it. Use
  `print(..., file=obj)`.

## For a host

The `zen` binary registers the module; a VM does not have it unless the host asks:

```cpp
vm.register_lib(&zen::zen_lib_sys);
zen::set_sys_argv(argc, argv);     // optional: without it sys.argv is [""]; the strings are not copied
vm.set_exit_handling(true);        // optional: an uncaught SystemExit is an end, not an error message
vm.run(fn);
if (vm.exit_requested())
    status = vm.exit_status();
```

The VM never ends the process for a `SystemExit`: a script's `sys.exit()` cannot close the host. Without
`set_exit_handling` it is reported like any other uncaught exception. `-DZEN_MODULE_SYS=OFF` leaves the module out.
