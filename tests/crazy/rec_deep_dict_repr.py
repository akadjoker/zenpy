# expect: RecursionError|out
# stress-every: 20000
x = {}
for i in range(100000):
    x = {"a": x}
print(len(str(x)))
