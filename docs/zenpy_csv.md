# Zen `csv` Library Reference

Import with: `import csv`

Written in zen (`libzen/stdlib/csv.py`).

| Name | Description |
|------|-------------|
| `reader(source, dialect="excel", **options)` | rows (lists of strings) from a file or from any iterable of lines; `line_num`, `dialect` |
| `writer(file, dialect="excel", **options)` | `writerow(row)`, `writerows(rows)`, on anything with `write` |
| `DictReader(source, fieldnames=None, restkey=None, restval=None, dialect="excel", **options)` | rows as dicts |
| `DictWriter(file, fieldnames, restval="", extrasaction="raise", dialect="excel", **options)` | `writeheader()`, `writerow(dict)`, `writerows(dicts)` |
| `register_dialect`, `unregister_dialect`, `get_dialect`, `list_dialects` | named dialects |
| `excel`, `excel_tab`, `unix_dialect`, `Dialect` | dialect classes |
| `field_size_limit([new])`, `Error` | |

Options: `delimiter`, `quotechar`, `escapechar`, `doublequote`, `skipinitialspace`, `lineterminator`, `quoting`
(`QUOTE_MINIMAL`, `QUOTE_ALL`, `QUOTE_NONNUMERIC`, `QUOTE_NONE`), `strict`.

```python
import csv

with open("sales.csv", newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f, delimiter=";"):
        print(row["name"], row["total"])
```

A dialect of your own is a subclass of one of the classes. Zen does not take a dotted name as a base class, so import
it first:

```python
from csv import excel

class Semi(excel):
    delimiter = ";"
```

## Differences from Python

- A zen file is not iterable, so `reader(f)` reads the rest of the file at once (`f.read()`) and splits it. The line
  ends are kept as they are in the file, as with `newline=""` in Python. A very large file is held in memory.
- `DictReader` reads the header when it is made, not at the first use of `fieldnames`: `line_num` is already 1.
- `writerow` returns what the file's `write` returns: for a zen file that is bytes, not characters.
- `field_size_limit` counts bytes.
- With `QUOTE_NONNUMERIC` a field is converted by zen's `float()`, which does not take `"1_000"`.
- An error raised for text that `float()` refuses has zen's wording of the value.

Not implemented: `Sniffer`, `QUOTE_STRINGS`, `QUOTE_NOTNULL` (both are a `TypeError`: bad "quoting" value).
