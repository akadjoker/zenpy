# Wide expressions, many locals, calls inside calls, every form of argument, unpacking and slices as targets.
def wide(a, b, c, d, e, f, g, h, i=9, j=10, *rest, k=11, l=12, **kw):
    v1 = a + b * c - d; v2 = (e, f, [g, h, (i, j)]); v3 = {"k": k, "l": l, **kw}; v4 = rest[::-1]
    v5 = a if b else c if d else e; v6 = [x + y for x in (a, b, c) for y in (d, e) if x != y]
    v7 = lambda z, a=a: a + z + v1; v8 = v7(v7(v7(1))); v9 = not a or b and c; v10 = f"{v1}{v2[2][2][1]}{k:>4}"
    v11, v12_, v14 = v1, v6, v8; v12, *v13 = v12_; v15 = v16 = v17 = [v11]; v15.append(v12)
    v18 = {x: {y: x * y for y in range(x)} for x in range(4)}; v19 = max(min(a, b), min(max(c, d), e, f), g - h)
    return v1, v2, v3, v4, v5, v6, v8, v9, v10, v13, v14, v17, v18, v19
print(wide(1, 2, 3, 4, 5, 6, 7, 8))
print(wide(*range(8), 20, 21, 22, 23, k=1, z=5, **{"y": 6}))
print(wide(*"ab"[:0], h=1, g=2, f=3, e=4, d=5, c=6, b=7, a=8, l="L", i="I"[:0] or 3))
def f(*a, **k): return len(a), sorted(k.items()), a[-1] if a else None
print(f(1, *[2, 3], 4, *(5,), x=1, **{"y": 2}, z=3), f(*[], **{}), f(f(f(1), f(2, 3)), f(*f(9)), q=f(1)[0]))
for bad in (lambda: wide(1), lambda: wide(1, a=2), lambda: f(**{"a": 1}, a=2), lambda: (lambda x: x)(), lambda: (lambda x, *, y: x)(1), lambda: (lambda x: x)(1, z=2)):
    try: print(bad())
    except TypeError as e: print("TypeError")
order = []
def t(x): order.append(x); return x
d = {}
d[t("i")] = t("v"); t([0, 0, 0])[t(1)] = t(2)
(d[t("a")], d[t("b")]) = t(1), t(2)
r = t(1) + t(2) * t(3) - (t(4) or t(5)) + (t(0) and t(6)); x = t(1) < t(2) < t(3); y = t(3) < t(2) < t(1)
f(t(1), *t([2]), k=t(3), **t({"z": 4})); {t("k1"): t("v1"), t("k2"): t("v2")}; [t(1) if t(0) else t(2)]; "%s%s" % (t(8), t(9)); f"{t(7)}{t(6)!r}"
print(order, r, x, y, d)
L = list(range(12))
L[2:4], L[-1], *mid, last = [["p"], "q", 1, 2, 3, "z"]; print(L, mid, last)
L[::3] = "wxyz"; L[1:1] = [L[0], L[-1]]; del L[::4]; L[len(L):] = (1,); L += L[:2]; L *= 2; print(L)
i = 0; A = [0, 0, 0]; i, A[i] = 1, 7; print(i, A)
A[0], A[A[2]] = 1, 5; print(A); a = b = c = [1]; a += [2]; b = b + [3]; print(a, b, c, a is c)
m = [[0] * 3 for _ in range(3)]
for m[1][2], (q, w) in enumerate(zip("ab", "cd")): m[0][m[1][2]] = q + w
print(m); (z1, z2), z5 = "ab", "cde"; z3, *z4 = z5; print(z1, z2, z3, z4, [*"x", *[1], *{2: 3}], {**{1: 2}, 1: 3})
print([(a, b, c) for a in range(3) if a for b in range(a) for c in range(b, 3) if (a + b + c) % 2], [[(i, j) for j in range(i)] for i in range(3)], [i for i in range(3)], i)
print((lambda n: (lambda f: f(f, n))(lambda s, n: 1 if n < 2 else n * s(s, n - 1)))(15), (lambda *a, k=[1]: (a, k))(1, 2)[1])
big = [1 + 2 * (3 + 4 * (5 + 6 * (7 + 8 * (9 + 10 * (11 + 12 * i))))) for i in range(3)]; print(big, sum(((((i * i) + i) * i) - i) for i in big))
total = 0
for a1 in range(3):
    for a2 in range(3):
        for a3 in range(3):
            for a4 in range(3):
                if a4 == a1: continue
                if a3 > a2: break
                total += a1 * 27 + a2 * 9 + a3 * 3 + a4
            else: total += 1
print(total, "-".join(str(n) for n in [*range(60)][::7]), (1,) + (2, 3)[1:] * 3, [1, 2, 3][-2:][0], "abc"[1:][::-1][0])
