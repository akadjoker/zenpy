xs = [1, 2, 3]
xs.insert(10, 9)
assert xs == [1, 2, 3, 9]
xs.insert(-1, 7)
assert xs == [1, 2, 3, 7, 9]
xs.insert(-100, 0)
assert xs == [0, 1, 2, 3, 7, 9]
xs.insert(0, -1)
assert xs[0] == -1 and len(xs) == 7
e = []
e.insert(5, "a")
e.insert(-5, "b")
assert e == ["b", "a"]
