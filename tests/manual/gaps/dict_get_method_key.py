d = {"a": 2, "b": 1}
print(sorted(d, key=d.get), max(d, key=d.get))
