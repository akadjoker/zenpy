# `with (a as x, b as y):`, a target of `as` that is no plain name, and `@x.deleter`. Expected values from CPython.
from contextlib import contextmanager

log = []


@contextmanager
def opened(value):
    log.append(("in", value))
    yield value
    log.append(("out", value))


with (opened(1) as a, opened(2) as b):
    assert (a, b) == (1, 2)
with (
    opened(3) as a,
    opened(4),
    opened(5) as c,
):
    assert (a, b, c) == (3, 2, 5)
assert log == [("in", 1), ("in", 2), ("out", 2), ("out", 1), ("in", 3), ("in", 4), ("in", 5), ("out", 5), ("out", 4), ("out", 3)]
with (opened(6)):
    pass
with (opened(7)) as d:
    assert d == 7


class Holder:
    def __init__(self):
        self.items = {}
        self.current = None

    def work(self):
        with opened(8) as self.current, opened((9, (10, 11))) as (x, (y, z)):
            assert self.current == 8 and (x, y, z) == (9, 10, 11)
            with (opened("k") as self.items["k"], opened([12, 13]) as [m, n]):
                return (self.items["k"], m + n, x, y, z)


h = Holder()
assert h.work() == ("k", 25, 9, 10, 11) and h.current == 8
with opened((1, 2)) as (a, b), opened(3) as h.current:
    assert (a, b, h.current) == (1, 2, 3)


class Temperature:
    def __init__(self, value):
        self._value = value

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        self._value = value

    @value.deleter
    def value(self):
        log.append("deleted " + str(self._value))
        self._value = None

    @property
    def fixed(self):
        return 1


class Colder(Temperature):
    pass


t = Temperature(5)
t.value = 6
del t.value
assert t.value is None and log[-1] == "deleted 6"
t = Colder(7)
delattr(t, "value")
assert t.value is None and log[-1] == "deleted 7"
try:
    del t.fixed
    assert False
except AttributeError as e:
    assert str(e) == "property 'fixed' of 'Colder' object has no deleter"
try:
    del t.nothing
    assert False
except AttributeError as e:
    assert str(e) == "'Colder' object has no attribute 'nothing'"


class Refuses:
    @property
    def x(self):
        return 1

    @x.deleter
    def x(self):
        raise ValueError("no")


try:
    del Refuses().x
    assert False
except ValueError as e:
    assert str(e) == "no"
print("ok")
