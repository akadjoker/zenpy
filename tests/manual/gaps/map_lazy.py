def f(x):
    print("f", x)
    return x
m = map(f, [1, 2])
print("made")
for v in m:
    print(v)
z = map(str, [1])
print(list(z), list(z))
