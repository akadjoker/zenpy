# What a generator returns is the value of the StopIteration that next(), send() and throw() raise.
def stop(f, *args):
    try:
        f(*args)
    except StopIteration as e:
        return e.value, e.args, str(e)


def gen(result):
    got = yield 1
    while got is not None:
        try:
            got = yield got
        except KeyError:
            return "thrown"
    return result


g = gen([5])
assert next(g) == 1 and g.send("a") == "a"
assert stop(next, g) == ([5], ([5],), "[5]") and stop(next, g) == (None, (), "") == stop(g.send, None)
g = gen(7)
next(g)
assert stop(g.send, None) == (7, (7,), "7") and stop(g.send, None) == (None, (), "")
g = gen(7)
next(g)
g.send(2)
assert stop(g.throw, KeyError("k")) == ("thrown", ("thrown",), "thrown")
g = gen(None)
next(g)
assert stop(next, g) == (None, (), "")
g = gen((1, 2))
next(g)
assert stop(g.__next__) == ((1, 2), ((1, 2),), "(1, 2)")
assert stop(next, iter([])) == (None, (), "") and next(g, "end") == "end"
assert StopIteration(3, 4).value == 3 and StopIteration().value is None
assert repr(StopIteration()) == "StopIteration()"


class Count:
    def __iter__(self):
        return self

    def __next__(self):
        raise StopIteration("over")


assert stop(next, Count()) == ("over", ("over",), "over") and list(Count()) == []
try:
    next(Count())
except StopIteration as e:
    assert e.value == "over" and next(Count(), 5) == 5
try:
    assert False
except AssertionError as e:
    assert e.args == () and str(e) == ""
try:
    [].pop()
except IndexError as e:
    assert e.args == ("pop from empty list",)


def outer():
    result = yield from gen("inner")
    yield result


o = outer()
assert next(o) == 1 and next(o) == "inner"
print("ok")
