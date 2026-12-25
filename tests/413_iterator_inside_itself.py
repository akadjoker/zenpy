# An iterator stepped again from inside its own step, and a generator resumed while it waits for another one.
import gc


class Counter:
    """1, 2, 3, 4, 5; on item `at` it calls act(), holding nothing itself."""

    def __init__(self, at, act):
        self.n = 0
        self.at = at
        self.act = act

    def __iter__(self):
        return self

    def __next__(self):
        self.n += 1
        n = self.n
        if n == self.at:
            act = self.act
            self = None
            act()
            gc.collect()
            junk = [[i] * 9 for i in range(300)]
            gc.collect()
        if n > 5:
            raise StopIteration
        return n


class Tens:
    def __init__(self, at, act):
        self.at = at
        self.act = act

    def __len__(self):
        return 5

    def __getitem__(self, i):
        if i == self.at:
            act, self.at = self.act, -1
            self = None
            act()
            gc.collect()
        if i > 6:
            raise IndexError(i)
        return i * 10


class Gives:
    def __init__(self, it):
        self.it = it

    def __iter__(self):
        it, self.it = self.it, None
        return it


outer = None


def drain():
    print(" in", [x for x in outer])


def one():
    print(" in", next(outer, "end"))


def drop():
    global outer
    drain()
    outer = None


def loop():
    for x in outer:
        yield x


def walk(name, act):
    global outer
    print(name, act.__name__)
    try:
        for x in outer:
            print(" ", x)
    except Exception as e:
        print(" ", type(e).__name__, e)
    outer = None


for act in (one, drain, drop):
    for at in (1, 2, 5):
        outer = map(lambda a: a, map(lambda a: a + 1, Counter(at, act)))
        walk("map map", act)
        outer = enumerate(Counter(at, act))
        walk("enumerate", act)
        outer = filter(None, enumerate(Counter(at, act)))
        walk("filter enumerate", act)
        outer = zip("abcdefghijk", Counter(at, act))
        walk("zip", act)
        outer = zip("abcdefghijk", range(9), Counter(at, act), [[i] for i in range(9)])
        walk("zip 4", act)
        outer = map(lambda *a: a, ["%d" % i for i in range(9)], Counter(at, act))
        walk("map 2", act)
        outer = iter(Counter(at, act))
        walk("iter", act)
        outer = Gives(map(lambda a: a, Counter(at, act)))
        outer = iter(outer)
        walk("given", act)
        outer = iter(Tens(at, act))
        walk("getitem", act)
        outer = zip(iter(Tens(at, act)), range(20))
        walk("zip getitem", act)
        outer = reversed(Tens(at, act))
        walk("reversed", act)
        outer = map(lambda a: a, reversed(Tens(at, act)))
        walk("map reversed", act)
    outer = zip("abcdefghijk", Counter(2, act))
    print(list(outer), list(zip("ab", Counter(3, act))))


def careful(i):
    if i == 2:
        raise ValueError(i)
    return i


class Bad:
    def __len__(self):
        return 4

    def __getitem__(self, i):
        return careful(i)


r = reversed(Bad())
print(next(r))
try:
    next(r)
except ValueError as e:
    print("ValueError", e)
print(list(r))


# a generator that waits for another one is running
def again(how):
    global outer

    def inner():
        yield 1
        try:
            print(" got", how())
        except ValueError as e:
            print(" ValueError", e)
        yield 2

    def middle():
        for x in inner():
            yield x

    def by_from():
        yield from inner()

    def by_next():
        it = inner()
        yield next(it)
        yield next(it)

    def by_list():
        yield list(inner())

    for made in (middle, by_from, by_next, by_list):
        outer = made()
        print(made.__name__, list(outer), list(outer))


def by_loop():
    for x in outer:
        return x


for how in (lambda: next(outer), lambda: list(outer), lambda: outer.send(None), lambda: outer.send(3), by_loop,
            lambda: outer.throw(KeyError(1)), lambda: outer.close(), lambda: list(zip(outer, "ab")), lambda: max(outer),
            lambda: 7 in outer, lambda: next(map(str, outer))):
    again(how)
outer = None
gc.collect()
