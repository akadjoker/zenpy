# expect: out|RuntimeError
# A key's __eq__ clears the dict being searched: zen raises RuntimeError, CPython restarts the lookup.
class K:
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        return 1
    def __eq__(self, o):
        d.clear()
        return False
d = {}
for i in range(8):
    d[i * 1000] = i
d[K(0)] = 5
try:
    print(K(1) in d, len(d))
except RuntimeError:
    print("RuntimeError")
