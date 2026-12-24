import datetime
from datetime import date, time, timedelta, timezone


def show(f):
    try:
        print(f())
    except ValueError as e:
        print("ValueError:", e)
    except TypeError as e:
        print("TypeError:", e)
    except OverflowError as e:
        print("OverflowError")
    except ZeroDivisionError:
        print("ZeroDivisionError")


DT = datetime.datetime
leap = date(2024, 2, 29)
print(leap, repr(leap), leap.weekday(), leap.isoweekday(), list(leap.isocalendar()), leap.toordinal())
print(date.min, date.max, DT.min, DT.max, time.min, time.max, timedelta.min, timedelta.max)
print(leap + timedelta(1), leap - timedelta(365), date(2024, 12, 31) - date(2024, 1, 1))
show(lambda: leap.replace(year=2023))
show(lambda: date(2024, 13, 1))
show(lambda: date(0, 1, 1))
show(lambda: date(2024, 1.0, 1))
show(lambda: date.max + timedelta(1))
show(lambda: leap + 1)
show(lambda: leap < DT(2024, 1, 1))
print(leap == DT(2024, 2, 29), leap != DT(2024, 2, 29), leap == None)

print(timedelta(seconds=-1), repr(timedelta(seconds=-1)))
print(timedelta(days=1, hours=25, microseconds=-1), timedelta(0), repr(timedelta(0)))
print(timedelta(weeks=1.5), timedelta(days=-1.25), timedelta(microseconds=2.5), timedelta(microseconds=3.5))
d = timedelta(days=3, seconds=3723, microseconds=5)
print(d * 2, 2 * d, d * 0.5, d / 2, d / 0.1, d // 7, -d, d.__abs__(), (-d).total_seconds())
print(d / timedelta(hours=1), d // timedelta(hours=7), d % timedelta(hours=7), bool(timedelta(0)))
print(d > timedelta(1), sorted([d, -d, timedelta(0)]), {d: 1}[timedelta(3, 3723, 5)])
show(lambda: timedelta(days=10**9))
show(lambda: d / 0)
show(lambda: d + 5)
show(lambda: d < 5)
show(lambda: timedelta(days="1"))

utc = timezone.utc
east = timezone(timedelta(hours=5, minutes=30))
west = timezone(timedelta(hours=-3), "BRT")
a = DT(2024, 3, 1, 12, 30, 15, 250000, tzinfo=utc)
b = a.astimezone(east)
print(a, b, b.astimezone(west), a == b, hash(a) == hash(b), b - a, a.timestamp())
print(repr(a), repr(east), repr(west), utc, east, west.tzname(None))
print(b.isoformat(timespec="minutes"), b.strftime("%H:%M %z %Z %:z"), a.date(), a.time(), a.timetz())
print(DT.fromtimestamp(0, utc), DT.fromtimestamp(-1.5, east), DT.fromtimestamp(1e9, west))
show(lambda: DT(2024, 1, 1) < a)
show(lambda: a - DT(2024, 1, 1))
print(DT(2024, 1, 1) == a)
show(lambda: timezone(timedelta(hours=24)))
show(lambda: DT(2024, 1, 1, 24))

n = DT(2001, 2, 3, 4, 5, 6, 7)
print(n, repr(n), n.isoformat("_", "milliseconds"), n.ctime(), f"{n:%d.%m.%Y}", f"{n}")
print(n.strftime("%a %A %b %B %p %I %j %y %f %% %U %W %w %e"))
print(date(5, 1, 2).strftime("%Y-%m-%d"), date(5, 1, 2).isoformat())
print(DT.combine(leap, time(23, 59)), n.replace(second=0, microsecond=0, tzinfo=east))
for text in ["2024-02-29", "20240229", "2024-W09-4", "2024W094", "2024-2-9", ""]:
    show(lambda: date.fromisoformat(text))
for text in ["2024-02-29T10", "2024-02-29 10:11:12.123456789Z", "20240229T101112+0530", "2024-02-29T10:11-03:00",
             "2024-02-29T25:00", "2024-02-29T10:11+99:00"]:
    show(lambda: DT.fromisoformat(text))
for text in ["10", "T101112,5", "10:11:12+01", "10:1"]:
    show(lambda: time.fromisoformat(text))
for pair in [["29/02/2024 23:59", "%d/%m/%Y %H:%M"], ["Mar 5 2024 7 pm", "%b %d %Y %I %p"],
             ["2024-060", "%Y-%j"], ["69 68", "%y %S"], ["1112024", "%m%d%Y"],
             ["2024-01-01 +05:30", "%Y-%m-%d %z"], ["29/02/2023", "%d/%m/%Y"], ["2024-01-01x", "%Y-%m-%d"],
             ["01/01", "%Y/%m"], ["1", "%q"], ["1", "%"]]:
    show(lambda: DT.strptime(pair[0], pair[1]))
print(repr(DT.strptime("12:00:00.5 -0800", "%H:%M:%S.%f %z")))
