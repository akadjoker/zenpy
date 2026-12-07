print(hash(-1) == hash(-1), hash(0), hash(1) == hash(1.0), hash(True) == hash(1))
d = {1: "a", 1.0: "b", True: "c"}
print(len(d), d[1])
s = {0, 0.0, False, -0.0}
print(len(s))
