# Deleting the keys of a dict while iterating it: zen's walk skips deleted nodes and ends (documented), CPython raises
# RuntimeError. Adding keys raises in both.
d = {i: i for i in range(10)}
try:
    for k in d:
        d[k + 100] = 1
except RuntimeError:
    print("RuntimeError")
d2 = {i: i for i in range(10)}
seen = 0
try:
    for k in d2:
        del d2[k]
        seen += 1
except RuntimeError:
    print("RuntimeError2")
print(d2, seen)
