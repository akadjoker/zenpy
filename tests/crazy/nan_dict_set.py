# zen has no float identity: a NaN key is never found again, not even through the same variable
# (CPython finds the same object). Documented in zenpy_python_compat.md.
n = float("nan")
m = float("nan")
d = {n: 1}
print(d.get(m), m in d)
s = {n, m}
print(len(s))
d[m] = 2
print(len(d))
