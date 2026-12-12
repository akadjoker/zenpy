# A `for` gives back every register it used: many loops one after another, at the top level and in a function.
# Expected values from CPython 3.
got = []

total = 0
for i, v in enumerate([0, 2]):
    total += i * v
for a, b in zip([1, 2], [3, 4]):
    total += a * b
for v in [2, 5]:
    total += v
for k, v in {'a': 3}.items():
    total += v
for i, v in enumerate([4, 2]):
    total += i * v
for a, b in zip([5, 2], [3, 4]):
    total += a * b
for v in [6, 5]:
    total += v
for k, v in {'a': 7}.items():
    total += v
for i, v in enumerate([8, 2]):
    total += i * v
for a, b in zip([9, 2], [3, 4]):
    total += a * b
for v in [10, 5]:
    total += v
for k, v in {'a': 11}.items():
    total += v
for i, v in enumerate([12, 2]):
    total += i * v
for a, b in zip([13, 2], [3, 4]):
    total += a * b
for v in [14, 5]:
    total += v
for k, v in {'a': 15}.items():
    total += v
for i, v in enumerate([16, 2]):
    total += i * v
for a, b in zip([17, 2], [3, 4]):
    total += a * b
for v in [18, 5]:
    total += v
for k, v in {'a': 19}.items():
    total += v
for i, v in enumerate([20, 2]):
    total += i * v
for a, b in zip([21, 2], [3, 4]):
    total += a * b
for v in [22, 5]:
    total += v
for k, v in {'a': 23}.items():
    total += v
for i, v in enumerate([24, 2]):
    total += i * v
for a, b in zip([25, 2], [3, 4]):
    total += a * b
for v in [26, 5]:
    total += v
for k, v in {'a': 27}.items():
    total += v
for i, v in enumerate([28, 2]):
    total += i * v
for a, b in zip([29, 2], [3, 4]):
    total += a * b
for v in [30, 5]:
    total += v
for k, v in {'a': 31}.items():
    total += v
for i, v in enumerate([32, 2]):
    total += i * v
for a, b in zip([33, 2], [3, 4]):
    total += a * b
for v in [34, 5]:
    total += v
for k, v in {'a': 35}.items():
    total += v
for i, v in enumerate([36, 2]):
    total += i * v
for a, b in zip([37, 2], [3, 4]):
    total += a * b
for v in [38, 5]:
    total += v
for k, v in {'a': 39}.items():
    total += v
for i, v in enumerate([40, 2]):
    total += i * v
for a, b in zip([41, 2], [3, 4]):
    total += a * b
for v in [42, 5]:
    total += v
for k, v in {'a': 43}.items():
    total += v
for i, v in enumerate([44, 2]):
    total += i * v
for a, b in zip([45, 2], [3, 4]):
    total += a * b
for v in [46, 5]:
    total += v
for k, v in {'a': 47}.items():
    total += v
for i, v in enumerate([48, 2]):
    total += i * v
for a, b in zip([49, 2], [3, 4]):
    total += a * b
for v in [50, 5]:
    total += v
for k, v in {'a': 51}.items():
    total += v
for i, v in enumerate([52, 2]):
    total += i * v
for a, b in zip([53, 2], [3, 4]):
    total += a * b
for v in [54, 5]:
    total += v
for k, v in {'a': 55}.items():
    total += v
for i, v in enumerate([56, 2]):
    total += i * v
for a, b in zip([57, 2], [3, 4]):
    total += a * b
for v in [58, 5]:
    total += v
for k, v in {'a': 59}.items():
    total += v
got.append([total])


def many(xs):
    out = []
    for i, v in enumerate(xs):
        n0 = i * v
        out.append(n0)
    for a, b in zip(xs, xs):
        n1 = a + b
    out.append(n1)
    for v in xs:
        n2 = v
        if v == 2:
            break
    out.append(n2)
    for i in range(3):
        n3 = i
    out.append(n3)
    for i, v in enumerate(xs):
        n4 = i * v
        out.append(n4)
    for a, b in zip(xs, xs):
        n5 = a + b
    out.append(n5)
    for v in xs:
        n6 = v
        if v == 2:
            break
    out.append(n6)
    for i in range(3):
        n7 = i
    out.append(n7)
    for i, v in enumerate(xs):
        n8 = i * v
        out.append(n8)
    for a, b in zip(xs, xs):
        n9 = a + b
    out.append(n9)
    for v in xs:
        n10 = v
        if v == 2:
            break
    out.append(n10)
    for i in range(3):
        n11 = i
    out.append(n11)
    for i, v in enumerate(xs):
        n12 = i * v
        out.append(n12)
    for a, b in zip(xs, xs):
        n13 = a + b
    out.append(n13)
    for v in xs:
        n14 = v
        if v == 2:
            break
    out.append(n14)
    for i in range(3):
        n15 = i
    out.append(n15)
    for i, v in enumerate(xs):
        n16 = i * v
        out.append(n16)
    for a, b in zip(xs, xs):
        n17 = a + b
    out.append(n17)
    for v in xs:
        n18 = v
        if v == 2:
            break
    out.append(n18)
    for i in range(3):
        n19 = i
    out.append(n19)
    for i, v in enumerate(xs):
        n20 = i * v
        out.append(n20)
    for a, b in zip(xs, xs):
        n21 = a + b
    out.append(n21)
    for v in xs:
        n22 = v
        if v == 2:
            break
    out.append(n22)
    for i in range(3):
        n23 = i
    out.append(n23)
    for i, v in enumerate(xs):
        n24 = i * v
        out.append(n24)
    for a, b in zip(xs, xs):
        n25 = a + b
    out.append(n25)
    for v in xs:
        n26 = v
        if v == 2:
            break
    out.append(n26)
    for i in range(3):
        n27 = i
    out.append(n27)
    for i, v in enumerate(xs):
        n28 = i * v
        out.append(n28)
    for a, b in zip(xs, xs):
        n29 = a + b
    out.append(n29)
    for v in xs:
        n30 = v
        if v == 2:
            break
    out.append(n30)
    for i in range(3):
        n31 = i
    out.append(n31)
    for i, v in enumerate(xs):
        n32 = i * v
        out.append(n32)
    for a, b in zip(xs, xs):
        n33 = a + b
    out.append(n33)
    for v in xs:
        n34 = v
        if v == 2:
            break
    out.append(n34)
    for i in range(3):
        n35 = i
    out.append(n35)
    for i, v in enumerate(xs):
        n36 = i * v
        out.append(n36)
    for a, b in zip(xs, xs):
        n37 = a + b
    out.append(n37)
    for v in xs:
        n38 = v
        if v == 2:
            break
    out.append(n38)
    for i in range(3):
        n39 = i
    out.append(n39)
    for i, v in enumerate(xs):
        n40 = i * v
        out.append(n40)
    for a, b in zip(xs, xs):
        n41 = a + b
    out.append(n41)
    for v in xs:
        n42 = v
        if v == 2:
            break
    out.append(n42)
    for i in range(3):
        n43 = i
    out.append(n43)
    for i, v in enumerate(xs):
        n44 = i * v
        out.append(n44)
    for a, b in zip(xs, xs):
        n45 = a + b
    out.append(n45)
    for v in xs:
        n46 = v
        if v == 2:
            break
    out.append(n46)
    for i in range(3):
        n47 = i
    out.append(n47)
    for i, v in enumerate(xs):
        n48 = i * v
        out.append(n48)
    for a, b in zip(xs, xs):
        n49 = a + b
    out.append(n49)
    for v in xs:
        n50 = v
        if v == 2:
            break
    out.append(n50)
    for i in range(3):
        n51 = i
    out.append(n51)
    for i, v in enumerate(xs):
        n52 = i * v
        out.append(n52)
    for a, b in zip(xs, xs):
        n53 = a + b
    out.append(n53)
    for v in xs:
        n54 = v
        if v == 2:
            break
    out.append(n54)
    for i in range(3):
        n55 = i
    out.append(n55)
    for i, v in enumerate(xs):
        n56 = i * v
        out.append(n56)
    for a, b in zip(xs, xs):
        n57 = a + b
    out.append(n57)
    for v in xs:
        n58 = v
        if v == 2:
            break
    out.append(n58)
    for i in range(3):
        n59 = i
    out.append(n59)
    return out, n0, n1, n2, n3, n57, n59


got.append([many([1, 2, 3])])


# a name first assigned in the loop is a local of the function: what comes after must not take its register
def keeps(xs):
    for i, v in enumerate(xs):
        first = v
        for a, b in zip(xs, xs):
            second = a * b
    for w in xs:
        third = w
    t = [w * 2 for w in xs]
    for q in range(2):
        fourth = q
    return [first, second, third, fourth, t, i, v, a, b, w, q]


got.append([keeps([4, 5, 6])])


def closures(xs):
    made = []
    for i, v in enumerate(xs):
        kept = i * 10 + v
        made.append(lambda: kept)
    for z in xs:
        other = z
    return [f() for f in made], kept, other


got.append([closures([1, 2, 3])])


def walk(xs):
    for i, v in enumerate(xs):
        for w in zip(xs, [v, v]):
            yield (i, w)
    for v in xs:
        yield v


got.append([list(walk([7, 8]))])

expected = [
    [2445],
    [([0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2, 0, 2, 6, 6, 2, 2], 6, 6, 2, 2, 6, 2)],
    [[6, 36, 6, 1, [8, 10, 12], 2, 6, 6, 6, 6, 1]],
    [([23, 23, 23], 23, 3)],
    [[(0, (7, 7)), (0, (8, 7)), (1, (7, 8)), (1, (8, 8)), 7, 8]],
]
assert len(got) == len(expected)
for n, want in enumerate(expected):
    assert got[n] == want, "line %d: %s" % (n, got[n])
print("ok")
