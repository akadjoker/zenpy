import os
p = "/tmp/zen_crazy_bin.txt"
with open(p, "w") as f:
    f.write("a\x00b\x00c")
with open(p) as f:
    s = f.read()
print(len(s), s.split("\x00")[:2])
os.remove(p)
