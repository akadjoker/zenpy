# stress-every: 1
class A:
    def __init__(self, v):
        self.v = v
    def __eq__(self, o):
        junk = [[i] * 10 for i in range(50)]
        return isinstance(o, A) and self.v == o.v
    def __hash__(self):
        junk = {i: str(i) for i in range(20)}
        return self.v
d = {}
for i in range(60):
    d[A(i)] = [i] * 3
print(sum(len(d[A(i)]) for i in range(60)))
print(sorted([A(3), A(1), A(2)], key=lambda a: [a.v] * 5)[0].v)
