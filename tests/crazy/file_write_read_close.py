import os
p = "/tmp/zen_crazy_rw.txt"
with open(p, "w") as f:
    f.write("line1\nline2\n")
with open(p) as f:
    print(f.read().split())
f = open(p)
f.close()
for op in ["read", "write"]:
    try:
        if op == "read":
            f.read()
        else:
            f.write("x")
        print(op, "after close?")
    except (ValueError, OSError):
        print(op, "closed")
f.close()
os.remove(p)
