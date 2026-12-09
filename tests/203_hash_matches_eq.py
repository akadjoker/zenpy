# hash(obj) is what obj.__hash__() returns, and an instance equal to an int finds the int key (and back)
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

class F:
    def __init__(self, n):
        self.n = n
    def __eq__(self, o):
        if isinstance(o, int):
            return self.n == o
        return isinstance(o, F) and self.n == o.n
    def __hash__(self):
        return hash(self.n)

class H:
    def __hash__(self):
        return 42

check(hash(5), 5)
check(hash(0), 0)
check(hash(True), 1)
check(hash(2.0), 2)
check(hash(H()), 42)
check(hash(F(7)), hash(7))
d = {2: "int", "k": 1}
check(F(2) in d, True)
check(d.get(F(2)), "int")
check(d[F(2)], "int")
e = {F(3): "f"}
check(3 in e, True)
check(e[3], "f")
check(F(4) in {4, "x"}, True)
check(4 in {F(4)}, True)
d2 = {1: "a"}
d2[F(1)] = "b"
check(len(d2), 1)
check(d2[1], "b")
check(F(9) in d, False)
check(len({F(1), F(1), 1}), 1)
check(hash((F(1), 2)) == hash((1, 2)), True)
print("ok")
