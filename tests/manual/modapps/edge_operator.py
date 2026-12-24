import operator as op
from operator import itemgetter, attrgetter, methodcaller

print(op.add(2, 3), op.sub(2, 3), op.mul("ab", 3), op.truediv(7, 2), op.floordiv(-7, 2), op.mod(-7, 2))
print(op.neg(4), op.pos(-4), op.abs(-4), op.abs(-2.5), op.abs(True), op.pow(2, 10), op.index(True))
print(op.and_(6, 3), op.or_(6, 3), op.xor(6, 3), op.inv(6), op.invert(-1), op.lshift(1, 4), op.rshift(32, 2))
print(op.lt(1, 2), op.le(2, 2), op.eq([1], [1]), op.ne("a", "b"), op.ge(1, 2), op.gt(2, 1))
print(op.not_([]), op.truth([0]), op.is_(None, None), op.is_not([], []))
print(op.concat([1], [2]), op.contains("abc", "b"), op.countOf([1, 2, 1], 1), op.indexOf("abc", "c"))
xs = [1, 2, 3]
op.setitem(xs, 0, 9)
op.delitem(xs, 1)
print(xs, op.getitem(xs, -1))
ys = xs
op.iadd(xs, [7])
print(ys, op.iadd(1, 2), op.imul(3, 4), op.isub(3, 4))
d = {"a": None, "b": 2}
print(op.getitem(d, "a"), itemgetter("b")(d), list(itemgetter("a", "b")(d)), list(itemgetter("b", "b", "a")(d)))
for f in [lambda: op.getitem(d, "z"), lambda: itemgetter("z")(d), lambda: itemgetter("a", "z")(d)]:
    try:
        f()
    except KeyError as e:
        print("KeyError", e)
rows = [[2, "b"], [1, "c"], [2, "a"]]
print(sorted(rows, key=itemgetter(0)), sorted(rows, key=itemgetter(0, 1)), max(rows, key=itemgetter(1)))
print(itemgetter(-1)("abc"))


class Node:
    def __init__(self, name, child):
        self.name = name
        self.child = child

    def greet(self, hi, sep=" "):
        return hi + sep + self.name


n = Node("root", Node("leaf", None))
print(attrgetter("name")(n), attrgetter("child.name")(n), list(attrgetter("name", "child.name")(n)))
print(methodcaller("greet", "oi")(n), methodcaller("greet", "oi", sep=", ")(n))
for f in [lambda: attrgetter("missing")(n), lambda: methodcaller("missing")(n)]:
    try:
        f()
    except AttributeError:
        print("AttributeError")
for f in [lambda: itemgetter(), lambda: attrgetter(1), lambda: op.index(1.5), lambda: op.concat(1, 2), lambda: op.lt(1, "a")]:
    try:
        f()
    except TypeError as e:
        print("TypeError", e)
try:
    op.indexOf([1], 2)
except ValueError as e:
    print("ValueError", e)
