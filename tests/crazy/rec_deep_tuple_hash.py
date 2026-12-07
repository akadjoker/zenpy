# expect: RecursionError|out
x = ()
for i in range(100000):
    x = (x,)
print(hash(x) == hash(x))
