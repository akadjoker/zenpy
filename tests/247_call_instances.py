# J62 B5: __call__.
class Adder:
    def __init__(self, n):
        self.n = n

    def __call__(self, x, scale=1, *rest, **kw):
        return self.n + x * scale + len(rest) + len(kw)


class Child(Adder):
    pass


add = Adder(10)
assert add(1) == 11 and add(1, 2) == 12 and add(1, scale=3) == 13 and add(1, 1, 1, z=1) == 13
assert Child(5)(1) == 6 and callable(add)
assert list(map(add, [1, 2])) == [11, 12]
assert sorted([1, 2, 3], key=lambda v: -add(v)) == [3, 2, 1] and max([1, 5], key=add) == 5


class Holder:
    def __init__(self):
        self.op = add
        self.ops = [add, len]


h = Holder()
assert h.op(2) == 12 and h.ops[0](3) == 13 and add(*[4]) == 14
total = 0
for i in range(100):
    total += add(i)
assert total == 5950


class Deco:
    def __init__(self, fn):
        self.fn = fn
        self.calls = 0

    def __call__(self, *a):
        self.calls += 1
        return self.fn(*a)


@Deco
def square(x):
    return x * x


assert square(3) == 9 and square(4) == 16 and square.calls == 2


class Plain:
    pass


try:
    Plain()()
    assert False
except TypeError as e:
    assert str(e) == "'Plain' object is not callable"
print("ok")
