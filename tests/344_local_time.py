# J60: local time in datetime and logging. Runs the same under python3, in any time zone.
import time
from datetime import date, datetime, timedelta, timezone
import logging

for stamp in (0, 1700000000, 1720000000, 1234567890, 951827696):
    local = time.localtime(stamp)
    d = datetime.fromtimestamp(stamp)
    assert [d.year, d.month, d.day, d.hour, d.minute, d.second] == list(local)[:6]
    assert d.tzinfo is None and d.microsecond == 0
    assert d.timestamp() == time.mktime(local) == stamp
    assert date.fromtimestamp(stamp) == d.date()
    aware = d.astimezone()
    assert aware.utcoffset() == timedelta(seconds=local.tm_gmtoff)
    assert aware.tzname() == local.tm_zone
    assert aware.timestamp() == stamp
    utc = d.astimezone(timezone.utc)
    print(utc.isoformat(), datetime.fromtimestamp(stamp, timezone(timedelta(hours=2))))
    assert utc.astimezone() == aware and utc.astimezone().replace(tzinfo=None) == d

assert datetime.fromtimestamp(1700000000.25).microsecond == 250000
assert datetime.fromtimestamp(1700000000.25).timestamp() == 1700000000.25

before = time.time()
now = datetime.now()
after = time.time()
assert before - 0.001 <= now.timestamp() <= after + 0.001
assert abs((datetime.now(timezone.utc) - now.astimezone()).total_seconds()) < 5
assert abs((datetime.today() - now).total_seconds()) < 5
assert timedelta(0) <= date.today() - now.date() <= timedelta(1)

try:
    datetime.fromtimestamp(10**12)
except ValueError as e:
    print("ValueError:", e)


class Record:
    created = 1700000000.5
    msecs = 500.0


f = logging.Formatter("%(asctime)s %(message)s")
assert f.formatTime(Record()) == time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(1700000000)) + ",500"
f.converter = time.gmtime
print(f.formatTime(Record()), "|", f.formatTime(Record(), "%d/%m/%y %H:%M"))
