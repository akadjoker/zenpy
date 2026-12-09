# nonlocal augmented assignment (was a compile error) and `_` in for-unpack
def f():
    c = 0
    s = "a"
    def g(k):
        nonlocal c, s
        c += k
        c *= 2
        c -= 1
        c <<= 1
        c |= 1
        s += "b"
        return c
    def peek():
        return c, s
    return g, peek
g, peek = f()
assert g(1) == 3 and g(2) == 19
c, s = peek()
assert c == 19 and s == "abb"
def outer():
    total = 0
    def mid():
        def inner():
            nonlocal total
            total += 10
        inner(); inner()
        return total
    return mid()
assert outer() == 20
acc = []
for a, _ in [(1, 2), (3, 4)]:
    acc.append(a)
for _, b in [(1, 2)]:
    acc.append(b)
assert acc == [1, 3, 2]
assert [x for x, _ in [(5, 6)]] == [5]
print("ok")
