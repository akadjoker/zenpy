"""Matrix, vector and a tiny neural network without numpy."""
import math
import operator
from functools import reduce


class Random:
    def __init__(self, seed):
        self.s = seed

    def random(self):
        self.s = (self.s * 16807) % 2147483647
        return self.s / 2147483647

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def shuffle(self, seq):
        for i in range(len(seq) - 1, 0, -1):
            j = int(self.random() * (i + 1))
            seq[i], seq[j] = seq[j], seq[i]


class Vector:
    def __init__(self, *values):
        self.values = tuple(float(v) for v in values)

    def __add__(self, other):
        return Vector(*[a + b for a, b in zip(self.values, other.values)])

    def __sub__(self, other):
        return Vector(*[operator.sub(a, b) for a, b in zip(self.values, other.values)])

    def __neg__(self):
        return self * -1

    def __mul__(self, k):
        if isinstance(k, Vector):
            return sum(a * b for a, b in zip(self, k))
        return Vector(*[v * k for v in self.values])

    def __rmul__(self, k):
        return self.__mul__(k)

    def __truediv__(self, k):
        return self * (1 / k)

    def __abs__(self):
        return math.sqrt(self * self)

    def __len__(self):
        return len(self.values)

    def __getitem__(self, i):
        return self.values[i]

    def __iter__(self):
        for v in self.values:
            yield v

    def __eq__(self, other):
        return self.values == other.values

    def __bool__(self):
        return any(self.values)

    def __repr__(self):
        return "Vector(%s)" % ", ".join(f"{v:g}" for v in self.values)


class Matrix:
    def __init__(self, rows):
        self.rows = [list(r) for r in rows]
        if len({len(r) for r in self.rows}) != 1:
            raise ValueError("ragged matrix")

    @classmethod
    def identity(cls, n):
        return cls([[1 if i == j else 0 for j in range(n)] for i in range(n)])

    @classmethod
    def zeros(cls, r, c):
        return cls([[0] * c for _ in range(r)])

    def shape(self):
        return len(self.rows), len(self.rows[0])

    def T(self):
        return Matrix(zip(*self.rows))

    def __getitem__(self, key):
        i, j = key
        return self.rows[i][j]

    def __setitem__(self, key, value):
        i, j = key
        self.rows[i][j] = value

    def map(self, fn):
        return Matrix([[fn(v) for v in row] for row in self.rows])

    def zip_with(self, other, fn):
        assert self.shape() == other.shape(), f"shape mismatch {tup(self.shape())} vs {tup(other.shape())}"
        return Matrix([[fn(x, y) for x, y in zip(a, b)] for a, b in zip(self.rows, other.rows)])

    def __add__(self, other):
        return self.zip_with(other, operator.add)

    def __sub__(self, other):
        return self.zip_with(other, operator.sub)

    def __mul__(self, scalar):
        return self.map(lambda v: v * scalar)

    def __rmul__(self, scalar):
        return self * scalar

    def __matmul__(self, other):
        if self.shape()[1] != other.shape()[0]:
            raise ValueError("cannot multiply %dx%d by %dx%d" % (self.shape() + other.shape()))
        cols = list(zip(*other.rows))
        return Matrix([[sum(a * b for a, b in zip(row, col)) for col in cols] for row in self.rows])

    def __pow__(self, n):
        result = Matrix.identity(self.shape()[0])
        base = self
        while n:
            if n & 1:
                result = result.__matmul__(base)
            base = base.__matmul__(base)
            n >>= 1
        return result

    def __eq__(self, other):
        return isinstance(other, Matrix) and self.rows == other.rows

    def __str__(self):
        cells = [[f"{v:.3f}" if isinstance(v, float) else str(v) for v in row] for row in self.rows]
        widths = [max(len(c) for c in col) for col in zip(*cells)]
        return "\n".join("| " + "  ".join(c.rjust(w) for c, w in zip(row, widths)) + " |" for row in cells)

    def determinant(self):
        n = self.shape()[0]
        m = [[float(v) for v in row] for row in self.rows]
        det = 1.0
        for col in range(n):
            pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
            if abs(m[pivot][col]) < 1e-12:
                return 0.0
            if pivot != col:
                m[col], m[pivot] = m[pivot], m[col]
                det = -det
            det *= m[col][col]
            for r in range(col + 1, n):
                factor = m[r][col] / m[col][col]
                m[r] = m[r][:col] + [a - factor * b for a, b in zip(m[r][col:], m[col][col:])]
        return det


def tup(seq):
    return "(" + ", ".join([repr(v) for v in seq]) + ")"


def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x))


def dsigmoid(y):
    return y * (1.0 - y)


class Network:
    def __init__(self, sizes, rng, lr=0.5):
        self.lr = lr
        self.weights = [Matrix([[rng.uniform(-1, 1) for _ in range(a)] for _ in range(b)])
                        for a, b in zip(sizes, sizes[1:])]
        self.biases = [Matrix([[rng.uniform(-1, 1)] for _ in range(b)]) for b in sizes[1:]]

    def forward(self, inputs):
        activations = [Matrix([[x] for x in inputs])]
        for w, b in zip(self.weights, self.biases):
            activations.append((w.__matmul__(activations[-1]) + b).map(sigmoid))
        return activations

    def train(self, inputs, targets):
        acts = self.forward(inputs)
        error = Matrix([[t] for t in targets]) - acts[-1]
        loss = sum(e[0] ** 2 for e in error.rows)
        for i in reversed(range(len(self.weights))):
            grad = error.zip_with(acts[i + 1].map(dsigmoid), operator.mul)
            error = self.weights[i].T().__matmul__(error)
            self.weights[i] += grad.__matmul__(acts[i].T()) * self.lr
            self.biases[i] += grad * self.lr
        return loss

    def predict(self, inputs):
        return [row[0] for row in self.forward(inputs)[-1].rows]


def main():
    a = Vector(1, 2, 3)
    b = Vector(4, -5, 6)
    print(a + b, a - b, -a)
    print(a * b, 3 * a, a / 2)
    print(f"{a.__abs__():.6f} {b.__abs__():.4e}")
    print(len(a), a[0], a[-1], tup(a.values[1:]), list(b), tup(a))
    print(a == Vector(1, 2, 3), a != b, bool(Vector(0, 0)), bool(a))
    total = reduce(operator.add, [a, b, a], Vector(0, 0, 0))
    print(total, max(total), min(total), sum(total))
    x, y, z = total
    print(x, y, z, list(total) + [0])

    m = Matrix([[2, 1, 0], [1, 3, 1], [0, 1, 4]])
    n = Matrix([(1, 0, 2), (0, 1, 0), (3, 0, 1)])
    print(m)
    print(m.__matmul__(n))
    print(m + n)
    print(m * 2 - n)
    print(0.5 * m)
    print((m ** 3)[0, 0], (m ** 0) == Matrix.identity(3))
    print(m.T() == m, n.T())
    print(f"det m = {m.determinant():.4f}, det n = {n.determinant():+.2f}")
    try:
        m.__matmul__(Matrix([[1, 2]]))
    except ValueError as e:
        print("error:", e)
    try:
        m + Matrix.zeros(2, 2)
    except AssertionError as e:
        print("assert:", e)
    try:
        Matrix([[1], [1, 2]])
    except ValueError as e:
        print("error:", e)

    fib = Matrix([[1, 1], [1, 0]])
    print([(fib ** k)[0, 1] for k in range(1, 15)])
    print(reduce(lambda p, q: p.__matmul__(q), [fib] * 5))
    z = Matrix.zeros(2, 3)
    z[1, 2] = 7
    print(z.rows, tup(z.shape()))

    rng = Random(123)
    net = Network([2, 4, 1], rng, lr=0.8)
    data = [([0, 0], [0]), ([0, 1], [1]), ([1, 0], [1]), ([1, 1], [0])]
    for epoch in range(1, 801):
        rng.shuffle(data)
        loss = sum(net.train(i, t) for i, t in data)
        if epoch % 100 == 0:
            print(f"epoch {epoch:4d} loss {loss:.5f}")
    for inputs, target in sorted(data):
        out = net.predict(inputs)[0]
        print(inputs, target, round(out, 3), int(round(out)) == target[0])
    norms = {f"w{i}": round(math.sqrt(sum(v * v for row in w.rows for v in row)), 4)
             for i, w in enumerate(net.weights)}
    print(norms)
    print(math.floor(-2.5), math.ceil(-2.5), math.isclose(0.1 + 0.2, 0.3), math.pi, math.inf > 1e308)
    print(tup(divmod(-7, 2)), -7 // 2, -7 % 2, round(2.5), round(3.5), int(-2.7), 10 ** 15 / 3)


if __name__ == "__main__":
    main()
