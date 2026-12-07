# Lists nested past the comparison limit compared unequal without an error; now RecursionError, catchable everywhere
# (zen stops at 1000 levels, CPython 3.12 goes further: the .out is zen's).
a = []
b = []
for i in range(5000):
    a = [a]
    b = [b]
try:
    print(a == b)
except RecursionError:
    print("eq")
try:
    print(a != b)
except RecursionError:
    print("ne")
try:
    print(a in [b])
except RecursionError:
    print("in")
try:
    print([b].count(a))
except RecursionError:
    print("count")
try:
    print({1: a} == {1: b})
except RecursionError:
    print("dict eq")
try:
    if a == b:
        print("x")
except RecursionError:
    print("if")
c = [1]
c.append(c)
e = [1]
e.append(e)
print(c == c, a == a)
print("end")
