# A name first assigned inside a block (except, with, try/finally, else, if, for, while) is a local of the
# whole function: the register it took must not be handed to a temporary after the block ends.
def pair():
    return [10, 20]

def mk(n):
    return str(n) + "!"

def except_import():
    try:
        raise ValueError("x")
    except ValueError as e:
        msg = str(e)
    import math as mm
    return msg, mm.floor(2.5)

def except_temp():
    try:
        raise ValueError("x")
    except ValueError as e:
        msg = str(e)
    z = pair()
    y = mk(5)
    return msg, z, y

def except_two_clauses():
    try:
        raise KeyError("k")
    except ValueError as e:
        a = "v"
    except KeyError as e:
        a = "k"
        b = "kb"
    z = pair()
    return a, b, z

class M:
    def __enter__(self):
        return self
    def __exit__(self, a, b, c):
        return False

def with_local():
    with M() as m:
        s = "s"
    z = pair()
    return s, z, m is not None

def with_local_two():
    with M():
        s = "s"
        t = mk(1)
    z = pair()
    return s, t, z

def try_finally():
    try:
        t = "t"
    finally:
        u = "u"
    z = pair()
    return t, u, z

def try_else():
    try:
        pass
    except ValueError:
        pass
    else:
        u = "u"
    z = pair()
    return u, z

def if_else():
    if False:
        pass
    else:
        v = "v"
    z = pair()
    return v, z

def for_loop():
    for i in range(2):
        q = "q" + str(i)
    for x in [1, 2]:
        r = mk(x)
    z = pair()
    return q, r, z

def while_loop():
    n = 0
    while n < 2:
        n += 1
        w = mk(n)
    z = pair()
    return w, z

def nested():
    for k in range(1):
        if k == 0:
            try:
                1 / 0
            except ZeroDivisionError as ex:
                n = "n"
                with M():
                    p = "p"
    z = pair()
    import math as mm
    return n, p, z, mm.floor(2.5)

def in_loop():
    out = []
    for i in range(3):
        try:
            if i == 1:
                raise ValueError("e" + str(i))
            r = "ok"
        except ValueError as e:
            r = str(e)
        z = pair()
        out.append((r, z[0]))
    return out

r = except_import()
assert (r[0], r[1]) == ("x", 2)
r = except_temp()
assert (r[0], r[1], r[2]) == ("x", [10, 20], "5!")
r = except_two_clauses()
assert (r[0], r[1], r[2]) == ("k", "kb", [10, 20])
r = with_local()
assert (r[0], r[1], r[2]) == ("s", [10, 20], True)
r = with_local_two()
assert (r[0], r[1], r[2]) == ("s", "1!", [10, 20])
r = try_finally()
assert (r[0], r[1], r[2]) == ("t", "u", [10, 20])
r = try_else()
assert (r[0], r[1]) == ("u", [10, 20])
r = if_else()
assert (r[0], r[1]) == ("v", [10, 20])
r = for_loop()
assert (r[0], r[1], r[2]) == ("q1", "2!", [10, 20])
r = while_loop()
assert (r[0], r[1]) == ("2!", [10, 20])
r = nested()
assert (r[0], r[1], r[2], r[3]) == ("n", "p", [10, 20], 2)
assert in_loop() == [("ok", 10), ("e1", 10), ("ok", 10)]

print("ok")
