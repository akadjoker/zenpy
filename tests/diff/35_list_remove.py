class P:
    def __init__(self, x):
        self.x = x

    def __eq__(self, o):
        return self.x == o.x

def raises(fn, kind):
    try:
        fn()
    except kind:
        return True
    return False

xs = [5, 0, 1, 0]
print(xs.remove(0) is None and xs == [5, 1, 0])
xs.remove(5)
print(xs == [1, 0])
ids = [3, 7, 3]
ids.remove(3)
print(ids == [7, 3])
names = ["a", "b", "c"]
names.remove("b")
print(names == ["a", "c"])
nested = [[1, 2], [3], [1, 2]]
nested.remove([1, 2])
print(nested == [[3], [1, 2]])
ps = [P(1), P(2), P(3)]
ps.remove(P(2))
print(len(ps) == 2 and ps[0].x == 1 and ps[1].x == 3)
enemies = [P(1), P(2)]
e = enemies[1]
enemies.remove(e)
print(len(enemies) == 1 and enemies[0].x == 1)
print(raises(lambda: [1, 2, 3].remove(9), ValueError))
print(raises(lambda: [].remove(0), ValueError))
print(raises(lambda: [1, 2].remove(), TypeError))
try:
    [1, 2, 3].remove(9)
except ValueError as err:
    print(str(err))
big = [1, 2, 3, 4]
del big[1]
print(big == [1, 3, 4] and big.pop(0) == 1 and big == [3, 4])
