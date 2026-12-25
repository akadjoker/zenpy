# Native methods get an object of their own class, hidden fields stay hidden, and the values of a spread stay alive.
import gc
import io
import sys
from enum import Enum


def attempt(f, *args, **kw):
    try:
        return f(*args, **kw)
    except Exception as e:
        return type(e).__name__


def fun():
    pass


for call in (lambda: slice.indices(3, 4), lambda: io.StringIO.write(3, "x"), lambda: Exception.__str__(5),
             lambda: ValueError.__str__(slice(1)), lambda: io.StringIO.getvalue([1])):
    print(attempt(call))
f = io.StringIO.write
print(attempt(f, 3, "x"))
s = io.StringIO()
print(f(s, "ok"), s.getvalue())


class C(Enum):
    A = 1
    B = 2


try:
    C.__members__["X"] = 5
except TypeError as e:
    print(e)
try:
    del C.__members__["A"]
except TypeError as e:
    print(e)
print(list(C.__members__), C.__members__["A"], "X" in C.__members__, dict(C.__members__) == {"A": C.A, "B": C.B})
print([c.name for c in list(C)], C(2).name, attempt(C, 5), len(C))

it = iter([1, 2, 3])
print(next(it))
print(attempt(setattr, it, "__position", -7), attempt(setattr, it, "__iterable", 5), attempt(delattr, it, "__position"))
print(next(it))
xs = [1, 2, 3, 4]
it = iter(xs)
next(it), next(it), next(it)
xs.clear()
print(attempt(next, it))
xs = [1, 2, 3, 4, 5, 6]
seen = []
for x in xs:
    seen.append(x)
    if x == 2:
        del xs[1:]
print(seen)


class Own:
    def __init__(self):
        self.__position = 1

    def move(self):
        self.__position += 1
        return self.__position


print(Own().move())


class G:
    def __init__(self, held=None):
        self.held = held

    def __str__(self):
        held.clear()
        gc.collect()
        return "G"

    def __lt__(self, other):
        held.clear()
        gc.collect()
        return False


def fill():
    held.clear()
    held.extend([G(), "a" * 30, "b" * 30, "c" * 31])


def many(v):
    a = b = c = d = e = f = g = h = i = j = k = m = n = o = p = q = [v] * 3
    held.clear()
    gc.collect()
    return len(a) + len(q)


held = []
fill()
print(*held)
fill()
print(*held, sep="-" + "=" * 3, end="|" + "\n")
fill()
print("{0} {1} {2} {3}".format(*held))
fill()
print("{} {} {} {x}".format(*held, x="x" * 20)[:80])
fill()
print(len(max(*held[1:], key=many)))
fill()
print(sorted(*[held[1:]], key=many)[0][:2])
fill()
print([v for v in map(many, *[held[1:]])])


class Sub(io.StringIO):
    def write(self, *parts):
        return super().write(*["".join(parts)])


t = Sub()
t.write("x" * 30, "y" * 30)
print(len(t.getvalue()))
fill()
e = ValueError(*held)
held.clear()
gc.collect()
print(e.args[1], e.args[3])
sys.stdout.write(*["last\n"])
