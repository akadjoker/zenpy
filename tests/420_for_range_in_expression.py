# `for i in range(...)` where the call is only a part of what is iterated
def collect(on, empty):
    out = []
    for i in range(3) if on else (): out.append(i)
    for i in range(2, 9, 3) if not on else (7, 8):
        out.append(i)
    for i in range(empty) or [5]: out.append(i)
    for i in range(3) and [6]: out.append(i)
    for i in range(5)[3:]: out.append(i)
    for i in range(2), 9: out.append(i)
    for i in range(1) if on else range(2):
        for j in range(i, i + 2) if on else []:
            out.append((i, j))
    for i in range((1 if on else 2)): out.append(i)
    return out, i
assert collect(True, 0) == ([0, 1, 2, 7, 8, 5, 6, 3, 4, range(0, 2), 9, (0, 0), (0, 1), 0], 0)
assert collect(False, 1) == ([2, 5, 8, 0, 6, 3, 4, range(0, 2), 9, 0, 1], 1)

seen = []
for n in range(4) if seen == [] else ():
    if n == 1:
        continue
    if n == 3:
        break
    seen.append(n)
else:
    seen.append("else")
assert seen == [0, 2] and n == 3
for n in range(1) if seen else (): pass
else: seen.append("else")
assert seen == [0, 2, "else"]
print("ok")
