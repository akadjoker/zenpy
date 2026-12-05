# repr() takes __repr__, str() takes __str__ and falls back to __repr__ (bug 109)
class P:
    def __str__(self):
        return "STR"

    def __repr__(self):
        return "REPR"


class R:
    def __repr__(self):
        return "only-repr"


class S:
    def __str__(self):
        return "only-str"


class Sub(R):
    pass


class E(Exception):
    def __repr__(self):
        return "E!"


class V(ValueError):
    def __str__(self):
        return "V:" + super().__str__()

    def __repr__(self):
        return "r:" + super().__repr__()


p = P()
r = R()
assert str(p) == "STR"
assert repr(p) == "REPR"
assert f"{p}" == "STR"
assert f"{p!r}" == "REPR"
assert f"{p!s}" == "STR"
assert "{} {!r}".format(p, p) == "STR REPR"
assert "%s %r" % (p, p) == "STR REPR"
assert str([p]) == "[REPR]"
assert str({1: p}) == "{1: REPR}"
assert str({p}) == "{REPR}"
assert str([[p], r]) == "[[REPR], only-repr]"

assert str(r) == "only-repr"
assert repr(r) == "only-repr"
assert f"{r}" == "only-repr"
assert "%s %r" % (r, r) == "only-repr only-repr"
assert str(Sub()) == "only-repr"
assert str([Sub()]) == "[only-repr]"

assert str(S()) == "only-str"
assert f"{S()}" == "only-str"
assert repr(S()) != "only-str"

assert repr(E(1)) == "E!"
assert str(E(1)) == "1"
assert str([E(2)]) == "[E!]"
assert str(ValueError(r)) == "only-repr"
assert repr(ValueError(r)) == "ValueError(only-repr)"
assert str(ValueError(r, p)) == "(only-repr, REPR)"
assert str(V(2)) == "V:2"
assert repr(V(2)) == "r:V(2)"
assert ValueError(1).__str__() == "1"
assert ValueError(1).__repr__() == "ValueError(1)"
assert KeyError("a").__str__() == "'a'"


class Boom:
    def __repr__(self):
        raise ValueError("boom")


def raises(f):
    try:
        f()
    except ValueError as e:
        return str(e)
    except TypeError:
        return "TypeError"
    return "no error"


assert raises(lambda: repr(Boom())) == "boom"
assert raises(lambda: str(Boom())) == "boom"
assert raises(lambda: str([1, Boom(), Boom()])) == "boom"
assert raises(lambda: f"{Boom()!r}") == "boom"
assert raises(lambda: f"{Boom()}") == "boom"
assert raises(lambda: "%r" % (Boom(),)) == "boom"
assert raises(lambda: "{!r} {!r}".format(Boom(), Boom())) == "boom"
assert raises(lambda: repr(ValueError(Boom()))) == "boom"
assert raises(lambda: [1].index(Boom())) == "boom"


def show():
    print([Boom()])


# errors raised inside str.format and inside sort reach the handler
def missing():
    "{x}".format()


try:
    missing()
    assert False
except KeyError:
    pass


class NoOrder:
    def __lt__(self, other):
        raise ValueError("no order")


def bad_key(x):
    raise ValueError("bad key")


assert raises(lambda: [2, 1].sort(key=bad_key)) == "bad key"
assert raises(lambda: [NoOrder(), NoOrder()].sort()) == "no order"


assert raises(show) == "boom"


class BadStr:
    def __str__(self):
        return 5


class BadRepr:
    def __repr__(self):
        return None


assert raises(lambda: str(BadStr())) == "TypeError"
assert raises(lambda: repr(BadRepr())) == "TypeError"
assert raises(lambda: str([BadRepr()])) == "TypeError"


class Grow:
    def __repr__(self):
        if len(items) < 5:
            items.append(len(items))
        return "G" + str(len(items))


items = [1]
items.append(Grow())
assert str(items) == "[1, G3, 2]"

print(p, r, S(), [p, r])
print(p, r, sep="|")
print(E(3), V(4))
