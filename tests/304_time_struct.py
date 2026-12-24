# J62 C: broken-down time: gmtime, localtime, mktime, strftime, asctime. Everything printed is in UTC, so the output does
# not depend on the machine's time zone.
import time

t = time.gmtime(1700000000)
print(t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, t.tm_wday, t.tm_yday, t.tm_isdst)
print(t[0], t[-1], len(t), t.tm_gmtoff, t.tm_zone)
print(t)
print(time.gmtime(0))
print(time.gmtime(-1.5)[5], time.gmtime(951827696).tm_yday)

for stamp in (0, 1700000000, 951827696, 1735689599, 1609459200, 1230768000, 4102444800):
    print(time.strftime("%Y-%m-%d %H:%M:%S|%a %A %b %B %d %e %I %p %j|%U %W %w %u|%G %V %g|%y %C|%D %F %R %T|%c|%x %X %r|%%", time.gmtime(stamp)))
print(time.strftime("%-d/%-m %-I", time.gmtime(0)))
print(time.asctime(time.gmtime(1700000000)))
print(time.strftime("%H:%M", (2024, 1, 2, 3, 4, 5, 1, 2, 0)))
print(time.asctime((2024, 1, 2, 3, 4, 5, 1, 2, 0)))

for stamp in (0, 1700000000, 1720000000, 1234567890):
    local = time.localtime(stamp)
    assert time.mktime(local) == stamp
    assert time.mktime(tuple(local)) == stamp
    utc = time.gmtime(stamp + local.tm_gmtoff)
    assert [utc.tm_hour, utc.tm_min, utc.tm_mday] == [local.tm_hour, local.tm_min, local.tm_mday]
    assert time.ctime(stamp) == time.asctime(local)
    sign = "+" if local.tm_gmtoff >= 0 else "-"
    minutes = abs(local.tm_gmtoff) // 60
    assert time.strftime("%z", local) == "%s%02d%02d" % (sign, minutes // 60, minutes % 60)

assert abs(time.mktime(time.localtime()) - time.time()) < 3
assert len(time.strftime("%Y%m%d")) == 8
assert time.time_ns() > 1700000000 * 1000000000
assert time.perf_counter_ns() <= time.perf_counter_ns()
assert time.process_time() >= 0


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: time.strftime(5)))
print(message(lambda: time.strftime("%H", (2024, 13, 2, 3, 4, 5, 1, 2, 0))))
print(message(lambda: time.strftime("%H", (2024, 1, 2, 24, 4, 5, 1, 2, 0))))
print(message(lambda: time.mktime(5)))
print(message(lambda: t[9]))
