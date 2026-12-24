class C:
    def __init__(self, v): self.v = v
    def __eq__(self, o): return self.v == o.v
xs = [C(1), C(2)]
print(C(2) in xs, xs.index(C(2)), xs.count(C(1)), C(1) != C(1), [C(1)] == [C(1)])
xs.remove(C(1))
print(len(xs))
