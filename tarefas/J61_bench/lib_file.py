# J61: a text file written, read line by line, read whole, and io.StringIO
import io
import os
import tempfile

path = os.path.join(tempfile.gettempdir(), "zen_lib_file_%d.txt" % os.getpid())
with open(path, "w") as f:
    for i in range(30000):
        f.write("line %d of the file\n" % i)
total = 0
with open(path) as f:
    for line in f:
        total += len(line.strip())
with open(path) as f:
    total += len(f.read().split("\n"))
os.remove(path)
s = io.StringIO()
for i in range(30000):
    s.write("part %d;" % i)
s.seek(0)
print(total, len(s.read()))
