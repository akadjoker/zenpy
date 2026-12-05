# What must keep compiling once a statement has to end its line (bugs.md 71) and `=` is a
# statement, not a value (bugs.md 84).
x = y = 0
print(x, y)


def chain_local():
    a = b = 3
    a = b = a + 1
    print(a, b)


chain_local()

g = 0


def chain_global():
    global g
    h = g = 5
    return h


print(chain_global(), g)


def chain_upvalue():
    u = 1

    def k():
        nonlocal u
        v = u = 9
        u += 1
        return v

    print(k(), u)


chain_upvalue()


class Box:
    pass


a = Box()
b = Box()
a.n = b.n = 4
print(a.n, b.n)
m = a.n = 6
print(m, a.n, b.n)
a.n += 2
print(a.n)

items = [0, 0]
items[0] = items[1] = 7
m = items[0] = 8
items[1] += 3
print(items[0], items[1], m)


class Pair:
    def __init__(self):
        self.a = self.b = 2
        self.c = d = 3
        self.a += d
        self.l = [1]
        self.l[0] = e = self.c = 10
        self.l[0] += 1
        print(self.a, self.b, self.c, self.l[0], d, e)

    def again(self, other):
        r = self.a = other.a = 12
        print(r, self.a, other.a)


Pair().again(Pair())

p, q = pair = [1, 2]
print(p, q, pair[1])
p, q = q, p
[p, q] = [q, p]
print(p, q)

n: int = 5
print(n)

x = 1; y = 2;
print(x + y); print(x)

if x: print("one"); print("two")
else: print("three")
for i in [1]: print(i)
if not x:
    pass
else: print("else")


class Empty: pass


class Doc:
    "doc"


class OneLine: "doc"


class Fields:
    pass
    size = 1

    def get(self): return self.size


print(Fields().get())

try: print("try")
except ValueError: pass
else: print("no error")
finally: print("finally")


def twice(f): return f


@twice

# a comment between the decorator and the function
def one(): return 1


print(one())

squares = [w := 3, w + 1]
if (z := 5) > 4: print(z, w, squares[1])
while (k := 0): pass
print(k)


def walrus():
    if (v := 10) > 5:
        return v


print(walrus())

total = 1 \
    + 2
total = (total +
         2)  # comment
total -= 1; total *= 3; total //= 2
print(total)
print(f"{total} {total=} {total!r:>4}")
print(total);
if total:
    total += 1

    # trailing comment
print(total)
