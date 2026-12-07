# repr() of a list nested past the limit printed [...] as if it were a cycle; now RecursionError (zen stops at
# 1000 levels, CPython 3.12 goes further: the .out is zen's).
y = []
for i in range(5000):
    y = [y]
for f in (repr, str):
    try:
        print(len(f(y)))
    except RecursionError:
        print("RecursionError")
try:
    print(len(f"{y}"))
except RecursionError:
    print("fstring")
d = {}
for i in range(5000):
    d = {"k": d}
try:
    print(len(str(d)))
except RecursionError:
    print("dict")
x = []
for i in range(900):
    x = [x]
print(len(repr(x)))
c = [1]
c.append(c)
print(c)
