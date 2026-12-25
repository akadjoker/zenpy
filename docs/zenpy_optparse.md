# Zen `optparse` Library Reference

Written in zen (`libzen/stdlib/optparse.py`), with the messages and the help text of Python 3.12, for scripts that already
use it. New scripts: [`argparse`](zenpy_argparse.md).

```python
from optparse import OptionParser

parser = OptionParser(usage="usage: %prog [options] FILE", version="%prog 1.0")
parser.add_option("-o", "--output", dest="output", default="out.txt", metavar="FILE", help="where to write [%default]")
parser.add_option("-v", action="count", default=0)
options, args = parser.parse_args()
```

It has `OptionParser`, `OptionGroup`, `Option` (`make_option`), `Values`, `IndentedHelpFormatter`, the errors
(`OptionError`, `OptionConflictError`, `OptionValueError`, `BadOptionError`, `AmbiguousOptionError`), `SUPPRESS_HELP` and
`SUPPRESS_USAGE`; every action, `nargs`, `choices`, callbacks, abbreviated options, `%default` and `%prog`.

A wrong `add_option` is an `OptionError` with fewer texts than Python's. Not there: the type `complex`, `TitledHelpFormatter`, `Values.read_file` and `read_module`.
