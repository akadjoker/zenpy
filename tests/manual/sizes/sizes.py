# J48: bytes per object, zen only (collect() and mem_used() are zen builtins). 100 000 of each are kept alive in a
# list; the 16 bytes of the list's own slot are taken off. Run: build-release/bin/zen tests/manual/sizes/sizes.py
N = 100000


class Three:
    def __init__(self, a, b, c):
        self.a = a
        self.b = b
        self.c = c


def three_appends(i):
    xs = []
    xs.append(i)
    xs.append(i + 1)
    xs.append(i + 2)
    return xs


def dict_of(n, i):
    d = {}
    for k in range(n):
        d["k%d" % k] = i
    return d


def set_of(n, i):
    s = set()
    for k in range(n):
        s.add(i * 64 + k)
    return s


f = 1.5
CASES = [
    ("dict 1 key", lambda i: {"k": i}),
    ("dict 4 keys", lambda i: {"a": i, "b": i, "c": i, "d": i}),
    ("dict 8 keys", lambda i: dict_of(8, i)),
    ("dict 20 keys", lambda i: dict_of(20, i)),
    ("set 1", lambda i: {i}),
    ("set 8", lambda i: set_of(8, i)),
    ("list, 3 appends", three_appends),
    ("[f, f, f] literal", lambda i: [f, f, f]),
    ("instance, 3 fields", lambda i: Three(i, i, i)),
]


def measure(name, make):
    collect()
    m0 = mem_used()
    keep = [make(i) for i in range(N)]
    collect()
    m1 = mem_used()
    print("%-24s %6.0f B" % (name, (m1 - m0) / N - 16))
    return len(keep)


for name, make in CASES:
    measure(name, make)
