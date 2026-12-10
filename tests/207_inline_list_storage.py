# A list literal or a pair from a native keeps its values inside the list; growing it moves them out
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

a = [1, 2]
a.append(3)
a.append("x")
a.extend([5, 6, 7, 8, 9, 10])
check(a, [1, 2, 3, "x", 5, 6, 7, 8, 9, 10])

t = (1, 2, 3)
t += (4,)
check(t, (1, 2, 3, 4))

b = [9, 8, 7, 6, 5, 4, 3, 2]
b.insert(0, 10)
b.pop()
b.reverse()
check(b, [3, 4, 5, 6, 7, 8, 9, 10])

c = [1, 2, 3]
c.clear()
c.append(4)
check(c, [4])

d = {}
for i in range(3000):
    k = (i % 50, i % 7)
    d[k] = d.get(k, 0) + 1
check(len(d), 350)
check(d[(3, 3)], 9)

xs = [(3, "c"), (1, "a"), (2, "b")]
xs.sort()
check(xs, [(1, "a"), (2, "b"), (3, "c")])

grid = [[0, 0] for _ in range(3)]
grid[1].append(5)
grid[2][0] = "s"
check(grid, [[0, 0], [0, 0, 5], ["s", 0]])

m = {"k": [1, 2]}
m["k"] += [3]
check(m, {"k": [1, 2, 3]})

pairs = list(enumerate(["p", "q"]))
pairs[0].append(9)
check(pairs, [[0, "p", 9], [1, "q"]])
items = list({"x": 1}.items())
items[0].append(2)
check(items, [["x", 1, 2]])
z = list(zip([1, 2], [3, 4], [5, 6], [7, 8], [9, 10], [11, 12], [13, 14], [15, 16], [17, 18]))
check(z[1], (2, 4, 6, 8, 10, 12, 14, 16, 18))
for p in zip([1], ["a"]):
    p.append(0)
    check(p, [1, "a", 0])

grid2 = {}
for y in range(4):
    for x in range(4):
        grid2[x, y] = x * y
check(grid2[3, 2], 6)

s = 0
for k in range(20000):
    p = (k, k + 1)
    q = [p, (k, "z")]
    s += p[1] + len(q)
check(s, 200050000)
print("ok")
