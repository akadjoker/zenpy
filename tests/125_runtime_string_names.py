EXPECTED = [
    "True 10",
    "11 none False",
    "20 20",
    "70 70",
    "80 True",
    "90",
    "5 False",
    "rr ss",
    "hello",
    "2",
    "1 0",
    "40 1 hello",
    "41 50 40",
    "19900",
    "a b c d",
    "2 5",
    "['a', 'b', 'c']",
    "True True",
    "True True True True",
    "True True qr",
    "xz x",
    "1234! 1234",
    "55. 55",
]
seen = []


def check(*values):
    line = " ".join([str(v) for v in values])
    want = EXPECTED[len(seen)]
    assert line == want, "line " + str(len(seen)) + ": " + line + " != " + want
    seen.append(line)


class Box:
    def __init__(self):
        self.x = 1
        self.f2 = 0

    def hello(self):
        return "hello"


class Child(Box):
    pass


def num(n):
    return "f" + str(n)


def fields():
    o = Box()
    # "f1", "g7", "h8", "k9" and "q" are never written as names: they only exist at run time
    setattr(o, num(1), 10)
    check(hasattr(o, num(1)), getattr(o, num(1)))
    setattr(o, num(1), 11)
    check(getattr(o, num(1)), getattr(o, num(3), "none"), hasattr(o, num(3)))
    setattr(o, num(2), 20)
    check(o.f2, getattr(o, num(2)))
    setattr(o, f"g{7}", 70)
    check(getattr(o, f"g{7}"), getattr(o, "g" + str(7)))
    setattr(o, "h%d" % 8, 80)
    check(getattr(o, "h%s" % 8), hasattr(o, "h{}".format(8)))
    setattr(o, "k{}".format(9), 90)
    check(getattr(o, "k" + str(9)))
    setattr(o, "pq"[1], 5)
    check(getattr(o, "pq"[1]), hasattr(o, "pq"[0]))
    for c in "rs":
        setattr(o, c, c + c)
    check(getattr(o, "rs"[0]), getattr(o, "rs"[1]))
    check(getattr(o, "hel" + "lo".upper().lower())())
    setattr(o, "x"[0], 2)
    check(o.x)
    p = Box()
    check(p.x, p.f2)


def inherited():
    c = Child()
    setattr(c, num(4), 40)
    check(getattr(c, num(4)), c.x, getattr(c, "hello,".split(",")[0])())
    d = Child()
    setattr(d, num(5), 50)
    setattr(d, num(4), 41)
    check(getattr(d, num(4)), getattr(d, num(5)), getattr(c, num(4)))


def many():
    o = Box()
    for i in range(200):
        setattr(o, "n" + str(i), i)
    total = 0
    for i in range(200):
        total += getattr(o, f"n{i}")
    check(total)


def values():
    d = {"7": "a", "x": "b", "12.5": "c", "True": "d"}
    check(d[str(7)], d["yx"[1]], d[str(12.5)], d[f"{True}"])
    d[str(8)] = 1
    d["8"] += 1
    check(d["8"], len(d))
    s = set(["a", "b"])
    s.add("ab"[0])
    for c in "abc":
        s.add(c)
    check(sorted(s))
    check("pq"[1] is "q", "x,y".split(",")[1] is "y")
    check(str(100) == "100", repr(5) == "5", "abc"[1] == "b", "%d" % 3 == "3")
    check(str(7) in d, "q" in "pq", "pq"[1] + "r")
    w = "xy"[0]
    w += "z"
    check(w, "xy"[0])
    n = str(1234)
    m = n
    n += "!"
    check(n, m)
    e = ""
    e += str(55)
    e += "."
    check(e, str(55))


fields()
inherited()
many()
values()
assert len(seen) == len(EXPECTED)
print("ok", len(seen))
