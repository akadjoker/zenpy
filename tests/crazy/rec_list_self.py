a = [1]
a.append(a)
print(a)
d = {}
d["k"] = d
print(d)
print(repr(a), str(d))
