# An empty set and an empty range are false in `if`, `while`, `not`, `and`, `or` and the ternary, not only in bool().
# `while open_set:` never ended and `if a & b:` ran for two sets with nothing in common.
def check(v):
    seen = []
    if v:
        seen.append("if")
    if not v:
        seen.append("not")
    seen.append((v or "other") == "other")
    seen.append((v and "then") == "then")
    seen.append(1 if v else 0)
    n = 0
    while v:
        n += 1
        break
    seen.append(n)
    seen.append(len([1 for x in [v] if x]))
    return seen

empty = ["not", True, False, 0, 0, 0]
full = ["if", False, True, 1, 1, 1]
a = {(1, 1), (1, 2)}
for v in [set(), a & {(5, 5)}, a - a, range(0), range(5, 5), range(3, 1), range(1, 3, -1)]:
    assert check(v) == empty, v
for v in [a, a & a, {0}, {None}, range(1), range(3, 1, -1)]:
    assert check(v) == full, v

pending = {1, 2, 3}
steps = 0
while pending:
    pending.remove(min(pending))
    steps += 1
    assert steps <= 3
assert steps == 3

class Box:
    def __init__(self):
        self.items = set()

    def drain(self):
        if self.items:
            return "full"
        return "empty"

assert Box().drain() == "empty"
print("ok")
