def f(a):
    a += [2]
def g(n):
    n += 1
x = [1]; y = 1
f(x); g(y)
a = b = []
a += [1]
s = "a"; t = s; s += "b"
print(x, y, b, t, s)
