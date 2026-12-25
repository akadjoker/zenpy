# From left to right: a name read before its new value in the same expression keeps the old one
def value(x):
    return x


def walrus(a, b, c):
    print((b := 1) + (b := 2), b)
    print((b := a + 1) * (b := b + 2) - b)
    print([b, (b := 5), b, (b := b * 2), b])
    print(b if (b := 0) else (b := 7) + b)
    print(b + (value(b := 4)) + b, (b := 3) < (b := 4) < (b := 5))
    print(b - sum([(b := q) for q in (1, 2)]), b)
    print({b: (b := 6), (b := 8): b}, (b, (b := 1), b))
    print(value(b) + (b := b + 5) + b, f"{b}{(b := 2)}{b}")
    xs = [10, 20, 30]
    print(xs[b] + xs[(b := 0)] + xs[b], xs[(b := 1)] - b)
    b += (b := 10) + b
    print(b, b * 2 + (b := 1) * b, b < (b := 9), b == (b := 9) == b)
    # the value reads the name it is given to
    print((b := (not a) + ~b) + b, (b := (-7 < b <= 2)) + b)
    print((c := [*(9, c), c][-1]) + c, [c, (c := [c, [c]][1][0] + c)])
    while (a := a + 1) < 5 and a + (a := a + 1) > 0:
        print(a, end=" ")
    return b, (b := 3), b


print(walrus(1, 2, 3))


def shared(b):
    def up(n=0):
        nonlocal b
        b += 10
        return 1 + n

    x = 0
    x = b + up()
    print(x, b * 2 + up() * b, [b, up(), b], b < up() + b)
    x = b if up() else 0
    print(x, b - up(b), {b: up(), "n": b}, b - (up()))
    b += up()
    print(b, b and up() + b, (b, up(), b))
    b -= up(b) * 2
    if b < up() or b > up():
        print(b)
    return b, up(), b


print(shared(1))


def total(tree):
    count = 0

    def visit(node):
        nonlocal count
        count += 1
        size = 1
        for child in node:
            size += visit(child)
        count += size
        return size + count * 0
    return count, visit(tree), count


print(total([[], [[], []], [[[]]]]))


# (name := v) makes a local of the function it is in, not of the one around it, unless that one is told so
kept = 1


def around(c, d):
    def own(u):
        u += (c := -7)
        return u, c

    def other(u):
        nonlocal c
        for i in range(2):
            u += (c := c + 1)

        def inner():
            return (d := u)
        return u, inner(), d

    def module():
        global kept
        return (kept := kept + 1)

    def gen(u):
        try:
            for i in range(2):
                u += (yield u + i) or ((d := -4) + d)
        finally:
            print("end", u)
    print(own(1), c, other(1), c, module(), kept)
    it = gen(1)
    print(next(it), it.send(0), d)
    it.close()


print(around(2, 3))
