# expect: out|RuntimeError
# A key's __eq__ grows the set it is being looked up in: zen raises RuntimeError (it was a use-after-free),
# CPython restarts the lookup and prints True.
class K:
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        return 7
    def __eq__(self, o):
        for i in range(100):
            s.add(i * 31 + 1000)
        return False
s = {K(0)}
try:
    s.add(K(1))
    print(len(s) > 2)
except RuntimeError:
    print("RuntimeError")
