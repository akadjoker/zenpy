class A:
    def __init__(self, v):
        self.v = v
    def __lt__(self, o):
        if self.v == 7 or o.v == 7:
            raise KeyError("seven")
        return self.v < o.v
xs = [A(i) for i in range(10, 0, -1)]
try:
    xs.sort()
except KeyError:
    print("KeyError")
print(sorted(a.v for a in xs))
