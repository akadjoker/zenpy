def check(got, want):
    if got != want or type(got) != type(want):
        raise AssertionError("got " + repr(got) + " want " + repr(want))

def item(n):
    return "item" + str(n) + ";"

check(item(7), "item7;")

def middle(a, b):
    return a + ":" + b

check(middle("k", "v"), "k:v")
check(middle("", ""), ":")

def four(a, b):
    return "<" + a + "|" + b + ">"

check(four("x", "y"), "<x|y>")

def long_chain(a, b, c):
    return "1" + a + "2" + b + "3" + c + "4" + a + "5" + b + "6" + c + "7"

check(long_chain("a", "bb", ""), "1a2bb34a5bb67")

def same_operand(x):
    return x + ":" + x + ":" + x

check(same_operand("ab"), "ab:ab:ab")

def into_operand(x, y):
    x = y + ":" + x
    y = "<" + y + ">" + x + y
    return [x, y]

check(into_operand("a", "b"), ["b:a", "<b>b:ab"])

def reads_target(s):
    s = "[" + s + "]" + s
    s = s + "," + s
    return s

check(reads_target("q"), "[q]q,[q]q")

def next_statement(x, y):
    s = x + "a" + y
    s = s + "b"
    t = s + "c" + s
    u = t + "d"
    s = y + "." + x
    s = s + "," + s
    return [s, t, u]

check(next_statement("1", "2"), ["2.1,2.1", "1a2bc1a2b", "1a2bc1a2bd"])

def accumulate(n):
    s = ""
    for i in range(n):
        s = s + "ab" + "c"
    return s

check(len(accumulate(200000)), 600000)
check(accumulate(3), "abcabcabc")

def augmented(x):
    s = ">"
    s += "a" + x + "b"
    s += x + "." + x
    return s

check(augmented("Z"), ">aZbZ.Z")

total = ""
def to_global(x):
    global total
    total = total + "," + x
    total += "<" + x + ">"
    return total

to_global("1")
check(to_global("2"), ",1<1>,2<2>")

def joins(x, flag):
    a = "a" + (x or "none") + ";"
    b = (x if flag else "n" + x) + "!" + x
    c = "c" + (x and "yes") + "d" + (x or "no") + "e"
    d = (flag and "t" + x) + "." + "f"
    return [a, b, c, d]

check(joins("v", True), ["av;", "v!v", "cyesdve", "tv.f"])
check(joins("", True), ["anone;", "!", "cdnoe", "t.f"])

def branch(x, flag):
    return ("p" + x + "q" if flag else x + "r") + "s" + x

check(branch("-", True), "p-qs-")
check(branch("-", False), "-rs-")

def in_condition(x):
    n = 0
    s = ""
    while "<" + s + ">" != "<" + x + x + x + ">":
        s += x
        n += 1
    return n

check(in_condition("k"), 3)

def nested(x):
    return "(" + item(x) + "," + ("[" + x.upper() + "]") + ")"

check(nested("w"), "(itemw;,[W])")

def with_lambda(p):
    suffix = "!"
    add = lambda v: "<" + v + suffix
    return "{" + add(p) + "}" + (lambda: suffix + p + "?")()

check(with_lambda("m"), "{<m!}!m?")

def closure_target():
    s = "s"
    def get():
        return s
    s = s + "." + get()
    t = get() + "/" + s
    return t

check(closure_target(), "s.s/s.s")

class Fields:
    def __init__(self):
        self.s = ""
        self.name = "n"

    def push(self, x):
        self.s = self.s + "+" + x
        self.s += "(" + self.name + ")"
        return "obj " + self.name + "=" + self.s

f = Fields()
f.push("a")
check(f.push("b"), "obj n=+a(n)+b(n)")

class Tag:
    def __init__(self, t):
        self.t = t
    def __add__(self, o):
        return Tag(self.t + "." + str(o))
    def __radd__(self, o):
        return Tag(str(o) + "^" + self.t)

def use_tag(a, b):
    return ("L" + a + "R" + b).t

check(use_tag(Tag("g"), "z"), "L^g.R.z")
check(use_tag("m", Tag("g")), "LmR^g")

def tail_tag(t):
    return (t + "a" + "b").t

check(tail_tag(Tag("r")), "r.a.b")

def lists(a, b):
    return a + [0] + b

check(lists([1], [2]), [1, 0, 2])

def numbers(a, b):
    return a + 1 + b

check(numbers(2, 3), 6)

parts = []
for i in range(30000):
    parts.append("item" + str(i % 1000) + ";" + str(i))
check(len("".join(parts)), 375590)
check(parts[12345], "item345;12345")
check(parts[29999], "item999;29999")

print("ok")
