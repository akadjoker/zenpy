# J66: a file written and dropped without close(): what reads the disk next finds the text (python3 closes it at once,
# zen when it is collected, and what was written waits no longer than the next look at the disk)
import gc
import io
import json
import os
import shutil
import tempfile

folder = tempfile.mkdtemp()
p, q = os.path.join(folder, "a.txt"), os.path.join(folder, "b.txt")


def text(path):
    with open(path) as f:
        return f.read()


open(p, "w").write("data")
assert open(p).read() == "data"
json.dump({"a": [1, 2]}, open(p, "w"))
assert json.load(open(p)) == {"a": [1, 2]}
open(p, "w").write("12345")
assert os.path.getsize(p) == 5
open(p, "w").write("123456")
assert os.stat(p).st_size == 6
open(p, "w").writelines(["one\n", "two\n"])
shutil.copy(p, q)
assert text(q) == "one\ntwo\n"
open(p, "a").write("three\n")
shutil.copyfile(p, q)
assert text(q) == "one\ntwo\nthree\n"

# the second file of a name does not get the text of the first one later
open(p, "w").write("the first text, longer")
open(p, "w").write("second")
assert text(p) == "second"
for i in range(50):
    open(p, "a").write(str(i % 10))
assert text(p) == "second" + "0123456789" * 5

# renamed and replaced with the text not on the disk yet
open(p, "w").write("moved")
os.replace(p, q)
assert text(q) == "moved" and not os.path.exists(p)
open(p, "w").write("again")
os.rename(p, os.path.join(folder, "c.txt"))
assert text(os.path.join(folder, "c.txt")) == "again"
open(p, "w").write("xyz")
sizes = {}
for entry in os.scandir(folder):
    sizes[entry.name] = entry.stat().st_size
assert sizes == {"a.txt": 3, "b.txt": 5, "c.txt": 5}, sizes

# several open files, closed, flushed and dropped in any order
files = [open(os.path.join(folder, "f%d" % i), "w") for i in range(6)]
for turn in range(3):
    for i, f in enumerate(files):
        f.write("%d%d " % (i, turn))
        if i == turn:
            f.flush()
files[2].close()
files[0].close()
del files[4]
files = f = None
for i in range(6):
    assert text(os.path.join(folder, "f%d" % i)) == "%d0 %d1 %d2 " % (i, i, i)

def fails(call, *args):
    try:
        call(*args)
    except OSError as e:
        return e.errno
    return None

# a disk that is full is the trouble of that file, not of the next one
if os.path.exists("/dev/full"):
    full = open("/dev/full", "w")
    full.write("x")
    open(p, "w").write("fine")
    assert text(p) == "fine"
    assert fails(full.flush) == 28 and fails(full.flush) == 28
    assert not full.closed and fails(full.close) == 28 and full.closed
    full.close()

    full = open("/dev/full", "w")
    full.write("x")
    assert fails(full.close) == 28 and full.closed

    def in_with(error):
        with open("/dev/full", "w") as f:
            f.write("x")
            if error:
                raise ValueError("mine")
    assert fails(in_with, False) == 28 and fails(in_with, True) == 28

    full = open("/dev/full", "w")
    full.write("x")
    assert fails(full.seek, 0) == 28 and fails(full.close) == 28
    full = open("/dev/full", "w")
    assert fails(full.write, "x" * 1000000) == 28
    full = open("/dev/full", "w")
    assert fails(full.writelines, ["x" * 1000000, "y"]) == 28
    full = None
    try:
        open("/dev/full", "w").write("x")
    finally:
        gc.collect()

    # nothing to write, and files that cannot move, are no error
    full = open("/dev/full", "w")
    full.flush()
    full.close()
    with open("/dev/full") as f:
        assert f.read(3) == "\0\0\0"

    if hasattr(io, "writebytes"): # zen only
        for size in 1, 1000000:
            assert fails(io.write, "/dev/full", "x" * size) == 28
            assert fails(io.append, "/dev/full", "x" * size) == 28
            assert fails(io.writebytes, "/dev/full", Uint8Array(size)) == 28
        io.write("/dev/full", "")
        io.write(p, "one")
        io.append(p, " two")
        assert text(p) == "one two"

try:
    import subprocess
except ImportError:
    subprocess = None
if subprocess and os.name == "posix" and os.path.exists("/bin/cat"):
    open(p, "w").write("for the child")
    assert subprocess.run(["/bin/cat", p], capture_output=True, text=True).stdout == "for the child"
    open(p, "w").write("for the shell")
    assert os.system("grep -q 'for the shell' '%s'" % p) == 0
shutil.rmtree(folder)
print("ok")
