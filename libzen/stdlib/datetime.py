# datetime: date, time, datetime, timedelta and timezone. See docs/zenpy_datetime.md.
# The local time zone comes from time.localtime().

import math
import time as _clock

MINYEAR = 1
MAXYEAR = 9999

_KEEP = ["<keep>"]
_EPOCH_ORDINAL = 719163  # 1970-01-01

_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"]
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
_DAYS_BEFORE_MONTH = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
_MAX_ORDINAL = 3652059
_DAY_US = 86400000000


def _type_name(value):
    if value is None:
        return "NoneType"
    t = type(value)
    if isinstance(t, str):
        return t
    name = t.__name__
    if name in ["date", "time", "datetime", "timedelta", "timezone"]:
        return "datetime." + name
    return name


def _need_int(value):
    if not isinstance(value, int):
        raise TypeError("'" + _type_name(value) + "' object cannot be interpreted as an integer")


def _no_operator(sign, a, b):
    raise TypeError("unsupported operand type(s) for " + sign + ": '" + _type_name(a)
                    + "' and '" + _type_name(b) + "'")


def _no_order(sign, a, b):
    raise TypeError("'" + sign + "' not supported between instances of '" + _type_name(a)
                    + "' and '" + _type_name(b) + "'")


def _is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days_in_month(year, month):
    if month == 2 and _is_leap(year):
        return 29
    return _DAYS_IN_MONTH[month - 1]


# Day 1 is 0001-01-01. The year is counted from March, so that the leap day comes last.
def _ymd2ord(year, month, day):
    if month > 2:
        month -= 3
    else:
        month += 9
        year -= 1
    era = year // 400
    yoe = year - era * 400
    doy = (153 * month + 2) // 5 + day - 1
    return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 305


def _ord2ymd(ordinal):
    z = ordinal + 305
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    year = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    if mp < 10:
        return [year, mp + 3, day]
    return [year + 1, mp - 9, day]


def _iso_week1(year):
    first = _ymd2ord(year, 1, 1)
    weekday = (first + 6) % 7
    monday = first - weekday
    if weekday > 3:
        monday += 7
    return monday


def _isoweek_to_ord(year, week, day):
    if year < MINYEAR or year > MAXYEAR:
        raise ValueError("Year is out of range: " + str(year))
    if week < 1 or week > 52:
        ok = False
        if week == 53:
            first = _ymd2ord(year, 1, 1) % 7
            ok = first == 4 or (first == 3 and _is_leap(year))
        if not ok:
            raise ValueError("Invalid week: " + str(week))
    if day < 1 or day > 7:
        raise ValueError("Invalid weekday: " + str(day) + " (range is [1, 7])")
    return _iso_week1(year) + (week - 1) * 7 + day - 1


def _check_date(year, month, day):
    _need_int(year)
    _need_int(month)
    _need_int(day)
    if year < MINYEAR or year > MAXYEAR:
        raise ValueError("year " + str(year) + " is out of range")
    if month < 1 or month > 12:
        raise ValueError("month must be in 1..12")
    if day < 1 or day > _days_in_month(year, month):
        raise ValueError("day is out of range for month")


def _check_time(hour, minute, second, microsecond, tzinfo_):
    _need_int(hour)
    _need_int(minute)
    _need_int(second)
    _need_int(microsecond)
    if hour < 0 or hour > 23:
        raise ValueError("hour must be in 0..23")
    if minute < 0 or minute > 59:
        raise ValueError("minute must be in 0..59")
    if second < 0 or second > 59:
        raise ValueError("second must be in 0..59")
    if microsecond < 0 or microsecond > 999999:
        raise ValueError("microsecond must be in 0..999999")
    if tzinfo_ is not None and not isinstance(tzinfo_, tzinfo):
        raise TypeError("tzinfo argument must be None or of a tzinfo subclass, not type '"
                        + _type_name(tzinfo_) + "'")


# ---------------------------------------------------------------- timedelta

_TOO_BIG = "timedelta is too large for this operation in zen"
_LOW = 2147483647


# [sign, mantissa, exponent] with value == sign * mantissa * 2 ** exponent, both integers
def _float_parts(value):
    if math.isnan(value):
        raise ValueError("cannot convert NaN to integer ratio")
    if math.isinf(value):
        raise OverflowError("cannot convert Infinity to integer ratio")
    sign = 1
    if value < 0:
        sign = -1
        value = -value
    pair = math.frexp(value)
    return [sign, int(pair[0] * 9007199254740992.0), pair[1] - 53]


def _checked_magnitude(us):
    if us >= 4611686018427387904 or us <= -4611686018427387904:
        raise OverflowError(_TOO_BIG)
    return us if us >= 0 else -us


# us * factor, exact, rounded to the nearest integer, ties to even.
def _times_float(us, factor):
    size = _checked_magnitude(us)
    parts = _float_parts(factor)
    sign = parts[0] if us >= 0 else -parts[0]
    mantissa = parts[1]
    shift = -parts[2]
    if size == 0 or mantissa == 0:
        return 0
    if shift <= 0:
        return sign * (size * mantissa * (1 << -shift))
    if shift > 125:
        return 0
    # the product has up to 116 bits: three limbs of 31, 31 and the rest
    a = size >> 31
    b = size & _LOW
    c = mantissa >> 31
    d = mantissa & _LOW
    low = b * d
    middle = a * d + (low >> 31)
    high = a * c
    carried = b * c
    middle_low = (middle & _LOW) + (carried & _LOW)
    high += (middle >> 31) + (carried >> 31) + (middle_low >> 31)
    limbs = [low & _LOW, middle_low & _LOW, high]
    q = 0
    for i in range(3):
        offset = i * 31 - shift
        if offset >= 0:
            q += limbs[i] * (1 << offset)
        elif offset > -63:
            q += limbs[i] >> -offset
    half = 0
    sticky = False
    for i in range(3):
        bit = shift - 1 - i * 31
        if i < 2 and bit >= 31:
            sticky = sticky or limbs[i] != 0
        elif bit >= 63:
            sticky = sticky or limbs[i] != 0
        elif bit >= 0:
            half = (limbs[i] >> bit) & 1
            sticky = sticky or (limbs[i] & ((1 << bit) - 1)) != 0
    if half and (sticky or q % 2 == 1):
        q += 1
    return sign * q


# us / divisor, exact, rounded to the nearest integer, ties to even.
def _over_float(us, divisor):
    size = _checked_magnitude(us)
    parts = _float_parts(divisor)
    sign = parts[0] if us >= 0 else -parts[0]
    mantissa = parts[1]
    exponent = parts[2]
    if exponent > 0:
        if exponent > 10:
            return 0
        mantissa = mantissa * (1 << exponent)
    q = size // mantissa
    rest = size % mantissa
    for i in range(-exponent):
        q = q * 2
        rest = rest * 2
        if rest >= mantissa:
            rest -= mantissa
            q += 1
        if rest == 0 and q == 0:
            break
    other = mantissa - rest
    if rest > other or (rest == other and q % 2 == 1):
        q += 1
    return sign * q


def _round_away(x):
    a = x if x >= 0 else -x
    f = math.floor(a)
    if a - f >= 0.5:
        f += 1
    return f if x >= 0 else -f


class timedelta:
    def __init__(self, days=0, seconds=0, microseconds=0, milliseconds=0, minutes=0, hours=0,
                 weeks=0):
        # the usual call, whole days, seconds and microseconds of modest size
        if (milliseconds == 0 and minutes == 0 and hours == 0 and weeks == 0
                and isinstance(days, int) and isinstance(seconds, int)
                and isinstance(microseconds, int)
                and -1000000000000 < days < 1000000000000
                and -1000000000000000 < seconds < 1000000000000000):
            s = seconds + microseconds // 1000000
            d = days + s // 86400
            if d > 999999999 or d < -999999999:
                raise OverflowError("days=" + str(d) + "; must have magnitude <= 999999999")
            self.days = d
            self.seconds = s % 86400
            self.microseconds = microseconds % 1000000
        else:
            # no bare "return" above: in zen it would make the constructor give None
            self._add_up(days, seconds, microseconds, milliseconds, minutes, hours, weeks)

    def _add_up(self, days, seconds, microseconds, milliseconds, minutes, hours, weeks):
        d = 0
        us = 0
        leftover = 0.0
        # smallest unit first: the order the fractions are added in
        values = [microseconds, milliseconds, seconds, minutes, hours, days, weeks]
        factors = [1, 1000, 1000000, 60000000, 3600000000, _DAY_US, _DAY_US * 7]
        names = ["microseconds", "milliseconds", "seconds", "minutes", "hours", "days", "weeks"]
        for i in range(7):
            value = values[i]
            if isinstance(value, int):
                if value == 0:
                    continue
                whole = value
                frac = 0.0
            elif isinstance(value, float):
                if math.isnan(value):
                    raise ValueError("cannot convert float NaN to integer")
                if math.isinf(value):
                    raise OverflowError("cannot convert float infinity to integer")
                pair = math.modf(value)
                frac = pair[0]
                if pair[1] >= 9000000000000000000.0 or pair[1] <= -9000000000000000000.0:
                    raise OverflowError("Python int too large to convert to C int")
                whole = int(pair[1])
            else:
                raise TypeError("unsupported type for timedelta " + names[i] + " component: "
                                + _type_name(value))
            factor = factors[i]
            if factor >= _DAY_US:
                if whole > 1000000000000 or whole < -1000000000000:
                    raise OverflowError("timedelta " + names[i] + " are out of range")
                d += whole * (factor // _DAY_US)
            else:
                per_day = _DAY_US // factor
                d += whole // per_day
                us += (whole % per_day) * factor
            if frac != 0.0:
                pair = math.modf(factor * frac)
                us += int(pair[1])
                leftover += pair[0]
        if leftover != 0.0:
            whole = _round_away(leftover)
            if whole - leftover == 0.5 or whole - leftover == -0.5:
                odd = us % 2
                whole = 2 * _round_away((leftover + odd) * 0.5) - odd
            us += int(whole)
        s = us // 1000000
        us = us % 1000000
        d += s // 86400
        s = s % 86400
        if d > 999999999 or d < -999999999:
            raise OverflowError("days=" + str(d) + "; must have magnitude <= 999999999")
        self.days = d
        self.seconds = s
        self.microseconds = us

    def _us(self):
        s = self.days * 86400 + self.seconds
        if s > 9223372036853 or s < -9223372036853:
            raise OverflowError(_TOO_BIG)
        return s * 1000000 + self.microseconds

    def total_seconds(self):
        s = self.days * 86400 + self.seconds
        if s < 9000000000 and s > -9000000000:
            return (s * 1000000 + self.microseconds) / 1000000
        return s + self.microseconds / 1000000

    def __add__(self, other):
        if isinstance(other, timedelta):
            return timedelta(self.days + other.days, self.seconds + other.seconds,
                             self.microseconds + other.microseconds)
        if isinstance(other, date):
            return other + self
        _no_operator("+", self, other)

    def __radd__(self, other):
        _no_operator("+", other, self)

    def __sub__(self, other):
        if isinstance(other, timedelta):
            return timedelta(self.days - other.days, self.seconds - other.seconds,
                             self.microseconds - other.microseconds)
        _no_operator("-", self, other)

    def __rsub__(self, other):
        _no_operator("-", other, self)

    def __neg__(self):
        return timedelta(-self.days, -self.seconds, -self.microseconds)

    def __abs__(self):
        if self.days < 0:
            return -self
        return self

    def __mul__(self, other):
        if isinstance(other, int):
            return timedelta(self.days * other, self.seconds * other, self.microseconds * other)
        if isinstance(other, float):
            return timedelta(0, 0, _times_float(self._us(), other))
        _no_operator("*", self, other)

    def __rmul__(self, other):
        return self.__mul__(other)

    def __truediv__(self, other):
        if isinstance(other, timedelta):
            return self._us() / other._us()
        if isinstance(other, int):
            us = self._us()
            q = us // other
            twice = (us % other) * 2
            past = twice > other if other > 0 else twice < other
            if past or (twice == other and q % 2 == 1):
                q += 1
            return timedelta(0, 0, q)
        if isinstance(other, float):
            if other == 0.0:
                raise ZeroDivisionError("integer division or modulo by zero")
            return timedelta(0, 0, _over_float(self._us(), other))
        _no_operator("/", self, other)

    def __floordiv__(self, other):
        if isinstance(other, timedelta):
            return self._us() // other._us()
        if isinstance(other, int):
            return timedelta(0, 0, self._us() // other)
        _no_operator("//", self, other)

    def __mod__(self, other):
        if isinstance(other, timedelta):
            return timedelta(0, 0, self._us() % other._us())
        _no_operator("%", self, other)

    def __divmod__(self, other):
        if isinstance(other, timedelta):
            q, r = divmod(self._us(), other._us())
            return (q, timedelta(0, 0, r))
        _no_operator("divmod()", self, other)

    def _cmp(self, other):
        if self.days != other.days:
            return -1 if self.days < other.days else 1
        if self.seconds != other.seconds:
            return -1 if self.seconds < other.seconds else 1
        if self.microseconds != other.microseconds:
            return -1 if self.microseconds < other.microseconds else 1
        return 0

    def __eq__(self, other):
        return isinstance(other, timedelta) and self._cmp(other) == 0

    def __lt__(self, other):
        if not isinstance(other, timedelta):
            _no_order("<", self, other)
        return self._cmp(other) < 0

    def __le__(self, other):
        if not isinstance(other, timedelta):
            _no_order("<=", self, other)
        return self._cmp(other) <= 0

    def __gt__(self, other):
        if not isinstance(other, timedelta):
            _no_order(">", self, other)
        return self._cmp(other) > 0

    def __ge__(self, other):
        if not isinstance(other, timedelta):
            _no_order(">=", self, other)
        return self._cmp(other) >= 0

    def __hash__(self):
        return hash([self.days, self.seconds, self.microseconds])

    def __bool__(self):
        return self.days != 0 or self.seconds != 0 or self.microseconds != 0

    def __str__(self):
        s = self.seconds
        out = "%d:%02d:%02d" % [s // 3600, s // 60 % 60, s % 60]
        if self.days != 0:
            plural = "" if self.days == 1 or self.days == -1 else "s"
            out = str(self.days) + " day" + plural + ", " + out
        if self.microseconds:
            out += ".%06d" % self.microseconds
        return out

    def __repr__(self):
        parts = []
        if self.days:
            parts.append("days=" + str(self.days))
        if self.seconds:
            parts.append("seconds=" + str(self.seconds))
        if self.microseconds:
            parts.append("microseconds=" + str(self.microseconds))
        if not parts:
            parts.append("0")
        return "datetime.timedelta(" + ", ".join(parts) + ")"

    min = timedelta(-999999999)
    max = timedelta(999999999, 86399, 999999)
    resolution = timedelta(0, 0, 1)


# ---------------------------------------------------------------- time zones

def _offset_text(offset, colon):
    if offset is None:
        return ""
    sign = "+"
    if offset.days < 0:
        sign = "-"
        offset = -offset
    s = offset.seconds
    out = sign + "%02d" % (s // 3600) + colon + "%02d" % (s // 60 % 60)
    if s % 60 or offset.microseconds:
        out += colon + "%02d" % (s % 60)
        if offset.microseconds:
            out += ".%06d" % offset.microseconds
    return out


class tzinfo:
    def utcoffset(self, dt):
        raise NotImplementedError("a tzinfo subclass must implement utcoffset()")

    def tzname(self, dt):
        raise NotImplementedError("a tzinfo subclass must implement tzname()")

    def dst(self, dt):
        raise NotImplementedError("a tzinfo subclass must implement dst()")


class timezone(tzinfo):
    def __init__(self, offset, name=_KEEP):
        if not isinstance(offset, timedelta):
            raise TypeError("timezone() argument 1 must be datetime.timedelta, not "
                            + _type_name(offset))
        if offset.days >= 1 or offset.days < -1 or (offset.days == -1 and offset.seconds == 0
                                                   and offset.microseconds == 0):
            raise ValueError("offset must be a timedelta strictly between -timedelta(hours=24)"
                             " and timedelta(hours=24), not " + repr(offset) + ".")
        if name is _KEEP:
            name = None
        elif not isinstance(name, str):
            raise TypeError("timezone() argument 2 must be str, not " + _type_name(name))
        self._offset = offset
        self._name = name

    def utcoffset(self, dt):
        return self._offset

    def dst(self, dt):
        return None

    def tzname(self, dt):
        if self._name is not None:
            return self._name
        if not self._offset:
            return "UTC"
        return "UTC" + _offset_text(self._offset, ":")

    def __eq__(self, other):
        return isinstance(other, timezone) and self._offset == other._offset

    def __hash__(self):
        return hash(self._offset)

    def __str__(self):
        return self.tzname(None)

    def __repr__(self):
        if self._name is None:
            if not self._offset:
                return "datetime.timezone.utc"
            return "datetime.timezone(" + repr(self._offset) + ")"
        return "datetime.timezone(" + repr(self._offset) + ", " + repr(self._name) + ")"

    utc = timezone(timedelta(0))
    min = timezone(timedelta(0, -86340))
    max = timezone(timedelta(0, 86340))


UTC = timezone.utc


# ---------------------------------------------------------------- formatting

def _strftime(fmt, year, month, day, hour, minute, second, microsecond, offset, zone):
    if not isinstance(fmt, str):
        raise TypeError("strftime() argument 1 must be str, not " + _type_name(fmt))
    ordinal = _ymd2ord(year, month, day)
    weekday = (ordinal + 6) % 7
    yday = ordinal - _ymd2ord(year, 1, 1) + 1
    out = []
    i = 0
    n = len(fmt)
    while i < n:
        j = fmt.find("%", i)
        if j < 0:
            out.append(fmt[i:])
            break
        out.append(fmt[i:j])
        if j + 1 >= n:
            out.append("%")
            break
        c = fmt[j + 1]
        i = j + 2
        if c == "Y":
            out.append(str(year))
        elif c == "m":
            out.append("%02d" % month)
        elif c == "d":
            out.append("%02d" % day)
        elif c == "H":
            out.append("%02d" % hour)
        elif c == "M":
            out.append("%02d" % minute)
        elif c == "S":
            out.append("%02d" % second)
        elif c == "f":
            out.append("%06d" % microsecond)
        elif c == "%":
            out.append("%")
        elif c == "a":
            out.append(_DAYS[weekday][:3])
        elif c == "A":
            out.append(_DAYS[weekday])
        elif c == "b" or c == "h":
            out.append(_MONTHS[month - 1][:3])
        elif c == "B":
            out.append(_MONTHS[month - 1])
        elif c == "j":
            out.append("%03d" % yday)
        elif c == "y":
            out.append("%02d" % (year % 100))
        elif c == "I":
            out.append("%02d" % ((hour + 11) % 12 + 1))
        elif c == "p":
            out.append("AM" if hour < 12 else "PM")
        elif c == "z":
            out.append(_offset_text(offset, ""))
        elif c == ":" and i < n and fmt[i] == "z":
            out.append(_offset_text(offset, ":"))
            i += 1
        elif c == "Z":
            out.append("" if zone is None else zone)
        elif c == "e":
            out.append("%2d" % day)
        elif c == "F":
            out.append(str(year) + "-%02d-%02d" % [month, day])
        elif c == "T" or c == "X":
            out.append("%02d:%02d:%02d" % [hour, minute, second])
        elif c == "R":
            out.append("%02d:%02d" % [hour, minute])
        elif c == "D" or c == "x":
            out.append("%02d/%02d/%02d" % [month, day, year % 100])
        elif c == "c":
            out.append(_DAYS[weekday][:3] + " " + _MONTHS[month - 1][:3] + " %2d %02d:%02d:%02d "
                       % [day, hour, minute, second] + str(year))
        elif c == "w":
            out.append(str((weekday + 1) % 7))
        elif c == "u":
            out.append(str(weekday + 1))
        elif c == "U":
            out.append("%02d" % ((yday + 6 - (weekday + 1) % 7) // 7))
        elif c == "W":
            out.append("%02d" % ((yday + 6 - weekday) // 7))
        elif c == "G" or c == "V":
            iso = date(year, month, day).isocalendar()
            out.append(str(iso.year) if c == "G" else "%02d" % iso.week)
        else:
            raise ValueError("unsupported format code '%" + c + "' in zen's strftime")
    return "".join(out)


# ---------------------------------------------------------------- ISO 8601

def _is_digits(s):
    return len(s) > 0 and s.isdigit()


def _digits(s, start, count):
    part = s[start:start + count]
    if len(part) != count or not part.isdigit():
        raise ValueError("bad digits")
    return int(part)


# [year, month, day] of YYYY-MM-DD, YYYYMMDD, YYYY-Www[-D] or YYYYWww[D]
def _parse_iso_date(s):
    n = len(s)
    if n != 7 and n != 8 and n != 10:
        raise ValueError("bad length")
    year = _digits(s, 0, 4)
    dashes = s[4] == "-"
    pos = 5 if dashes else 4
    if s[pos] == "W":
        week = _digits(s, pos + 1, 2)
        pos += 3
        day = 1
        if n > pos:
            if (s[pos] == "-") != dashes:
                raise ValueError("inconsistent dashes")
            if dashes:
                pos += 1
            day = _digits(s, pos, 1)
            pos += 1
        if pos != n:
            raise ValueError("left over")
        return _ord2ymd(_isoweek_to_ord(year, week, day))
    month = _digits(s, pos, 2)
    pos += 2
    if (s[pos:pos + 1] == "-") != dashes:
        raise ValueError("inconsistent dashes")
    if dashes:
        pos += 1
    day = _digits(s, pos, 2)
    if pos + 2 != n:
        raise ValueError("left over")
    return [year, month, day]


# [hour, minute, second, microsecond] of HH[:MM[:SS]][.f] or HH[MM[SS]][.f]
# As CPython, "more" (an offset follows) lets some left over text pass.
def _parse_hms(s, more):
    values = [0, 0, 0, 0]
    n = len(s)
    pos = 0
    separated = False
    for i in range(3):
        values[i] = _digits(s, pos, 2)
        pos += 2
        if pos >= n:
            return values
        c = s[pos]
        pos += 1
        if i == 0:
            separated = c == ":"
        if pos >= n:
            if more:
                return values
            raise ValueError("left over")
        if separated and c == ":":
            continue
        if c == "." or c == ",":
            break
        if separated:
            raise ValueError("bad separator")
        pos -= 1
    rest = s[pos:]
    if not _is_digits(rest[:6]) or (not more and not _is_digits(rest)):
        raise ValueError("bad fraction")
    values[3] = int((rest + "000000")[:6])
    return values


# [hour, minute, second, microsecond, offset]; offset is None, a timedelta, or "utc"
def _parse_iso_time(s):
    if len(s) < 2:
        raise ValueError("too short")
    cut = len(s)
    for mark in ["Z", "+", "-"]:
        j = s.find(mark)
        if j >= 0 and j < cut:
            cut = j
    values = _parse_hms(s[:cut], cut < len(s))
    offset = None
    if cut < len(s):
        if s[cut] == "Z":
            if cut + 1 != len(s):
                raise ValueError("text after Z")
            offset = "utc"
        else:
            rest = s[cut + 1:]
            if len(rest) < 2:
                raise ValueError("bad offset")
            off = _parse_hms(rest, False)
            offset = timedelta(0, off[0] * 3600 + off[1] * 60 + off[2], off[3])
            # as CPython 3.12: no whole seconds is UTC, whatever the fraction says
            if off[0] == 0 and off[1] == 0 and off[2] == 0:
                offset = "utc"
            elif s[cut] == "-":
                offset = -offset
    values.append(offset)
    return values


def _zone_of(offset):
    if offset is None:
        return None
    if isinstance(offset, str):
        return timezone.utc
    return timezone(offset)


# Where the date ends in a date and time string (the rules of CPython).
def _date_length(s):
    n = len(s)
    if n == 7:
        return 7
    if s[4] == "-":
        if s[5] == "W":
            if n < 8:
                raise ValueError("bad week")
            if n > 8 and s[8] == "-":
                if n == 9:
                    raise ValueError("bad week")
                if n > 10 and s[10].isdigit():
                    return 8
                return 10
            return 8
        return 10
    if s[4] == "W":
        i = 7
        while i < n and s[i].isdigit():
            i += 1
        if i < 9:
            return i
        if i % 2 == 0:
            return 7
        return 8
    return 8


def _isoformat_argument(text):
    if not isinstance(text, str):
        raise TypeError("fromisoformat: argument must be str")


def _bad_iso(text):
    raise ValueError("Invalid isoformat string: " + repr(text))


def _time_text(hour, minute, second, microsecond, timespec):
    if timespec == "auto":
        timespec = "microseconds" if microsecond else "seconds"
    if timespec == "hours":
        return "%02d" % hour
    if timespec == "minutes":
        return "%02d:%02d" % [hour, minute]
    out = "%02d:%02d:%02d" % [hour, minute, second]
    if timespec == "seconds":
        return out
    if timespec == "milliseconds":
        return out + ".%03d" % (microsecond // 1000)
    if timespec == "microseconds":
        return out + ".%06d" % microsecond
    raise ValueError("Unknown timespec value")


# ---------------------------------------------------------------- date

class IsoCalendarDate:
    def __init__(self, year, week, weekday):
        self.year = year
        self.week = week
        self.weekday = weekday

    def __len__(self):
        return 3

    def __getitem__(self, i):
        return [self.year, self.week, self.weekday][i]

    def __iter__(self):
        return iter([self.year, self.week, self.weekday])

    def __eq__(self, other):
        if isinstance(other, IsoCalendarDate):
            other = [other.year, other.week, other.weekday]
        return [self.year, self.week, self.weekday] == other

    def __hash__(self):
        return hash([self.year, self.week, self.weekday])

    def __repr__(self):
        return ("datetime.IsoCalendarDate(year=" + str(self.year) + ", week=" + str(self.week)
                + ", weekday=" + str(self.weekday) + ")")


class date:
    def __init__(self, year, month, day):
        _check_date(year, month, day)
        self.year = year
        self.month = month
        self.day = day

    @classmethod
    def fromordinal(cls, n):
        _need_int(n)
        if n < 1:
            raise ValueError("ordinal must be >= 1")
        if n > _MAX_ORDINAL:
            raise ValueError("year " + str(_ord2ymd(n)[0]) + " is out of range")
        v = _ord2ymd(n)
        return cls(v[0], v[1], v[2])

    @classmethod
    def fromisoformat(cls, date_string):
        _isoformat_argument(date_string)
        try:
            v = _parse_iso_date(date_string)
        except (ValueError, IndexError):
            _bad_iso(date_string)
        return cls(v[0], v[1], v[2])

    @classmethod
    def fromisocalendar(cls, year, week, day):
        v = _ord2ymd(_isoweek_to_ord(year, week, day))
        return cls(v[0], v[1], v[2])

    @classmethod
    def today(cls):
        return cls.fromtimestamp(_clock.time())

    @classmethod
    def fromtimestamp(cls, timestamp):
        v = _local_moment(math.floor(timestamp) if isinstance(timestamp, float) else timestamp)
        return cls(v[0], v[1], v[2])

    def toordinal(self):
        return _ymd2ord(self.year, self.month, self.day)

    def weekday(self):
        return (self.toordinal() + 6) % 7

    def isoweekday(self):
        return (self.toordinal() + 6) % 7 + 1

    def isocalendar(self):
        year = self.year
        today = self.toordinal()
        first = _iso_week1(year)
        if today < first:
            year -= 1
            first = _iso_week1(year)
        elif today >= _iso_week1(year + 1):
            year += 1
            first = _iso_week1(year)
        return IsoCalendarDate(year, (today - first) // 7 + 1, (today - first) % 7 + 1)

    def replace(self, year=_KEEP, month=_KEEP, day=_KEEP):
        return type(self)(self.year if year is _KEEP else year,
                          self.month if month is _KEEP else month,
                          self.day if day is _KEEP else day)

    def isoformat(self):
        return "%04d-%02d-%02d" % [self.year, self.month, self.day]

    def ctime(self):
        return (_DAYS[self.weekday()][:3] + " " + _MONTHS[self.month - 1][:3]
                + " %2d 00:00:00 %04d" % [self.day, self.year])

    def strftime(self, format):
        return _strftime(format, self.year, self.month, self.day, 0, 0, 0, 0, None, None)

    def __format__(self, spec):
        if spec == "":
            return str(self)
        return self.strftime(spec)

    def __str__(self):
        return self.isoformat()

    def __repr__(self):
        return "datetime.date(%d, %d, %d)" % [self.year, self.month, self.day]

    def __add__(self, other):
        if not isinstance(other, timedelta):
            _no_operator("+", self, other)
        n = self.toordinal() + other.days
        if n < 1 or n > _MAX_ORDINAL:
            raise OverflowError("date value out of range")
        v = _ord2ymd(n)
        return type(self)(v[0], v[1], v[2])

    def __radd__(self, other):
        if not isinstance(other, timedelta):
            _no_operator("+", other, self)
        return self.__add__(other)

    def __sub__(self, other):
        if isinstance(other, timedelta):
            n = self.toordinal() - other.days
            if n < 1 or n > _MAX_ORDINAL:
                raise OverflowError("date value out of range")
            v = _ord2ymd(n)
            return type(self)(v[0], v[1], v[2])
        if isinstance(other, date) and not isinstance(other, datetime):
            return timedelta(self.toordinal() - other.toordinal())
        _no_operator("-", self, other)

    def __rsub__(self, other):
        _no_operator("-", other, self)

    def _cmp(self, other, sign):
        if not isinstance(other, date):
            _no_order(sign, self, other)
        if isinstance(other, datetime):
            raise TypeError("can't compare datetime.datetime to datetime.date")
        if self.year != other.year:
            return -1 if self.year < other.year else 1
        if self.month != other.month:
            return -1 if self.month < other.month else 1
        if self.day != other.day:
            return -1 if self.day < other.day else 1
        return 0

    def __eq__(self, other):
        if not isinstance(other, date) or isinstance(other, datetime):
            return False
        return self.year == other.year and self.month == other.month and self.day == other.day

    def __lt__(self, other):
        return self._cmp(other, "<") < 0

    def __le__(self, other):
        return self._cmp(other, "<=") <= 0

    def __gt__(self, other):
        return self._cmp(other, ">") > 0

    def __ge__(self, other):
        return self._cmp(other, ">=") >= 0

    def __hash__(self):
        return hash([self.year, self.month, self.day])

    min = date(1, 1, 1)
    max = date(9999, 12, 31)
    resolution = timedelta(1)


# ---------------------------------------------------------------- time

def _time_repr(hour, minute, second, microsecond):
    out = str(hour) + ", " + str(minute)
    if microsecond:
        out += ", " + str(second) + ", " + str(microsecond)
    elif second:
        out += ", " + str(second)
    return out


class time:
    def __init__(self, hour=0, minute=0, second=0, microsecond=0, tzinfo=None):
        _check_time(hour, minute, second, microsecond, tzinfo)
        self.hour = hour
        self.minute = minute
        self.second = second
        self.microsecond = microsecond
        self.tzinfo = tzinfo

    @classmethod
    def fromisoformat(cls, time_string):
        _isoformat_argument(time_string)
        try:
            s = time_string
            if s.startswith("T"):
                s = s[1:]
            v = _parse_iso_time(s)
        except (ValueError, IndexError):
            _bad_iso(time_string)
        return cls(v[0], v[1], v[2], v[3], _zone_of(v[4]))

    def utcoffset(self):
        if self.tzinfo is None:
            return None
        return self.tzinfo.utcoffset(None)

    def dst(self):
        if self.tzinfo is None:
            return None
        return self.tzinfo.dst(None)

    def tzname(self):
        if self.tzinfo is None:
            return None
        return self.tzinfo.tzname(None)

    def replace(self, hour=_KEEP, minute=_KEEP, second=_KEEP, microsecond=_KEEP, tzinfo=_KEEP):
        return type(self)(self.hour if hour is _KEEP else hour,
                          self.minute if minute is _KEEP else minute,
                          self.second if second is _KEEP else second,
                          self.microsecond if microsecond is _KEEP else microsecond,
                          self.tzinfo if tzinfo is _KEEP else tzinfo)

    def isoformat(self, timespec="auto"):
        out = _time_text(self.hour, self.minute, self.second, self.microsecond, timespec)
        return out + _offset_text(self.utcoffset(), ":")

    def strftime(self, format):
        return _strftime(format, 1900, 1, 1, self.hour, self.minute, self.second,
                         self.microsecond, self.utcoffset(), self.tzname())

    def __format__(self, spec):
        if spec == "":
            return str(self)
        return self.strftime(spec)

    def __str__(self):
        return self.isoformat()

    def __repr__(self):
        out = "datetime.time(" + _time_repr(self.hour, self.minute, self.second, self.microsecond)
        if self.tzinfo is not None:
            out += ", tzinfo=" + repr(self.tzinfo)
        return out + ")"

    # microseconds of the day, moved to UTC when there is a time zone
    def _key(self):
        us = ((self.hour * 60 + self.minute) * 60 + self.second) * 1000000 + self.microsecond
        offset = self.utcoffset()
        if offset is not None:
            us -= offset._us()
        return us

    def _cmp(self, other, sign):
        if not isinstance(other, time):
            _no_order(sign, self, other)
        if (self.utcoffset() is None) != (other.utcoffset() is None):
            raise TypeError("can't compare offset-naive and offset-aware times")
        a = self._key()
        b = other._key()
        return -1 if a < b else (1 if a > b else 0)

    def __eq__(self, other):
        if not isinstance(other, time):
            return False
        if (self.utcoffset() is None) != (other.utcoffset() is None):
            return False
        return self._key() == other._key()

    def __lt__(self, other):
        return self._cmp(other, "<") < 0

    def __le__(self, other):
        return self._cmp(other, "<=") <= 0

    def __gt__(self, other):
        return self._cmp(other, ">") > 0

    def __ge__(self, other):
        return self._cmp(other, ">=") >= 0

    def __hash__(self):
        return hash(self._key())

    min = time(0, 0)
    max = time(23, 59, 59, 999999)
    resolution = timedelta(0, 0, 1)


# ---------------------------------------------------------------- strptime

_D = "0123456789"
_NZ = "123456789"

# For each code, the shapes it takes, in the order CPython tries them.
_SHAPES = {
    "d": [["3", "01"], ["12", _D], ["0", _NZ], [_NZ], [" ", _NZ]],
    "H": [["2", "0123"], ["01", _D], [_D]],
    "I": [["1", "012"], ["0", _NZ], [_NZ]],
    "m": [["1", "012"], ["0", _NZ], [_NZ]],
    "M": [["012345", _D], [_D]],
    "S": [["6", "01"], ["012345", _D], [_D]],
    "y": [[_D, _D]],
    "Y": [[_D, _D, _D, _D]],
    "j": [["3", "6", "0123456"], ["3", "012345", _D], ["12", _D, _D], ["0", _NZ, _D],
          ["0", "0", _NZ], [_NZ, _D], ["0", _NZ], [_NZ]],
    "f": [[_D, _D, _D, _D, _D, _D], [_D, _D, _D, _D, _D], [_D, _D, _D, _D], [_D, _D, _D],
          [_D, _D], [_D]],
    "w": [["0123456"]],
}


def _fits(s, i, shape):
    n = len(shape)
    if i + n > len(s):
        return False
    for k in range(n):
        if s[i + k] not in shape[k]:
            return False
    return True


# the end positions of an offset, the longest first
def _offset_ends(s, i):
    ends = []
    if s[i:i + 1] == "Z":
        return [i + 1]
    if not (i < len(s) and (s[i] == "+" or s[i] == "-")) or not _fits(s, i + 1, [_D, _D]):
        return ends
    p = i + 3
    if s[p:p + 1] == ":":
        p += 1
    if not _fits(s, p, ["012345", _D]):
        return ends
    short = p + 2
    p = short
    if s[p:p + 1] == ":":
        p += 1
    if _fits(s, p, ["012345", _D]):
        p += 2
        if s[p:p + 1] == ".":
            q = p + 1
            while q < len(s) and q < p + 7 and s[q] in _D:
                q += 1
            while q > p + 1:
                ends.append(q)
                q -= 1
        ends.append(p)
    ends.append(short)
    return ends


# The values each token can take at position i, as [end, value], best first.
def _candidates(code, s, i):
    out = []
    if code in _SHAPES:
        for shape in _SHAPES[code]:
            if _fits(s, i, shape):
                out.append([i + len(shape), s[i:i + len(shape)]])
        return out
    if code == "z":
        for end in _offset_ends(s, i):
            out.append([end, s[i:end]])
        return out
    if code == "a" or code == "A":
        names = [d[:3] for d in _DAYS] if code == "a" else _DAYS
    elif code == "b" or code == "B":
        names = [m[:3] for m in _MONTHS] if code == "b" else _MONTHS
    elif code == "p":
        names = ["AM", "PM"]
    else:
        names = ["UTC", "GMT"]
    best = []
    for k in range(len(names)):
        name = names[k]
        if s[i:i + len(name)].lower() == name.lower():
            best.append([len(name), k, i + len(name)])
    best.sort(key=_longest)
    for item in best:
        out.append([item[2], item[1]])
    return out


def _longest(item):
    return -item[0]


# A token is [code, None] or [None, literal]; a literal of None is a run of white space.
# The [end, value] each token can take at position i, best first.
def _choices(token, s, i):
    code, text = token
    if code is not None:
        return _candidates(code, s, i)
    if text is None:
        j = i
        while j < len(s) and s[j].isspace():
            j += 1
        return [[end, None] for end in range(j, i, -1)]
    return [[i + len(text), None]] if s[i:i + len(text)].lower() == text.lower() else []


# Where the tokens end in s, None when they do not match it. No recursion: a generator has little room for calls.
def _match(tokens, s, found):
    left = []       # for each token up to now, the choices not tried
    chosen = []
    at = 0
    while len(chosen) < len(tokens):
        left.append(_choices(tokens[len(chosen)], s, at))
        while not left[-1]:
            left.pop()
            if not left:
                return None
            chosen.pop()
        chosen.append(left[-1].pop(0))
        at = chosen[-1][0]
    for token, choice in zip(tokens, chosen):
        if token[0] is not None:
            found[token[0]] = choice[1]
    return at


def _tokens(format):
    tokens = []
    i = 0
    n = len(format)
    seen = []
    while i < n:
        c = format[i]
        if c == "%":
            if i + 1 >= n:
                raise ValueError("stray % in format '" + format + "'")
            code = format[i + 1]
            i += 2
            if code == "%":
                tokens.append([None, "%"])
                continue
            if code not in "aAbBdfHjmMpSwyYzZI":
                raise ValueError("'" + code + "' is a bad directive in format '" + format + "'")
            if code in seen:
                raise ValueError("zen's strptime does not take the directive '%" + code + "' twice")
            seen.append(code)
            tokens.append([code, None])
        elif c.isspace():
            while i < n and format[i].isspace():
                i += 1
            tokens.append([None, None])
        else:
            tokens.append([None, c])
            i += 1
    return tokens


def _strptime(data_string, format):
    if not isinstance(data_string, str):
        raise TypeError("strptime() argument 1 must be str, not " + _type_name(data_string))
    if not isinstance(format, str):
        raise TypeError("strptime() argument 2 must be str, not " + _type_name(format))
    tokens = _tokens(format)
    found = {}
    end = _match(tokens, data_string, found)
    if end is None:
        raise ValueError("time data " + repr(data_string) + " does not match format "
                         + repr(format))
    if end != len(data_string):
        raise ValueError("unconverted data remains: " + data_string[end:])

    year = 1900
    month = 1
    day = 1
    hour = 0
    minute = 0
    second = 0
    fraction = 0
    zone = None
    if "Y" in found:
        year = int(found["Y"])
    elif "y" in found:
        year = int(found["y"])
        year += 2000 if year <= 68 else 1900
    if "m" in found:
        month = int(found["m"])
    if "b" in found:
        month = found["b"] + 1
    if "B" in found:
        month = found["B"] + 1
    if "d" in found:
        day = int(found["d"].strip())
    if "H" in found:
        hour = int(found["H"])
    elif "I" in found:
        hour = int(found["I"]) % 12
        if "p" in found and found["p"] == 1:
            hour += 12
    if "M" in found:
        minute = int(found["M"])
    if "S" in found:
        second = int(found["S"])
    if "f" in found:
        fraction = int((found["f"] + "00000")[:6])
    if "j" in found:
        v = _ord2ymd(_ymd2ord(year, 1, 1) + int(found["j"]) - 1)
        year = v[0]
        month = v[1]
        day = v[2]
    if "z" in found:
        z = found["z"]
        if z == "Z":
            delta = timedelta(0)
        else:
            if z[3] == ":":
                z = z[:3] + z[4:]
                if len(z) > 5:
                    if z[5] != ":":
                        raise ValueError("Inconsistent use of : in " + found["z"])
                    z = z[:5] + z[6:]
            seconds = int(z[1:3]) * 3600 + int(z[3:5]) * 60 + int(z[5:7] or "0")
            delta = timedelta(0, seconds, int((z[8:] + "000000")[:6]))
            if z[0] == "-":
                delta = -delta
        if "Z" in found:
            zone = timezone(delta, ["UTC", "GMT"][found["Z"]])
        else:
            zone = timezone(delta)
    return [year, month, day, hour, minute, second, fraction, zone]


# ---------------------------------------------------------------- moments: seconds since 1970, in UTC

# A timestamp as [whole seconds, microseconds], rounded half to even like CPython.
def _split_timestamp(t):
    if isinstance(t, float):
        if math.isnan(t):
            raise ValueError("Invalid value NaN (not a number)")
        if not (t < 300000000000.0 and t > -70000000000.0):
            raise ValueError("year is out of range")
        pair = math.modf(t)
        us = round(pair[0] * 1000000.0)
        seconds = int(pair[1])
        if us >= 1000000:
            seconds += 1
            us -= 1000000
        elif us < 0:
            seconds -= 1
            us += 1000000
        return [seconds, us]
    if isinstance(t, int):
        return [t, 0]
    raise TypeError("'" + _type_name(t) + "' object cannot be interpreted as an integer")


# [year, month, day, hour, minute, second]
def _moment(seconds):
    ordinal = _EPOCH_ORDINAL + seconds // 86400
    if ordinal < 1 or ordinal > _MAX_ORDINAL:
        raise ValueError("year " + str(_ord2ymd(ordinal)[0]) + " is out of range")
    v = _ord2ymd(ordinal)
    s = seconds % 86400
    return [v[0], v[1], v[2], s // 3600, s // 60 % 60, s % 60]


def _local_offset(seconds):
    return _clock.localtime(seconds).tm_gmtoff


def _local_moment(timestamp):
    seconds = _split_timestamp(timestamp)[0]
    _moment(seconds)  # a year out of range is this ValueError, not an error of the system
    return _moment(seconds + _local_offset(seconds))


# The moment when the clocks here show `shown` (the same count, but of local time). When the clocks go back an hour is
# shown twice: the first one, or the last with `later`. When they go forward an hour is never shown: moved by the change.
# The search is the one of CPython, whose `fold` is `later`.
def _local_to_utc(shown, later):
    a = _local_offset(shown)
    first = shown - a
    b = _local_offset(first)
    if b == a:
        b = _local_offset(first + (86400 if later else -86400))
        if a == b:
            return first
        shows_first = True
    else:
        shows_first = False
    second = shown - b
    if _local_offset(second) == b:
        return second
    if shows_first:
        return first
    return min(first, second) if later else max(first, second)


def _local_zone(seconds):
    t = _clock.localtime(seconds)
    return timezone(timedelta(0, t.tm_gmtoff), t.tm_zone)


# ---------------------------------------------------------------- datetime

class datetime(date):
    def __init__(self, year, month, day, hour=0, minute=0, second=0, microsecond=0, tzinfo=None):
        _check_date(year, month, day)
        _check_time(hour, minute, second, microsecond, tzinfo)
        self.year = year
        self.month = month
        self.day = day
        self.hour = hour
        self.minute = minute
        self.second = second
        self.microsecond = microsecond
        self.tzinfo = tzinfo

    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(_clock.time(), tz)

    @classmethod
    def today(cls):
        return cls.fromtimestamp(_clock.time())

    @classmethod
    def utcnow(cls):
        return cls.utcfromtimestamp(_clock.time())

    @classmethod
    def utcfromtimestamp(cls, t):
        parts = _split_timestamp(t)
        v = _moment(parts[0])
        return cls(v[0], v[1], v[2], v[3], v[4], v[5], parts[1])

    @classmethod
    def fromtimestamp(cls, timestamp, tz=None):
        if tz is None:
            parts = _split_timestamp(timestamp)
            v = _local_moment(parts[0])
            return cls(v[0], v[1], v[2], v[3], v[4], v[5], parts[1])
        offset = tz.utcoffset(None)
        moment = cls.utcfromtimestamp(timestamp)
        return (moment + offset).replace(tzinfo=tz)

    @classmethod
    def combine(cls, date, time, tzinfo=_KEEP):
        zone = time.tzinfo if tzinfo is _KEEP else tzinfo
        return cls(date.year, date.month, date.day, time.hour, time.minute, time.second,
                   time.microsecond, zone)

    @classmethod
    def fromisoformat(cls, date_string):
        _isoformat_argument(date_string)
        try:
            s = date_string
            if len(s) < 7:
                raise ValueError("too short")
            cut = _date_length(s)
            d = _parse_iso_date(s[:cut])
            t = [0, 0, 0, 0, None]
            if len(s) > cut:
                # one separator character, which may take more than one byte
                i = cut + 1
                while i < len(s) and ord(s[i]) >= 128 and ord(s[i]) < 192:
                    i += 1
                t = _parse_iso_time(s[i:])
        except (ValueError, IndexError):
            _bad_iso(date_string)
        return cls(d[0], d[1], d[2], t[0], t[1], t[2], t[3], _zone_of(t[4]))

    @classmethod
    def strptime(cls, data_string, format):
        v = _strptime(data_string, format)
        return cls(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7])

    def date(self):
        return date(self.year, self.month, self.day)

    def time(self):
        return time(self.hour, self.minute, self.second, self.microsecond)

    def timetz(self):
        return time(self.hour, self.minute, self.second, self.microsecond, self.tzinfo)

    def utcoffset(self):
        if self.tzinfo is None:
            return None
        return self.tzinfo.utcoffset(self)

    def dst(self):
        if self.tzinfo is None:
            return None
        return self.tzinfo.dst(self)

    def tzname(self):
        if self.tzinfo is None:
            return None
        return self.tzinfo.tzname(self)

    def replace(self, year=_KEEP, month=_KEEP, day=_KEEP, hour=_KEEP, minute=_KEEP,
                second=_KEEP, microsecond=_KEEP, tzinfo=_KEEP):
        return type(self)(self.year if year is _KEEP else year,
                          self.month if month is _KEEP else month,
                          self.day if day is _KEEP else day,
                          self.hour if hour is _KEEP else hour,
                          self.minute if minute is _KEEP else minute,
                          self.second if second is _KEEP else second,
                          self.microsecond if microsecond is _KEEP else microsecond,
                          self.tzinfo if tzinfo is _KEEP else tzinfo)

    # the time since 0001-01-01, moved to UTC when there is a time zone
    def _since(self):
        span = timedelta(self.toordinal(), self.hour * 3600 + self.minute * 60 + self.second,
                         self.microsecond)
        offset = self.utcoffset()
        if offset is not None:
            span = span - offset
        return span

    # whole seconds since 1970, of the clock this datetime shows
    def _shown(self):
        return ((self.toordinal() - _EPOCH_ORDINAL) * 86400 + self.hour * 3600 + self.minute * 60
                + self.second)

    def timestamp(self):
        if self.tzinfo is None:
            return _local_to_utc(self._shown(), False) + self.microsecond / 1e6
        return (self._since() - timedelta(_EPOCH_ORDINAL)).total_seconds()

    def astimezone(self, tz=None):
        if tz is not None and not isinstance(tz, tzinfo):
            raise TypeError("tzinfo argument must be None or of a tzinfo subclass, not type '"
                            + _type_name(tz) + "'")
        if tz is not None and tz is self.tzinfo:
            return self
        offset = self.utcoffset()
        if offset is None:
            shown = self._shown()
            # in the hour that is never shown CPython takes the zone of before the change
            at = min(_local_to_utc(shown, False), _local_to_utc(shown, True))
            offset = timedelta(0, _local_offset(at))
        utc = self - offset
        if tz is None:
            tz = _local_zone(utc._shown())
        return (utc + tz.utcoffset(None)).replace(tzinfo=tz)

    def isoformat(self, sep="T", timespec="auto"):
        if not isinstance(sep, str) or len(sep) == 0 or len(sep.ljust(2)) != len(sep) + 1:
            raise TypeError("isoformat() argument 1 must be a unicode character, not "
                            + _type_name(sep))
        out = "%04d-%02d-%02d" % [self.year, self.month, self.day] + sep
        out += _time_text(self.hour, self.minute, self.second, self.microsecond, timespec)
        return out + _offset_text(self.utcoffset(), ":")

    def ctime(self):
        return (_DAYS[self.weekday()][:3] + " " + _MONTHS[self.month - 1][:3]
                + " %2d %02d:%02d:%02d %04d" % [self.day, self.hour, self.minute, self.second,
                                                 self.year])

    def strftime(self, format):
        return _strftime(format, self.year, self.month, self.day, self.hour, self.minute,
                         self.second, self.microsecond, self.utcoffset(), self.tzname())

    def __str__(self):
        return self.isoformat(" ")

    def __repr__(self):
        out = ("datetime.datetime(%d, %d, %d, " % [self.year, self.month, self.day]
               + _time_repr(self.hour, self.minute, self.second, self.microsecond))
        if self.tzinfo is not None:
            out += ", tzinfo=" + repr(self.tzinfo)
        return out + ")"

    def __add__(self, other):
        if not isinstance(other, timedelta):
            _no_operator("+", self, other)
        s = self.hour * 3600 + self.minute * 60 + self.second + other.seconds
        us = self.microsecond + other.microseconds
        if us >= 1000000:
            us -= 1000000
            s += 1
        n = self.toordinal() + other.days + s // 86400
        s = s % 86400
        if n < 1 or n > _MAX_ORDINAL:
            raise OverflowError("date value out of range")
        v = _ord2ymd(n)
        return type(self)(v[0], v[1], v[2], s // 3600, s // 60 % 60, s % 60, us, self.tzinfo)

    def __radd__(self, other):
        if not isinstance(other, timedelta):
            _no_operator("+", other, self)
        return self.__add__(other)

    def __sub__(self, other):
        if isinstance(other, timedelta):
            return self.__add__(-other)
        if not isinstance(other, datetime):
            _no_operator("-", self, other)
        if (self.utcoffset() is None) != (other.utcoffset() is None):
            raise TypeError("can't subtract offset-naive and offset-aware datetimes")
        if self.tzinfo is None:
            return timedelta(self.toordinal() - other.toordinal(),
                             (self.hour - other.hour) * 3600 + (self.minute - other.minute) * 60
                             + self.second - other.second,
                             self.microsecond - other.microsecond)
        return self._since() - other._since()

    def _cmp(self, other, sign):
        if not isinstance(other, datetime):
            if isinstance(other, date):
                raise TypeError("can't compare datetime.datetime to datetime.date")
            _no_order(sign, self, other)
        if self.tzinfo is other.tzinfo:
            a = [self.year, self.month, self.day, self.hour, self.minute, self.second,
                 self.microsecond]
            b = [other.year, other.month, other.day, other.hour, other.minute, other.second,
                 other.microsecond]
            for i in range(7):
                if a[i] != b[i]:
                    return -1 if a[i] < b[i] else 1
            return 0
        if (self.utcoffset() is None) != (other.utcoffset() is None):
            raise TypeError("can't compare offset-naive and offset-aware datetimes")
        return self._since()._cmp(other._since())

    def __eq__(self, other):
        if not isinstance(other, datetime):
            return False
        if self.tzinfo is not other.tzinfo and (self.utcoffset() is None) != (
                other.utcoffset() is None):
            return False
        return self._cmp(other, "==") == 0

    def __hash__(self):
        if self.tzinfo is None:
            return hash([self.year, self.month, self.day, self.hour, self.minute, self.second,
                         self.microsecond])
        return hash(self._since())

    min = datetime(1, 1, 1)
    max = datetime(9999, 12, 31, 23, 59, 59, 999999)
    resolution = timedelta(0, 0, 1)
