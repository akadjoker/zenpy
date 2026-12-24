xs = [(1, "b"), (0, "z"), (1, "a"), (0, "y")]
print(sorted(xs, key=lambda p: p[0]))
print(sorted(xs, key=lambda p: p[0], reverse=True))
xs.sort(key=lambda p: p[0], reverse=True)
print(xs)
print(sorted([3, 1, 2], reverse=True), list(reversed([1, 2, 3])), sorted("cab"), sorted([[2, 1], [1, 9], [1, 2]]), sorted({"b": 1, "a": 2}))
