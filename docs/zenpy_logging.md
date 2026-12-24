# Zen `logging` Library Reference

Import with: `import logging`

Written in zen (`libzen/stdlib/logging.py`).

| Name | Description |
|------|-------------|
| `basicConfig(level=, format=, datefmt=, style=, filename=, filemode=, stream=, handlers=, force=)` | sets up the root logger |
| `getLogger(name=None)` | one logger per name; `a.b` is a child of `a` |
| `debug`, `info`, `warning`, `error`, `exception`, `critical`, `log(level, ...)` | on the module and on a logger |
| `Logger` | `setLevel`, `getEffectiveLevel`, `isEnabledFor`, `addHandler`, `removeHandler`, `hasHandlers`, `getChild`, `propagate`, `disabled` |
| `StreamHandler`, `FileHandler`, `NullHandler`, `Handler` | `setLevel`, `setFormatter`, `emit` |
| `Formatter(fmt, datefmt, style, validate, defaults)` | `%` style |
| `getLevelName`, `addLevelName`, `disable`, `shutdown`, the level numbers | |

Fields of a format: `name`, `levelname`, `levelno`, `message`, `msg`, `created`, `msecs`, `asctime` and
those given with `extra=`.

`asctime` is local time; `Formatter.converter = time.gmtime` makes it UTC. `datefmt`, `default_time_format` and
`default_msec_format` work as in Python.

```python
import logging

logging.basicConfig(filename="run.log", level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("import")
log.info("%d rows", 120)
```

## Differences from Python

- No `%(pathname)s`, `filename`, `module`, `lineno`, `funcName`, `relativeCreated`, `thread`, `process` and their
  names: a format with one of them is a `ValueError`.
- **No tracebacks.** `exception()` logs the message only. With `exc_info=e` (the exception itself) a second line has
  its type and text; `exc_info=True` adds nothing.
- `FileHandler` opens and closes the file for each record (a zen file has no `flush`). A `StreamHandler` on a file
  of yours is read back only after you close that file.
- Without `sys` (a host that did not register it) the default stream is `print`.
- `"--- Logging error ---"` is printed with the message alone, without the traceback CPython adds.
- Only the `%` style.

Not implemented: filters, `LoggerAdapter`, `stack_info`, `warn`, `captureWarnings`, `logging.config`,
`logging.handlers`, `setLoggerClass`.
