# expect: RecursionError|out
x = []
for i in range(100000):
    x = [x]
s = repr(x)
print(len(s))
