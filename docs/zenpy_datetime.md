# Zen `datetime` Library Reference

Import with: `import datetime` or `from datetime import date, datetime, timedelta, timezone`

Written in zen (`libzen/stdlib/datetime.py`). The calendar arithmetic is integer only.

## No local time zone

Zen has no way to ask the system for the local time zone. Everything that needs it raises `NotImplementedError`
instead of taking UTC for it:

- `date.today()`, `datetime.today()`, `datetime.now()` without a zone
- `date.fromtimestamp(t)`, `datetime.fromtimestamp(t)` without a zone
- `timestamp()` of a naive datetime, `astimezone()` of a naive one or without a zone

Give a zone, or ask for UTC by name: `datetime.now(timezone.utc)`, `datetime.utcnow()`,
`datetime.fromtimestamp(t, timezone(timedelta(hours=1)))`.

## What is there

| Name | Members |
|------|---------|
| `date(year, month, day)` | `fromordinal`, `fromisoformat`, `fromisocalendar`, `toordinal`, `weekday`, `isoweekday`, `isocalendar`, `replace`, `isoformat`, `ctime`, `strftime`, `min`, `max`, `resolution` |
| `time(hour, minute, second, microsecond, tzinfo)` | `fromisoformat`, `replace`, `isoformat(timespec)`, `strftime`, `utcoffset`, `tzname`, `dst` |
| `datetime(...)` (a subclass of `date`) | also `now(tz)`, `utcnow`, `fromtimestamp(t, tz)`, `utcfromtimestamp`, `combine`, `strptime`, `date`, `time`, `timetz`, `timestamp`, `astimezone(tz)` |
| `timedelta(days, seconds, microseconds, milliseconds, minutes, hours, weeks)` | `days`, `seconds`, `microseconds`, `total_seconds`, `min`, `max`, `resolution` |
| `timezone(offset, name)` | a fixed offset; `timezone.utc`, `UTC`, `min`, `max` |
| `tzinfo` | base class, for a zone of your own |
| `MINYEAR`, `MAXYEAR` | 1 and 9999 |

Arithmetic (`+ - * / // %`), comparisons, `==` and use as a dict key or set member work as in Python. So do `str`,
`repr` and `f"{d:%d/%m}"`.

`strftime`: `%Y %m %d %H %M %S %f %j %a %A %b %h %B %p %z %:z %Z %% %y %I %e %F %T %X %R %D %x %c %w %u %U %W %G %V`.
`%Y` of a year below 1000 has no leading zeros, as on Linux. Another code is a `ValueError`.

`strptime`: `%Y %y %m %d %H %I %M %S %f %j %a %A %b %B %p %z %Z %%`.

## Differences from Python

- **The objects can be changed**: `d.year = 2000` is not an error (zen has no properties). Do not do it.
- `abs(delta)` is a `TypeError`: write `delta.__abs__()`. `divmod` and `sum` do not take timedeltas.
- `timezone(timedelta(0))` equals `timezone.utc` but is another object (`is` gives `False`).
- `isocalendar()` returns an object with `year`, `week`, `weekday` that indexes, unpacks and equals a list.
- A timedelta times or divided by a float, and `//`, `%` or `/` between timedeltas, raise `OverflowError` past about
  146 000 years (Python has big integers). `/` between two timedeltas longer than 285 years may differ in the last
  digit.
- `%Z` in `strptime` takes `UTC` and `GMT` only (Python also takes the names of the local zone). A directive cannot
  appear twice.
- `date.fromisoformat` refuses text after a `YYYYMMDD` date; CPython 3.12 ignores two characters of it
  (`"2024010199"`).
- A week date in year 0 is "Invalid isoformat string" (CPython 3.12 says "month must be in 1..12").

Not implemented: `timetuple`, `utctimetuple`, `fold`, `zoneinfo`.

Speed: making a `datetime` checks every field in zen, so `datetime + timedelta` costs about 15 times what it costs in
CPython (some 2 µs each). Parsing and formatting are about 2 times.
