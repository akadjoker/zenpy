import os
p = "/tmp/zen_crazy_wt.txt"
with open(p, "w") as f:
    try:
        f.write(5)
        print("wrote int")
    except TypeError:
        print("TypeError")
os.remove(p)
