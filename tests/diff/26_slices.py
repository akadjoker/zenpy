# slices with steps and negative indices
a = list(range(10))
s = "abcdefghij"
print(a[2:5], a[:3], a[7:], a[:])
print(a[-3:], a[:-7], a[-5:-2], a[-2:-5])
print(a[::2], a[1::3], a[::-1], a[::-2])
print(a[8:2:-1], a[8:2:-3], a[2:8:-1], a[-1:-5:-1])
print(a[100:], a[:100], a[-100:3], a[5:-100], a[5:-100:-1])
print(a[100::-1], a[:-100:-1], a[-100::-1], a[:100:-1])
print(s[2:5], s[::-1], s[::2], s[-3:], s[8:2:-2], s[100:], s[:-100:-1])
n = None
print(a[n:3], a[2:n], a[n:n:n] == a)
i, j = 2, 7
print(a[i:j], a[i + 1:j - 1], a[-j:-i], a[i:j:i])
def sl(x, y, z): return a[x:y:z]
print(sl(1, 8, 2), sl(8, 1, -2), sl(-1, 0, -1))
try:
    a[::0]
except ValueError as e:
    print(e)
b = a[:]; b[0] = 99
print(a[0], b[0])
c = list(range(6))
c[1:3] = [10, 20]
print(c)
c[1:3] = [7]
print(c)
c[2:2] = [1, 2, 3]
print(c)
c[-2:] = []
print(c)
c[:0] = [0]
print(c)
c[:] = [5, 6]
print(c)
d = list(range(8))
d[::2] = [0, 0, 0, 0]
print(d)
del d[0]
print(d)
del d[1:3]
print(d)
del d[::2]
print(d)
e = list(range(5))
e[len(e):] = [9]
print(e)
print([1, 2, 3][-1], [1, 2, 3][-3], "xyz"[-1])
f = list(range(10))
f[-1] = 100; f[-10] = -100
print(f)
f[-1] += 1
print(f[-1])
print((1, 2, 3, 4)[1:3][0], (1, 2, 3, 4)[::-1][0])
m = [[0, 1, 2], [3, 4, 5], [6, 7, 8]]
print(m[1][-1], m[-1][0], m[1:][0][1:], [r[::-1] for r in m])
g = [1, 2, 3]
g += g[::-1]
print(g, g[len(g) // 2:], g[:len(g) // 2])
print(range(10)[2:5][0], list(range(10))[::-3])
h = s[1:-1][::-1][2:]
print(h)
print("abc"[5:], "abc"[-10:2], ""[::-1], [][1:], [][::-1])
k = bytes([1, 2, 3, 4])
print(len(k[1:3]), k[-1])
print(a[True:3])
class S:
    def __init__(self): self.d = [1, 2, 3, 4, 5]
    def __getitem__(self, i): return self.d[i]
    def __len__(self): return len(self.d)
print(S()[1], S()[-1], len(S()))
print(S()[1:3])
