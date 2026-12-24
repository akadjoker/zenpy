"""What `with` tells __exit__, a docstring,
and the attributes every class has."""
from enum import IntEnum

out = []


class Guard:
    """Ends some exceptions."""

    def __init__(self, *kinds):
        self.kinds = kinds

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        out.append((kind.__name__ if kind else None, str(value), trace is not None))
        return kind is not None and issubclass(kind, self.kinds)


with Guard(KeyError):
    raise KeyError("k")
with Guard(ValueError) as g:
    x = 1
try:
    with Guard(ValueError):
        {}["a"] if False else [][1]
except IndexError as e:
    out.append("passed on: " + str(e))


def found(items):
    for item in items:
        with Guard(ValueError):
            if item > 2:
                return item
            if item == 1:
                continue
            raise ValueError(item)
    return "none"


out.append((found([1, 2, 3]), found([1])))


def nested():
    with Guard(KeyError), Guard(ValueError):
        raise KeyError("inner")
    with Guard(KeyError):
        with Guard(ValueError):
            raise ValueError("v")
        return "after"


out.append(nested())


class Bad:
    def __enter__(self):
        return 1

    def __exit__(self, *info):
        raise RuntimeError("from exit")


try:
    with Bad():
        raise KeyError("lost")
except RuntimeError as e:
    out.append(str(e))


def gen():
    with Guard(ValueError):
        yield 1
        yield 2


it = gen()
next(it)
it.close()


class Base:
    "one line"


class Child(Base):
    pass


class Level(IntEnum):
    LOW = 1
    LAST = -1


out.append((Guard.__doc__, Base.__doc__, Child.__doc__, __doc__))
out.append([k.__name__ for k in Child.__mro__] + [Child.__bases__[0].__name__, Base.__bases__[0].__name__, Base.__qualname__])
row = [10, 20, 30]
row[Level.LOW] = 21
row[Level.LAST] = 31
out.append((row, row[Level.LOW], row[Level.LAST], "abc"[Level.LOW], range(5)[Level.LAST]))
for bad in (Guard(), Level.LOW):
    try:
        [][bad]
    except (TypeError, IndexError) as e:
        out.append(type(e).__name__ + ": " + str(e))
assert out == [
    ('KeyError', "'k'", True),
    (None, 'None', False),
    ('IndexError', 'list index out of range', True),
    'passed on: list index out of range',
    (None, 'None', False),
    ('ValueError', '2', True),
    (None, 'None', False),
    (None, 'None', False),
    (3, 'none'),
    ('KeyError', "'inner'", True),
    ('KeyError', "'inner'", True),
    ('ValueError', 'v', True),
    (None, 'None', False),
    'after',
    'from exit',
    ('GeneratorExit', '', True),
    ('Ends some exceptions.', 'one line', None, 'What `with` tells __exit__, a docstring,\nand the attributes every class has.'),
    ['Child', 'Base', 'object', 'Base', 'object', 'Base'],
    ([10, 21, 31], 21, 31, 'b', 4),
    'TypeError: list indices must be integers or slices, not Guard',
    'IndexError: list index out of range',
]
print("ok")
