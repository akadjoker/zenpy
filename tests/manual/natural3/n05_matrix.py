"""A Matrix class and some statistics on top of it."""
import math
import statistics
from fractions import Fraction
from functools import reduce
from itertools import chain, product
from operator import mul


class Matrix:
    __slots__ = ("rows",)

    def __init__(self, rows):
        rows = [list(r) for r in rows]
        if not rows or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError("rows of different lengths")
        self.rows = rows

    @classmethod
    def identity(cls, n):
        return cls([[int(i == j) for j in range(n)] for i in range(n)])

    @classmethod
    def from_function(cls, n, m, f):
        return cls((f(i, j) for j in range(m)) for i in range(n))

    @property
    def shape(self):
        return len(self.rows), len(self.rows[0])

    @property
    def T(self):
        return Matrix(zip(*self.rows))

    def __getitem__(self, key):
        if isinstance(key, tuple):
            i, j = key
            if isinstance(i, slice) or isinstance(j, slice):
                rows = self.rows[i] if isinstance(i, slice) else [self.rows[i]]
                return Matrix([r[j] if isinstance(j, slice) else [r[j]] for r in rows])
            return self.rows[i][j]
        return self.rows[key]

    def __setitem__(self, key, value):
        i, j = key
        self.rows[i][j] = value

    def __eq__(self, other):
        if not isinstance(other, Matrix):
            return NotImplemented
        return self.rows == other.rows

    def __add__(self, other):
        return Matrix([a + b for a, b in zip(r, s, strict=True)] for r, s in zip(self.rows, other.rows))

    def __neg__(self):
        return self * -1

    def __sub__(self, other):
        return self + -other

    def __mul__(self, k):
        return Matrix([x * k for x in row] for row in self.rows)

    __rmul__ = __mul__

    def __matmul__(self, other):
        if self.shape[1] != other.shape[0]:
            raise ValueError(f"cannot multiply {self.shape} by {other.shape}")
        columns = list(zip(*other.rows))
        return Matrix([sum(map(mul, row, col)) for col in columns] for row in self.rows)

    def __pow__(self, n):
        result, base = Matrix.identity(len(self.rows)), self
        while n:
            n, odd = divmod(n, 2)
            if odd:
                result = result @ base
            base = base @ base
        return result

    def __iter__(self):
        return chain.from_iterable(self.rows)

    def __repr__(self):
        return f"{type(self).__name__}({self.rows})"

    def __format__(self, spec):
        cells = [[format(x, spec) for x in row] for row in self.rows]
        widths = [max(map(len, col)) for col in zip(*cells)]
        return "\n".join("[" + "  ".join(c.rjust(w) for c, w in zip(row, widths)) + "]" for row in cells)

    def reduced(self):
        """The reduced row echelon form and the determinant of the left square."""
        m = [[Fraction(x) for x in row] for row in self.rows]
        det, lead = Fraction(1), 0
        for col in range(len(m)):
            pivot = next((r for r in range(lead, len(m)) if m[r][col] != 0), None)
            if pivot is None:
                return Matrix(m), Fraction(0)
            if pivot != lead:
                m[lead], m[pivot] = m[pivot], m[lead]
                det = -det
            det *= m[lead][col]
            m[lead] = [x / m[lead][col] for x in m[lead]]
            for r in range(len(m)):
                if r != lead and m[r][col]:
                    factor = m[r][col]
                    m[r] = [a - factor * b for a, b in zip(m[r], m[lead])]
            lead += 1
        return Matrix(m), det

    def inverse(self):
        n = len(self.rows)
        joined = Matrix([*row, *unit] for row, unit in zip(self.rows, Matrix.identity(n).rows))
        form, det = joined.reduced()
        if det == 0:
            raise ZeroDivisionError("singular matrix")
        return form[:, n:]


def linear_fit(xs, ys):
    a = Matrix([1, x] for x in xs)
    b = Matrix([y] for y in ys)
    return tuple(float(v) for v in ((a.T @ a).inverse() @ a.T @ b))


def main():
    a = Matrix([[2, 1, 0], [1, 3, 1], [0, 1, 4]])
    b = Matrix.from_function(3, 3, lambda i, j: i * 3 + j)
    print(a @ b, a.shape, (a + b)[1], (a - b)[2, 0])
    print(f"{b @ b:4d}")
    print(2 * a == a * 2, a == b, a != b, a == "a")
    print(Matrix([[1, 1], [1, 0]]) ** 30)
    form, det = a.reduced()
    print("det", det, a.inverse()[0], (a @ a.inverse()) == Matrix.identity(3))
    print(f"{a.inverse().T * 1.0:.3f}")
    for bad in (lambda: a @ Matrix([[1, 2]]), lambda: Matrix([[1], [1, 2]]), lambda: Matrix([[1, 2], [2, 4]]).inverse()):
        try:
            bad()
        except (ValueError, ZeroDivisionError) as e:
            print(f"{type(e).__name__}: {e}")
    a[0, 0] = 10
    print(a[0], sum(a), max(b), reduce(mul, [x for x in a if x], 1))

    data = [2.5, 3.1, 4.7, 5.0, 5.0, 6.8, 7.2, 9.9]
    print(f"mean {statistics.mean(data):.4f} median {statistics.median(data)} mode {statistics.mode(data)}")
    print(f"stdev {statistics.stdev(data):.6f} pvariance {statistics.pvariance(data):.6f}")
    print([round(q, 3) for q in statistics.quantiles(data, n=4)])
    c, m = linear_fit(range(len(data)), data)
    print(f"y = {c:.4f} + {m:.4f} x; r2 = {1 - math.fsum((y - (c + m * x)) ** 2 for x, y in enumerate(data)) / (statistics.pvariance(data) * len(data)):.5f}")
    print(sum(1 for x, y in product(range(1, 20), repeat=2) if math.gcd(x, y) == 1), math.comb(10, 3), math.isqrt(200), math.prod(range(1, 8)))


if __name__ == "__main__":
    main()
