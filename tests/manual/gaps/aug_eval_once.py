def idx():
    print("idx")
    return 0
d = [1]
d[idx()] += 5
print(d)
class C:
    def __init__(self): self.v = 1
def obj():
    print("obj")
    return c
c = C()
obj().v += 1
print(c.v)
