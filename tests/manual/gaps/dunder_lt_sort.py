class C:
    def __init__(self, v): self.v = v
    def __lt__(self, o): return self.v < o.v
print([c.v for c in sorted([C(3), C(1), C(2)])], min([C(3), C(1)]).v, max([C(3), C(1)]).v, C(1) > C(2))
