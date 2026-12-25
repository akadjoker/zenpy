# nonlocal with every statement that binds a name, and a local read before it has a value
def outer():
    a = 0
    log = []

    def by_for():
        nonlocal a
        for a in [1, 2]:
            pass

    def by_tuple():
        nonlocal a
        for a, b in [(3, 4)]:
            log.append(b)

    def by_except():
        nonlocal a
        try:
            raise ValueError("in a")
        except ValueError as a:
            log.append(str(a))
            log.append(str(peek()))

    def peek():
        return a

    def by_def():
        nonlocal a

        def a():
            return "called"

    def by_import():
        nonlocal a
        import math as a

    def by_from():
        nonlocal a
        from math import floor as a

    def by_class():
        nonlocal a

        class a:
            z = 5

    def by_del():
        nonlocal a
        del a

    by_for()
    log.append(a)
    by_tuple()
    log.append(a)
    by_except()
    try:
        log.append(a)
    except NameError as e:
        log.append(type(e).__name__)
    by_def()
    log.append(a())
    by_import()
    log.append(a.floor(2.5))
    by_from()
    log.append(a(3.5))
    by_class()
    log.append(a.z)
    by_del()
    try:
        log.append(a)
    except NameError as e:
        log.append(type(e).__name__)
    return log


print(outer())


def attempt(f, *args):
    try:
        return f(*args)
    except UnboundLocalError as e:
        return str(e)


def if_only(c):
    if c:
        x = 1
    return x


def both(c):
    if c:
        x = 1
    else:
        x = 2
    return x


def one_leaves(c):
    if c:
        x = 1
    elif c is None:
        return "none"
    else:
        raise KeyError("k")
    return x


def after_for(xs):
    for x in xs:
        last = x
    return x, last


def after_try(c):
    try:
        if c:
            raise ValueError
        x = "ok"
    except ValueError:
        y = "bad"
    return x


def try_returns(c):
    try:
        x = 10 // c
    except ZeroDivisionError:
        return "zero"
    finally:
        done = True
    return x, done


def forever(n):
    while True:
        n += 1
        got = n
        if n > 3:
            break
    return got


def while_some(n):
    while n > 0:
        got = n
        n -= 1
    return got


def second_round(xs):
    out = []
    for x in xs:
        if x > 1:
            out.append(prev)
        prev = x
    return out


def deleted(c):
    x = 1
    if c:
        del x
    return x


def straight():
    print(later)
    later = 1


def by_match(v):
    match v:
        case 1:
            r = "one"
        case [r]:
            pass
    return r


def in_text(c):
    if c:
        word = "w"
    return f"<{word}>"


def closure(c):
    if c:
        v = 3

    def inner():
        return v
    return inner


def add(c):
    if c:
        n = 1
    n += 1
    return n


def generator(c, **kw):
    if c:
        g = 1
    yield kw
    yield g


print(attempt(if_only, True), attempt(if_only, False))
print(both(True), both(False), one_leaves(True), one_leaves(None))
print(attempt(after_for, [1, 2]), attempt(after_for, []))
print(attempt(after_try, False), attempt(after_try, True))
print(try_returns(2), try_returns(0), forever(1))
print(attempt(while_some, 2), attempt(while_some, 0))
print(attempt(second_round, [1, 2, 3]), attempt(second_round, [2]))
print(attempt(deleted, False), attempt(deleted, True))
print(attempt(straight), attempt(by_match, 1), attempt(by_match, [2]), attempt(by_match, 3))
print(attempt(in_text, True), attempt(in_text, False))
print(attempt(add, True), attempt(add, False))
print(closure(True)())
try:
    closure(False)()
except NameError as e:
    print(e)
print(list(generator(True, k=1)))
g = generator(False)
print(next(g), attempt(next, g))

later = "global"
j = "the global"


def names_of_comprehensions():
    def reads():
        return j
    xs = [j for j in range(3)]
    ys = {j: later for j in xs if j}
    return xs, ys, reads()


print(names_of_comprehensions())


def lambdas(c):
    if c:
        k = lambda x, y=1: x + y
    else:
        k = lambda x: x
    total = 0
    for i in range(3):
        total += k(i)
    s = sorted([3, 1], key=lambda later: -later)
    return total, s


print(lambdas(True), lambdas(False))
