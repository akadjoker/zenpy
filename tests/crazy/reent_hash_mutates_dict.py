# expect: out|RuntimeError
class K:
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        d[len(d) + 100] = 1
        return hash(self.v)
    def __eq__(self, o):
        return isinstance(o, K) and o.v == self.v
d = {}
try:
    for i in range(20):
        d[K(i)] = i
except RuntimeError:
    print("RuntimeError")
print(len(d) >= 20)
