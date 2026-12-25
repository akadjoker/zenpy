# fractions: Fraction, a rational number. See docs/zenpy_fractions.md.
# The numerator and the denominator are zen integers, of 64 bits.
from math import gcd, frexp


def _parse(text):
    s = text.strip()
    top, slash, bottom = s.partition("/")
    try:
        if slash:
            if not bottom[:1].isdigit():
                raise ValueError
            return int(top), int(bottom)
        mantissa, e, exponent = s.lower().partition("e")
        whole, dot, digits = mantissa.partition(".")
        power = int(exponent) if e else 0
        if dot and digits and not digits[0].isdigit() or not (whole.strip("+-") or digits) or s != s.strip("_"):
            raise ValueError
        negative = whole[:1] == "-"
        number = abs(int(whole)) if whole.strip("+-") else 0
        if digits:
            number = number * 10 ** len(digits) + int(digits)
            power -= len(digits)
        if negative:
            number = -number
        return (number * 10 ** power, 1) if power >= 0 else (number, 10 ** -power)
    except ValueError:
        raise ValueError("Invalid literal for Fraction: " + repr(text)) from None


def _ratio(x):
    # the exact value of a float
    if x != x:
        raise ValueError("cannot convert NaN to integer ratio")
    if x in (float("inf"), float("-inf")):
        raise OverflowError("cannot convert Infinity to integer ratio")
    m, e = frexp(x)
    n = int(m * 9007199254740992.0)
    e -= 53
    while n and n % 2 == 0:
        n //= 2
        e += 1
    return (n * 2 ** e, 1) if e >= 0 else (n, 2 ** -e)


class Fraction:
    def __init__(self, numerator=0, denominator=None):
        if isinstance(numerator, str):
            if denominator is not None:
                raise TypeError("both arguments should be Rational instances")
            n, d = _parse(numerator)
        elif isinstance(numerator, float):
            if denominator is not None:
                raise TypeError("both arguments should be Rational instances")
            n, d = _ratio(numerator)
        elif isinstance(numerator, Fraction):
            n = numerator.numerator
            d = numerator.denominator
        elif isinstance(numerator, int):
            n = int(numerator)
            d = 1
        else:
            raise TypeError("argument should be a string or a Rational instance")
        if isinstance(denominator, Fraction):
            n *= denominator.denominator
            d *= denominator.numerator
        elif isinstance(denominator, int):
            d *= denominator
        elif denominator is not None:
            raise TypeError("both arguments should be Rational instances")
        if d == 0:
            raise ZeroDivisionError("Fraction(" + str(n) + ", 0)")
        g = gcd(n, d)
        if d < 0:
            g = -g
        self.numerator = n // g
        self.denominator = d // g

    @classmethod
    def from_float(cls, x):
        return cls(x)

    def as_integer_ratio(self):
        return self.numerator, self.denominator

    def is_integer(self):
        return self.denominator == 1

    def limit_denominator(self, max_denominator=1000000):
        if max_denominator < 1:
            raise ValueError("max_denominator should be at least 1")
        if self.denominator <= max_denominator:
            return Fraction(self)
        p0, q0, p1, q1 = 0, 1, 1, 0
        n, d = self.numerator, self.denominator
        while True:
            a = n // d
            q2 = q0 + a * q1
            if q2 > max_denominator:
                break
            p0, q0, p1, q1 = p1, q1, p0 + a * p1, q2
            n, d = d, n - a * d
        k = (max_denominator - q0) // q1
        if 2 * d * (q0 + k * q1) <= self.denominator:
            return Fraction(p1, q1)
        return Fraction(p0 + k * p1, q0 + k * q1)

    def __repr__(self):
        return "Fraction(" + str(self.numerator) + ", " + str(self.denominator) + ")"

    def __str__(self):
        return str(self.numerator) if self.denominator == 1 else str(self.numerator) + "/" + str(self.denominator)

    def __format__(self, spec):
        return format(float(self), spec) if spec and spec[-1] in "eEfFgG%" else format(str(self), spec)

    def __hash__(self):
        return hash(self.numerator) if self.denominator == 1 else hash(float(self))

    def __float__(self):
        return self.numerator / self.denominator

    def __int__(self):
        return self.__trunc__()

    def __trunc__(self):
        return -(-self.numerator // self.denominator) if self.numerator < 0 else self.numerator // self.denominator

    def __floor__(self):
        return self.numerator // self.denominator

    def __ceil__(self):
        return -(-self.numerator // self.denominator)

    def __round__(self, ndigits=None):
        if ndigits is not None:
            shift = 10 ** abs(ndigits)
            if ndigits > 0:
                return Fraction(round(self * shift), shift)
            return Fraction(round(self / shift) * shift)
        low = self.numerator // self.denominator
        twice = (self.numerator % self.denominator) * 2
        if twice > self.denominator or (twice == self.denominator and low % 2):
            low += 1
        return low

    def __bool__(self):
        return self.numerator != 0

    def __neg__(self):
        return Fraction(-self.numerator, self.denominator)

    def __pos__(self):
        return Fraction(self)

    def __abs__(self):
        return Fraction(abs(self.numerator), self.denominator)

    def __eq__(self, other):
        if isinstance(other, Fraction):
            return self.numerator == other.numerator and self.denominator == other.denominator
        if isinstance(other, int):
            return self.denominator == 1 and self.numerator == other
        if isinstance(other, float):
            return float(self) == other
        return NotImplemented

    def _order(self, other):
        # below 0, 0 or above 0; None: `other` is not a number
        if isinstance(other, float):
            mine = float(self)
            return (mine > other) - (mine < other)
        if isinstance(other, int):
            return self.numerator - other * self.denominator
        if isinstance(other, Fraction):
            return self.numerator * other.denominator - other.numerator * self.denominator
        return None

    def __lt__(self, other):
        order = self._order(other)
        return NotImplemented if order is None else order < 0

    def __le__(self, other):
        order = self._order(other)
        return NotImplemented if order is None else order <= 0

    def __gt__(self, other):
        order = self._order(other)
        return NotImplemented if order is None else order > 0

    def __ge__(self, other):
        order = self._order(other)
        return NotImplemented if order is None else order >= 0

    def __add__(self, other):
        if isinstance(other, float):
            return float(self) + other
        if isinstance(other, int):
            return Fraction(self.numerator + other * self.denominator, self.denominator)
        if not isinstance(other, Fraction):
            return NotImplemented
        g = gcd(self.denominator, other.denominator)
        part = other.denominator // g
        return Fraction(self.numerator * part + other.numerator * (self.denominator // g), self.denominator * part)

    def __radd__(self, other):
        return self + other

    def __sub__(self, other):
        return self + -other if isinstance(other, (int, float, Fraction)) else NotImplemented

    def __rsub__(self, other):
        return -self + other

    def __mul__(self, other):
        if isinstance(other, float):
            return float(self) * other
        if isinstance(other, int):
            other = Fraction(other)
        elif not isinstance(other, Fraction):
            return NotImplemented
        # taken out before the products, which must fit 64 bits
        a = gcd(self.numerator, other.denominator)
        b = gcd(other.numerator, self.denominator)
        return Fraction((self.numerator // a) * (other.numerator // b), (self.denominator // b) * (other.denominator // a))

    def __rmul__(self, other):
        return self * other

    def _inverse(self):
        if self.numerator == 0:
            raise ZeroDivisionError("Fraction(" + str(self.denominator) + ", 0)")
        return Fraction(self.denominator, self.numerator)

    def __truediv__(self, other):
        if isinstance(other, float):
            return float(self) / other
        if isinstance(other, int):
            other = Fraction(other)
        elif not isinstance(other, Fraction):
            return NotImplemented
        if other.numerator == 0:
            raise ZeroDivisionError("Fraction(" + str((self.numerator > 0) - (self.numerator < 0)) + ", 0)")
        return self * other._inverse()

    def __rtruediv__(self, other):
        return other / float(self) if isinstance(other, float) else self._inverse() * other

    def __floordiv__(self, other):
        q = self / other
        return q // 1.0 if isinstance(q, float) else q.__floor__()

    def __rfloordiv__(self, other):
        q = other / self
        return q // 1.0 if isinstance(q, float) else q.__floor__()

    def __mod__(self, other):
        return float(self) % other if isinstance(other, float) else self - other * (self // other)

    def __rmod__(self, other):
        return other % float(self) if isinstance(other, float) else Fraction(other) % self

    def __divmod__(self, other):
        return self // other, self % other

    def __pow__(self, other):
        if isinstance(other, Fraction):
            if other.denominator != 1:
                return float(self) ** float(other)
            other = other.numerator
        if isinstance(other, float):
            return float(self) ** other
        if other >= 0:
            return Fraction(self.numerator ** other, self.denominator ** other)
        base = self._inverse()
        return Fraction(base.numerator ** -other, base.denominator ** -other)

    def __rpow__(self, other):
        return other ** self.numerator if self.denominator == 1 and self.numerator >= 0 else float(other) ** float(self)
