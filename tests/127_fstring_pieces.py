EXPECTED = [
    ' x 5 txt a5b 55 {} {5}',
    '-1|0|9223372036854775807|-9223372036854775808',
    '1.5|2.0|-0.0|1e+100|True|False|None',
    "[1, 'a']|{1: 'b'}|3",
    "P-str|P-str|5|'txt'|txt|5",
    "005|   txt|   'txt'|5   |1.500",
    '      5|txt    |   5.00',
    "n=5|s='txt'|s = 'txt'|n=005|txt",
    '5|txt|[0, 1, 4, 9]|3',
    '6-6|6',
    'a5btxt t5\ntxtt',
    '5\t|txt\n|\\',
    '1z1z1z1z',
    '1z1z1z1z1',
    '011z213z415z617z819zA1BzC1DzE1FzG1HzI1JzK1LzM1Nz',
    '11111111z1z1z1z1z111111111',
    '<0:0:0:0:0>,<1:1:1:1:1>,<2:2:2:2:2>',
    'a/b/c',
    "['make a', 'str a', 'make b', 'str b', 'make c', 'str c']",
    '[1]g[1, 2]',
    "9|q|'q'|1.5|[9] 3 4",
    "['a1', 'mid', 'bNoneNonec']",
    '<k>k',
    '2457965',
]
seen = []


def check(*values):
    line = " ".join([str(v) for v in values])
    want = EXPECTED[len(seen)]
    assert line == want, "line " + str(len(seen)) + ": " + line + " != " + want
    seen.append(line)


class P:
    def __str__(self):
        return "P-str"

class Plain:
    def __init__(self):
        self.v = 1


def basics():
    n = 5
    s = "txt"
    check(f"", f"x", f"{n}", f"{s}", f"a{n}b", f"{n}{n}", f"{{}}", f"{{{n}}}")
    check(f"{-1}|{0}|{9223372036854775807}|{-9223372036854775807 - 1}")
    check(f"{1.5}|{2.0}|{-0.0}|{1e100}|{True}|{False}|{None}")
    check(f"{[1, 'a']}|{dict([(1, 'b')])}|{(2, 3)[1]}")
    check(f"{P()}|{P()!s}|{n!r}|{s!r}|{s!s}|{n!s}")
    check(f"{n:03d}|{s:>6}|{s!r:>8}|{n!s:<4}|{1.5:.3f}")
    w = 7
    check(f"{n:>{w}}|{s:{'<'}{w}}|{n:{w}.{2}f}")
    check(f"{n=}|{s=}|{s = }|{n=:03}|{s!s}")
    check(f"{n if n > 3 else s}|{s or n}|{[i * i for i in range(4)]}|{len(s)}")
    check(f"{(y := n + 1)}-{y}|{y}")
    check("a" f"{n}" "b" f"{s}", f"""t{n}
{s}t""")
    check(f"{n}\t|{s}\n|\\")


def many():
    a, b = 1, "z"
    check(f"{a}{b}{a}{b}{a}{b}{a}{b}")
    check(f"{a}{b}{a}{b}{a}{b}{a}{b}{a}")
    check(f"0{a}1{b}2{a}3{b}4{a}5{b}6{a}7{b}8{a}9{b}A{a}B{b}C{a}D{b}E{a}F{b}G{a}H{b}I{a}J{b}K{a}L{b}M{a}N{b}")
    check(f"{a}{a}{a}{a}{a}{a}{a}{f'{a}{b}{a}{b}{a}{b}{a}{b}{a}{b}'}{a}{a}{a}{a}{a}{a}{a}{a}{a}")
    parts = [f"<{i}:{i}:{i}:{i}:{i}>" for i in range(3)]
    check(",".join(parts))


log = []


class Order:
    def __init__(self, name):
        self.name = name

    def __str__(self):
        log.append("str " + self.name)
        return self.name


def make(name):
    log.append("make " + name)
    return Order(name)


def grow(x):
    x.append(2)
    return "g"


def order():
    check(f"{make('a')}/{make('b')}/{make('c')}")
    check(log)
    xs = [1]
    check(f"{xs}{grow(xs)}{xs}")


def shadow():
    str = 3
    repr = 4
    n = 9
    check(f"{n}|{'q'}|{'q'!r}|{1.5}|{[n]}", str, repr)


def gen():
    got = yield f"a{1}"
    yield f"b{got}{(yield 'mid')}c"


def generators():
    out = []
    for piece in gen():
        out.append(piece)
    check(out)


def self_assign():
    x = "k"
    x = f"<{x}>{x}"
    x = f"{x}"
    check(x)


def pressure():
    total = 0
    for i in range(200000):
        total += len(f"{i}:{i * i % 97}:abc")
    check(total)


basics()
many()
order()
shadow()
generators()
self_assign()
pressure()
assert len(seen) == len(EXPECTED)
print("ok", len(seen))
