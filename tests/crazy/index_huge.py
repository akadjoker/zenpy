xs = [1, 2, 3]
M = 9223372036854775807
for i in (M, -M, -M - 1, 3, -4, 2 ** 32, -(2 ** 32)):
    try:
        print(xs[i])
    except IndexError:
        print("IndexError", i)
s = "abc"
for i in (M, -M - 1, 2 ** 32):
    try:
        print(s[i])
    except IndexError:
        print("IndexError s")
print(xs[M:], xs[-M - 1:], xs[:M], xs[::M], xs[::-M], s[M:M], s[-M - 1::2])
xs.insert(M, 9)
xs.insert(-M - 1, 0)
print(xs)
try:
    xs.pop(M)
except IndexError:
    print("pop")
