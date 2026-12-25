# Zen `argparse` Library Reference

Import with: `import argparse`

Python 3.12's `argparse`, written in zen (`libzen/stdlib/argparse.py`): the same parsing, messages, usage line and help text.

```python
parser = argparse.ArgumentParser(description="Sums numbers.")
parser.add_argument("numbers", nargs="+", type=int)
parser.add_argument("-v", "--verbose", action="store_true", help="say more")
args = parser.parse_args()          # sys.argv; parse_args(["1", "2"]) for a list
print(sum(args.numbers))
```

| Name | Description |
|------|-------------|
| `ArgumentParser(...)` | `add_argument`, `add_argument_group`, `add_mutually_exclusive_group`, `add_subparsers`, `set_defaults`, `get_default`, `parse_args`, `parse_known_args`, `format_help`, `format_usage`, `print_help`, `print_usage`, `error`, `exit` |
| actions | `store`, `store_const`, `store_true`, `store_false`, `append`, `append_const`, `extend`, `count`, `help`, `version`, `BooleanOptionalAction`, and subclasses of `Action` |
| formatters | `HelpFormatter`, `RawDescriptionHelpFormatter`, `RawTextHelpFormatter`, `ArgumentDefaultsHelpFormatter`, `MetavarTypeHelpFormatter` |
| `Namespace`, `ArgumentError`, `ArgumentTypeError`, `FileType`, `SUPPRESS`, `REMAINDER` | |

A usage error writes to stderr and leaves with status 2, as in Python.

Differences: `parse_intermixed_args` is `parse_args`; the width of the help is `COLUMNS`, else 80.
