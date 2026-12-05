# The same as 110 with the File class of the io module, which replaces the
# builtin one and has its own destructor.
import io
import os

PATH = "_zen_111.txt"
io.write(PATH, "hello io")

total = 0
for i in range(20000):
    t = open(PATH).read()       # no close: the File is left for the GC
    junk = [0] * 1000
    total += len(t)
assert total == 20000 * 8

collect()
os.remove(PATH)
print("ok")
