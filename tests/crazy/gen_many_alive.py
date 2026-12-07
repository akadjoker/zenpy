gens = []
def g(n):
    for i in range(n):
        yield i
for i in range(20000):
    it = g(3)
    next(it)
    gens.append(it)
print(sum(next(x) for x in gens[:100]))
gens = None
print("ok")
