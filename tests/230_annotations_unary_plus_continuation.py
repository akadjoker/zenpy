# From the TheAlgorithms/Python run (tests/manual/thealgorithms): `-> None`, `X | None` and unions in
# annotations, unary plus, and backslash-newline inside a string literal.

def f() -> None:
    return None

def g(a: int | None = None, b: list[int] | None = None, c: str | int = 3) -> tuple[int, int] | None:
    return (len(b or []), c) if a is None else None

class A:
    def __init__(self) -> None:
        self.x = 1

    def m(self, k: "A | None" = None, n: int | float = 1) -> "A | None":
        return k

    def n(self, k: int | None = None) -> int | None:
        return k

assert f() is None
assert g() == (0, 3) or g() == [0, 3]
assert g(1) is None
assert A().x == 1
assert A().m() is None
assert A().n() is None
x: int | None = 5
assert x == 5

y = 4
assert +y == 4 and +2.5 == 2.5
assert (-1 if y > 9 else +1) == 1
try:
    z = "a"
    +z
    assert False
except TypeError:
    pass

s = """a \
b"""
assert s == "a b"
t = "x\
y"
assert t == "xy"
u = 'p\
q' + "z"
assert u == "pqz"

class B:
    def __init__(self, d):
        self.ok = True
        self.x: int = 5
        self.y: list[int] = []
        self.z: "B | None" = None
        self.w: int | None = None
        self.x += 1
        self.d: dict[str, int] = {"a": d}
        self.n = 0

b = B(3)
assert b.x == 6 and b.y == [] and b.z is None and b.w is None and b.d == {"a": 3}
while b.n < 2:
    b.n += 1
if b.ok: assert b.n == 2
assert {b.n: 1} == {2: 1} and [1, 2, 3][b.n:] == [3] and (lambda: b.n)() == 2
b.k: int = 4
assert b.k == 4
print("ok")
