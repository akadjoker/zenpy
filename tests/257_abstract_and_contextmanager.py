# abc stops the instances of an unfinished class; contextlib.contextmanager; a generator that is thrown into and closed.
from abc import ABC, abstractmethod
from contextlib import contextmanager, closing, suppress, nullcontext


class Shape(ABC):
    @abstractmethod
    def area(self):
        pass

    @property
    @abstractmethod
    def name(self):
        pass

    def text(self):
        return self.name + " " + str(self.area())


class Half(Shape):
    def area(self):
        return 1


class Square(Half):
    def __init__(self, side):
        self.side = side

    def area(self):
        return super().area() * self.side ** 2

    @property
    def name(self):
        return "square"


def error(f, *args):
    try:
        f(*args)
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


assert Square(3).text() == "square 9"
assert error(Shape) == ("TypeError: Can't instantiate abstract class Shape without an implementation for abstract "
                        "methods 'area', 'name'")
assert error(Half) == "TypeError: Can't instantiate abstract class Half without an implementation for abstract method 'name'"

log = []


@contextmanager
def step(name):
    log.append("in " + name)
    try:
        yield name.upper()
    except KeyError as e:
        log.append("caught " + str(e))
    finally:
        log.append("out " + name)


with step("a") as got:
    log.append(got)
with step("b"):
    raise KeyError("k")
assert log == ["in a", "A", "out a", "in b", "caught 'k'", "out b"]
log.clear()
try:
    with step("c"):
        raise ValueError("v")
except ValueError as e:
    log.append(str(e))
assert log == ["in c", "out c", "v"]


@contextmanager
def plain():
    yield 1


def through():
    with plain() as x:
        return x + 1


assert through() == 2 and error(lambda: 1 / 0) == "ZeroDivisionError: division by zero"
try:
    with plain():
        raise IndexError("i")
except IndexError as e:
    assert str(e) == "i"


@contextmanager
def twice():
    yield 1
    yield 2


def run(cm):
    with cm:
        pass


assert error(run, twice()) == "RuntimeError: generator didn't stop"

log.clear()


@step("deco")
def add(a, b):
    log.append("add")
    return a + b


assert add(1, b=2) == 3 and add(2, 2) == 4 and log == ["in deco", "add", "out deco"] * 2

with suppress(KeyError, ZeroDivisionError):
    {}.pop("x")
with nullcontext(5) as five:
    assert five == 5


class Thing:
    open = True

    def close(self):
        self.open = False


with closing(Thing()) as thing:
    assert thing.open
assert not thing.open


# throw and close
def echo():
    got = "start"
    while True:
        try:
            got = yield got
        except ValueError as e:
            got = "error " + str(e)
        finally:
            log.append("f")


log.clear()
g = echo()
assert next(g) == "start" and g.send("x") == "x" and g.throw(ValueError("bad")) == "error bad" and next(g) is None
assert log == ["f", "f", "f"]
assert error(g.throw, KeyError("out")) == "KeyError: 'out'" and error(next, g) == "StopIteration: "

log.clear()


def rows():
    try:
        for i in range(10):
            yield i
    finally:
        log.append("closed")


r = rows()
assert next(r) == 0 and next(r) == 1
r.close()
r.close()
assert log == ["closed"] and list(r) == []


def stubborn():
    try:
        yield 1
    except GeneratorExit:
        yield 2


s = stubborn()
next(s)
assert error(s.close) == "RuntimeError: generator ignored GeneratorExit"
fresh = rows()
assert error(fresh.throw, ValueError("early")) == "ValueError: early" and list(fresh) == [] and log == ["closed"]
print("ok")
