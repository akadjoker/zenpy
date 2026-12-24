class C:
    def __init__(self, a): self.a = a
K = C
def f(g):
    try:
        print(g(1, 2))
    except TypeError:
        print("TypeError")
f(K)
