d = {"a": 1}
k = d.keys(); it = d.items()
d["b"] = 2
print(len(k), "b" in k, len(it))
