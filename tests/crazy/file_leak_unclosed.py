import os
p = "/tmp/zen_crazy_leak.txt"
with open(p, "w") as f:
    f.write("abc")
n = 0
for i in range(3000):
    f = open(p)
    n += len(f.read())
print(n)
os.remove(p)
