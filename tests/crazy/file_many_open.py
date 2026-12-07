import os
p = "/tmp/zen_crazy_many.txt"
with open(p, "w") as f:
    f.write("x")
n = 0
for i in range(5000):
    with open(p) as f:
        n += len(f.read())
print(n)
os.remove(p)
