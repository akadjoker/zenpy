import os
p = "/tmp/zen_crazy_rl.txt"
with open(p, "w") as f:
    for i in range(1000):
        f.write(str(i) + "\n")
n = 0
with open(p) as f:
    for line in f.readlines():
        n += int(line)
print(n)
os.remove(p)
