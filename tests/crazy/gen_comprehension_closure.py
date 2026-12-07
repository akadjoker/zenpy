fs = [lambda i=i: i * 2 for i in range(5)]
print([f() for f in fs])
print(sum(x for x in range(1000) if x % 3 == 0))
a = [i for i in range(3)]
b = [j for j in "abc"]
print([list(p) for p in zip(a, b)])
