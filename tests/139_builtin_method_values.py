# A builtin method read as a value (`f = xs.append`) is a bound method, as in CPython.
xs = []
f = xs.append
f(1)
f(2)
print(xs)

s = "a-b-c"
g = s.split
print(g("-"))
print(g("-", 1))
up = "abc".upper
print(up())

d = {"a": 1}
h = d.get
print(h("a"), h("z", 5), h("z"))
keys = d.keys
d["b"] = 2
print(sorted(keys()))

st = {1, 2}
add = st.add
add(3)
print(sorted(st))

def run(method, *args):
    return method(*args)

ys = [3, 1, 2]
print(run(ys.index, 2))
ys.sort()
print(ys)
srt = ys.sort
ys.append(0)
srt()
print(ys)
print(run(ys.pop))
print(run(ys.pop, 0))
print(ys)

methods = [xs.append, ys.append]
for m in methods:
    m(9)
print(xs, ys)

def make_adder(lst):
    return lst.append

adders = [make_adder([]) for i in range(3)]
for i, a in enumerate(adders):
    a(i)
    a(i * 10)

words = ["b", "a"]
print(list(map(str.upper, words)) if False else [w.upper() for w in words])

class Box:
    def __init__(self):
        self.items = []
    def feed(self):
        return self.items.append

b = Box()
b.feed()(4)
b.feed()(5)
print(b.items)

for bad in (xs, "s", d, st):
    try:
        bad.not_a_method
    except AttributeError as e:
        print("AttributeError")

junk = []
for i in range(3000):
    junk.append([str(i)] * 3)
print(len(xs), xs[-1], len(junk))
