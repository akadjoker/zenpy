# A nested function that reads a variable the function around it has not given a value: NameError when it runs
import io


def run(f):
    try: print(f.__name__, "->", f())
    except NameError as e: print(f.__name__, type(e).__name__, e)
def c1():
    def g(): return x
    r = g()
    x = 1
    return r
def c2():
    def g(): return x
    if len("a") > 5: x = 1
    return g()
def c3():
    for i in []: pass
    def g(): return i
    return g()
def c4():
    if len("a") > 5: x = 1
    def g(): return x
    return g()
def c5():
    if len("a") > 5: x = 1
    return (lambda: x)()
def c6():
    try: x = int("z")
    except ValueError: pass
    return [x for _ in range(2)]
def c7():
    x = 1
    del x
    def g(): return x
    return g()
def c8():
    def g(): return x
    del_me = 1
    x = 2
    del x
    return g()
def c9():
    while False: y = 1
    def g():
        def h(): return y
        return h()
    return g()
def c10():
    def g(): return x + 1
    with io.StringIO() as f: pass
    try: r = g()
    except TypeError as e: return "TypeError"
    x = 1
def c11():
    try:
        raise ValueError("a")
    except ValueError as e:
        pass
    def g(): return e
    try: return g()
    except NameError: return "gone"
def c12():
    match 5:
        case 4 as x: pass
        case _: pass
    def g(): return x
    return g()
def c13():
    def g(): return fact(3)
    r = g()
    def fact(n): return n
    return r
def c14():
    if len("a") > 5: x = 1
    def g():
        nonlocal x
        x += 1
        return x
    return g()
def c15():
    def g():
        nonlocal x
        x = 5
    if len("a") > 5: x = 1
    try: return x
    except NameError as e: print(e)
    g(); return x
class K:
    def m(self):
        if len("a") > 5: x = 1
        def g(): return x
        return g()
def c16(): return K().m()
def c17():
    def g(): return f"{x}"
    if len("a") > 5: x = 1
    return g()
for f in (c1,c2,c3,c4,c5,c6,c7,c8,c9,c10,c11,c12,c13,c14,c15,c16,c17): run(f)


# What has a value stays as it was
def loop(xs):
    fs = []
    for x in xs:
        y = x * 2
        fs.append(lambda k=x: (k, y))
    return [f() for f in fs]


def branches(c):
    if c:
        v = 1
    else:
        v = 2

    def inner(n, w=v):
        v2 = n + v
        return v2, w, [v for v in range(2)], (lambda v: v)(7)
    return inner(5)


def even_odd(n):
    def even(k): return k == 0 or odd(k - 1)
    def odd(k): return k != 0 and even(k - 1)
    return even(n), odd(n)


def later():
    def show(): return f"{word!r} {word:>4}"
    word = "a"
    first = show()
    word = "b"
    return first, show()


def kept(c):
    def bump():
        nonlocal n
        n += 1
        return n
    try:
        bump()
    except NameError as e:
        print(e)
    n = 10
    if c:
        del n
    try:
        return bump(), n
    except NameError as e:
        return str(e)


print(loop([1, 2]), branches(True), branches(False), even_odd(5), later(), kept(False), kept(True))


def deleted_early(c):
    out = []
    for i in range(2):
        try:
            del v
        except UnboundLocalError as e:
            out.append(str(e))
        if c:
            v = i
    w = 1
    del w
    try:
        del w
    except NameError as e:
        out.append(str(e))
    return out


print(deleted_early(True), deleted_early(False))


def deleted_in_loop(xs):
    out = []
    y = 6
    for x in xs:
        try:
            out.append(y)
            del y
        except UnboundLocalError as e:
            out.append(str(e))
        whole = [x]
        out.append(whole)
        del whole
    try:
        out.append(y)
    except NameError as e:
        out.append(str(e))
    return out


print(deleted_in_loop([]), deleted_in_loop([1, 2]))
