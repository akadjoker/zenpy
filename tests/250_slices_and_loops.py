# J62 B7: slices as targets, else of a loop, a conditional over lines, `...`, type aliases.
xs = [0, 1, 2, 3, 4, 5]
xs[1:3] = [9, 9, 9]
assert xs == [0, 9, 9, 9, 3, 4, 5]
xs[:1] = []
del xs[-2:]
assert xs == [9, 9, 9, 3]
xs[::2] = ["a", "b"]
assert xs == ["a", 9, "b", 3]
xs[len(xs):] = (7, 8)
del xs[::3]
assert xs == [9, "b", 7, 8]
xs = [9, "b", 7, 8]
xs[1:1] = range(2)
xs[-1:] += [5]
assert xs == [9, 0, 1, "b", 7, 8, 5]
del xs[:]
assert xs == []
ys = [1, 2, 3]
try:
    ys[::2] = [1]
    assert False
except ValueError as e:
    assert str(e) == "attempt to assign sequence of size 1 to extended slice of size 2"


def prime(n):
    for k in range(2, n):
        if n % k == 0:
            break
    else:
        return True
    return False


assert [n for n in range(2, 14) if prime(n)] == [2, 3, 5, 7, 11, 13]
n, out = 0, []
while n < 3:
    n += 1
    if n == 2:
        continue
    out.append(n)
else:
    out.append("end")
for _ in []:
    pass
else:
    out.append("empty")
while True:
    break
else:
    out.append("never")
assert out == [1, 3, "end", "empty"]
label = ("big"
         if n > 5
         else "small")
assert label == "small"


def todo():
    ...


assert todo() is None and ... is Ellipsis
Vector = list[float]
Number = int | float
Maybe = dict[str, int] | None
type Tree = tuple[Tree, int] | None


def scale(v: Vector, k: Number, extra: Maybe = None) -> Vector:
    return [x * k for x in v]


assert scale([1.0, 2.0], 2) == [2.0, 4.0]
assert isinstance(3, Number) and isinstance(2.5, int | float) and not isinstance("s", int | None)
assert isinstance(None, int | None)
assert range(5)[1:3] == range(1, 3) and list(range(10)[::-3]) == [9, 6, 3, 0]
print("ok")
