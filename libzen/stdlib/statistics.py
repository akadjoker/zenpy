# statistics: averages and spread. See docs/zenpy_statistics.md.
# Python works with exact fractions; here sums of floats are kept exact with math.fsum
# and the last division is corrected, so the results have the same digits.

import math


class StatisticsError(ValueError):
    pass


def _product(a, b):
    # a * b as [high, low], exact (Dekker)
    p = a * b
    t = 134217729.0 * a
    ah = t - (t - a)
    al = a - ah
    t = 134217729.0 * b
    bh = t - (t - b)
    bl = b - bh
    return [p, ((ah * bh - p) + ah * bl + al * bh) + al * bl]


def _expansion(values):
    # floats whose exact sum is the exact sum of values
    parts = []
    for x in values:
        i = 0
        for y in parts:
            if (x if x >= 0 else -x) < (y if y >= 0 else -y):
                x, y = y, x
            high = x + y
            low = y - (high - x)
            if low != 0.0:
                parts[i] = low
                i += 1
            x = high
        while len(parts) > i:
            parts.pop()
        parts.append(x)
    return parts


def _sum_side(terms, value, d):
    # sign of sum(terms) - value * d
    p = _product(value, d)
    s = math.fsum(terms + [-p[0], -p[1]])
    return s


def _divide(terms, d):
    # sum(terms) / d, rounded once
    d = float(d)
    q = math.fsum(terms) / d
    if not math.isfinite(q):
        raise OverflowError("integer division result too large for a float")
    q += _sum_side(terms, q, d) / d
    best = q
    err = _sum_side(terms, q, d)
    if err != 0.0:
        other = math.nextafter(q, math.inf if err > 0 else -math.inf)
        e = _sum_side(terms, other, d)
        if abs(e) < abs(err):
            best = other
    return best


def _scan(data):
    # [all ints, largest magnitude, sum of the values that are not finite]
    ints = True
    top = 0
    special = None
    for x in data:
        if not (isInt(x) or isBool(x)):
            if not isNumber(x):
                t = type(x)
                raise TypeError("can't convert type '%s' to numerator/denominator"
                                % (t if isString(t) else t.__name__))
            ints = False
            if not math.isfinite(x):
                special = x if special is None else special + x
                continue
        m = x if x >= 0 else -x
        if m > top:
            top = m
    return [ints, top, special]


def mean(data):
    data = list(data)
    n = len(data)
    if n < 1:
        raise StatisticsError("mean requires at least one data point")
    info = _scan(data)
    if info[2] is not None:
        return info[2] / n
    if info[0] and info[1] < 9007199254740992 // n:
        total = 0
        for x in data:
            total += x
        if total % n == 0:
            return total // n
        return total / n
    value = _divide(_expansion([float(x) for x in data]), n)
    if info[0] and value == math.floor(value):
        return int(value)
    return value


def fmean(data, weights=None):
    data = list(data)
    if weights is None:
        n = len(data)
        if n == 0:
            raise StatisticsError("fmean requires at least one data point")
        return math.fsum(data) / n
    weights = list(weights)
    if len(weights) != len(data):
        raise StatisticsError("data and weights must be the same length")
    total = math.fsum([x * w for x, w in zip(data, weights)])
    below = math.fsum(weights)
    if below == 0:
        raise StatisticsError("sum of weights must be non-zero")
    return total / below


def _squares(data):
    # [all ints, terms, n]: sum(terms) is n * sum(x*x) - sum(x)**2, exact for floats
    n = len(data)
    info = _scan(data)
    if info[2] is not None:
        return [False, None, info[2] * info[2]]
    if info[0] and info[1] * n < 67108864:
        total = 0
        squares = 0
        for x in data:
            total += x
            squares += x * x
        return [True, [n * squares - total * total], n]
    parts = []
    values = []
    for x in data:
        v = float(x)
        values.append(v)
        p = _product(v, v)
        parts.append(p[0])
        parts.append(p[1])
    terms = []
    for s in _expansion(parts):
        p = _product(s, float(n))
        terms.append(p[0])
        terms.append(p[1])
    total = _expansion(values)
    for a in total:
        for b in total:
            p = _product(a, b)
            terms.append(-p[0])
            terms.append(-p[1])
    return [info[0], terms, n]


def _variance(data, ddof, name, need):
    data = list(data)
    n = len(data)
    if n < ddof + 1:
        raise StatisticsError("%s requires at least %s" % (name, need))
    found = _squares(data)
    terms = found[1]
    if terms is None:
        return [False, [found[2]], 1]
    return [found[0], terms, n * (n - ddof)]


def _as_number(found):
    ints = found[0]
    terms = found[1]
    d = found[2]
    if ints and len(terms) == 1 and isInt(terms[0]):
        top = terms[0]
        if top % d == 0:
            return top // d
        return top / d
    if not math.isfinite(terms[0]):
        return terms[0]
    value = _divide(terms, d)
    if ints and value == math.floor(value):
        return int(value)
    return value


def variance(data, xbar=None):
    if xbar is not None:
        raise NotImplementedError("statistics: the xbar / mu argument is not implemented")
    return _as_number(_variance(data, 1, "variance", "two data points"))


def pvariance(data, mu=None):
    if mu is not None:
        raise NotImplementedError("statistics: the xbar / mu argument is not implemented")
    return _as_number(_variance(data, 0, "pvariance", "one data point"))


def _root(found):
    # square root of sum(terms) / d, rounded once
    terms = [float(t) for t in found[1]]
    d = float(found[2])
    if not math.isfinite(terms[0]):
        return math.sqrt(terms[0])
    r = math.sqrt(_divide(terms, d))
    if r == 0.0 or not math.isfinite(r):
        return r
    # move to the neighbour while the exact value is past the midpoint
    for towards in [math.inf, 0.0]:
        while True:
            other = math.nextafter(r, towards)
            half = (other - r) / 2.0
            test = list(terms)
            square = _product(r, r)
            for piece in [square[0], square[1], 2.0 * r * half, half * half]:
                p = _product(piece, d)
                test.append(-p[0])
                test.append(-p[1])
            side = math.fsum(test)
            if (towards > r and side > 0) or (towards < r and side < 0):
                r = other
            else:
                break
    return r


def stdev(data, xbar=None):
    if xbar is not None:
        raise NotImplementedError("statistics: the xbar / mu argument is not implemented")
    return _root(_variance(data, 1, "stdev", "two data points"))


def pstdev(data, mu=None):
    if mu is not None:
        raise NotImplementedError("statistics: the xbar / mu argument is not implemented")
    return _root(_variance(data, 0, "pstdev", "one data point"))


def median(data):
    data = sorted(data)
    n = len(data)
    if n == 0:
        raise StatisticsError("no median for empty data")
    if n % 2 == 1:
        return data[n // 2]
    i = n // 2
    return (data[i - 1] + data[i]) / 2


def median_low(data):
    data = sorted(data)
    n = len(data)
    if n == 0:
        raise StatisticsError("no median for empty data")
    if n % 2 == 1:
        return data[n // 2]
    return data[n // 2 - 1]


def median_high(data):
    data = sorted(data)
    n = len(data)
    if n == 0:
        raise StatisticsError("no median for empty data")
    return data[n // 2]


def _counts(data):
    counts = {}
    for x in data:
        counts[x] = counts.get(x, 0) + 1
    return counts


def mode(data):
    counts = _counts(data)
    if not counts:
        raise StatisticsError("no mode for empty data")
    best = None
    top = 0
    for value, n in counts.items():
        if n > top:
            best = value
            top = n
    return best


def multimode(data):
    counts = _counts(data)
    top = 0
    for n in counts.values():
        if n > top:
            top = n
    return [value for value, n in counts.items() if n == top]


def quantiles(data, *, n=4, method="exclusive"):
    if n < 1:
        raise StatisticsError("n must be at least 1")
    data = sorted(data)
    size = len(data)
    if size < 2:
        raise StatisticsError("must have at least two data points")
    out = []
    if method == "inclusive":
        m = size - 1
        for i in range(1, n):
            j, rest = divmod(i * m, n)
            out.append((data[j] * (n - rest) + data[j + 1] * rest) / n)
        return out
    if method == "exclusive":
        m = size + 1
        for i in range(1, n):
            j = i * m // n
            if j < 1:
                j = 1
            elif j > size - 1:
                j = size - 1
            rest = i * m - j * n
            out.append((data[j - 1] * (n - rest) + data[j] * rest) / n)
        return out
    raise ValueError("Unknown method: %r" % method)
