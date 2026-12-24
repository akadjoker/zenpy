class C:
    def __iter__(self): return iter([1, 2])
for x in C():
    print(x)
print(list(C()), sum(C()), sorted(C()), 1 in C())
