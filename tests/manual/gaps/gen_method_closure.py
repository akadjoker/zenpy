class C:
    def __init__(self): self.v = [1, 2]
    def __iter__(self):
        for x in self.v:
            yield x
def fib():
    a, b = 0, 1
    while True:
        yield a
        a, b = b, a + b
for i, x in enumerate(fib()):
    if i > 8: break
print(x, list(C()), list(C()))
