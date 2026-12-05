# bugs.md round 12, 15: a file the script never closed is collected by the GC,
# and its destructor needs the VM to close it. This used to crash (SIGSEGV).
import os

PATH = "_zen_110.txt"
w = open(PATH, "w")
w.write("hello zen")
w.close()

total = 0
for i in range(20000):
    t = open(PATH).read()       # no close: the File is left for the GC
    junk = [0] * 1000           # allocations that trigger collections
    total += len(t)
assert total == 20000 * 9

collect()
os.remove(PATH)
print("ok")
