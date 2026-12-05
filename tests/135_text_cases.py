def check(got, want):
    if got != want:
        raise AssertionError("got " + repr(got) + " want " + repr(want))

def error_of(fn, kind):
    try:
        fn()
    except kind:
        return True
    return False

# 108
x = 7
check(f"{ x }", "7")
check(f"{ {1: 2} }", "{1: 2}")
check(f"{  {x}  }|{ x !r}|{ x :>3}", "{7}|7|  7")
check(f"{ x = }", " x = 7")
check(f"{	x}", "7")

# 110
class P:
    def __init__(self):
        self.seen = []
    def __str__(self):
        return "S"
    def __format__(self, spec):
        self.seen.append(spec)
        return "F[" + spec + "]"

p = P()
check(f"{p}|{p:abc}|{p:>{x}}", "F[]|F[abc]|F[>7]")
check(format(p), "F[]")
check(format(p, "q"), "F[q]")
check("{}|{:zz}".format(p, p) + "|{0}".format(p), "F[]|F[zz]|F[]")
check(f"{p!s}|{p!s:>3}", "S|  S")
check(str(p), "S")
check(p.seen, ["", "abc", ">7", "", "q", "", "zz", ""])

class Base(P):
    pass
check(f"{Base():k}", "F[k]")

class Plain:
    def __str__(self):
        return "plain"
check(f"{Plain()}|{format(Plain())}", "plain|plain")
check(error_of(lambda: f"{Plain():abc}", TypeError), True)
check(error_of(lambda: format(Plain(), ">5"), TypeError), True)

class Bad:
    def __format__(self, spec):
        return 5
check(error_of(lambda: f"{Bad()}", TypeError), True)

class Boom:
    def __format__(self, spec):
        raise KeyError("fmt")
check(error_of(lambda: f"a{Boom()}b", KeyError), True)
check(error_of(lambda: "{}".format(Boom()), KeyError), True)

# 111
xs = [1]
check(xs.append(2), None)
check(xs.append(3), None)
check([xs.append(i) for i in range(2)], [None, None])
check(xs, [1, 2, 3, 0, 1])

# 113: NUL in a substring test
check(("\0" in "a", "\0" in "a\0", "a\0b" in "xa\0by", "a\0c" in "xa\0by", "" in "", "ab" in "a"), (False, True, True, False, True, False))

# 113: replace with an empty old string
check("a".replace("", "-"), "-a-")
check("abc".replace("", "-"), "-a-b-c-")
check("".replace("", "-"), "-")
check("abc".replace("", ""), "abc")
check("abc".replace("", "-", 2), "-a-bc")
check("abc".replace("", "-", 0), "abc")
check("abc".replace("", "-", 99), "-a-b-c-")
check("héllo".replace("", "."), ".h.é.l.l.o.")

# 113: split and rsplit
texts = ["", " ", "a", "  a  b c  ", "a,b,,c,", ",a", "a--b--c", "---", "\ta\nb "]
def expected_pairs():
    out = []
    for t in texts:
        for n in [-1, 0, 1, 2, 5]:
            out.append(t.split(None, n))
            out.append(t.rsplit(None, n))
            for sep in [",", "--", " "]:
                out.append(t.split(sep, n))
                out.append(t.rsplit(sep, n))
    return out
joined = "".join(["/".join(["<" + p + ">" for p in parts]) + ";" for parts in expected_pairs()])
total = 0
for ch in joined:
    total = (total * 31 + ord(ch)) % 1000003
check((len(joined), total), (2637, 993275))
check("a b c".split(maxsplit=1), ["a", "b c"])
check("a,b,c".split(",", maxsplit=1), ["a", "b,c"])
check("a,b,c".split(sep=",", maxsplit=1), ["a", "b,c"])
check("a,b,c".rsplit(maxsplit=1, sep=","), ["a,b", "c"])
check(" a b ".rsplit(), ["a", "b"])
check("a b".split(None), ["a", "b"])
check(error_of(lambda: "a".split(1), TypeError), True)
check(error_of(lambda: "a".split(",", "x"), TypeError), True)
check(error_of(lambda: "a".split(",", wrong=1), TypeError), True)
check(error_of(lambda: "a".split(",", sep=","), TypeError), True)
check(error_of(lambda: "a".rsplit(""), ValueError), True)

# 113: repr escapes
check(repr(["a\0b"]), "['a\\x00b']")
check(repr("a\nb\tc\rd\\e"), "'a\\nb\\tc\\rd\\\\e'")
check(repr("it's"), '"it\'s"')
check(repr('say "x"'), "'say \"x\"'")
check(repr("both ' \""), "'both \\' \"'")
check(repr("\x01\x1f\x7f é"), "'\\x01\\x1f\\x7f é'")
check(str({"k\n": ["v'"]}), "{'k\\n': [\"v'\"]}")
check(f"{'a'+chr(10)!r}", "'a\\n'")
print("ok")
