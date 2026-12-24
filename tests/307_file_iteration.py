# J62 C: an open file is iterable line by line; flush, seek, tell, closed; io.open is open.
import io
import os

path = "test_307_tmp.txt"
with open(path, "w") as f:
    assert f.write("one\ntwo\n") == 8
    f.flush()
    with open(path) as g: # what flush() wrote is there before the file is closed
        assert g.read() == "one\ntwo\n"
    f.write("three")
    assert not f.closed
assert f.closed

with open(path) as f:
    print([line for line in f])
with open(path) as f:
    for n, line in enumerate(f, 1):
        print(n, line.strip(), len(line))
with open(path) as f:
    header = next(f)
    rest = list(f)
    print(repr(header), rest, list(f))
with open(path) as f:
    print(f.readline() + "|", sorted(f), max(open(path), key=len))
    second = 3 + len(os.linesep)  # Windows has "\r\n" on the disk, and positions count it
    f.seek(second)
    print(f.tell() == second, f.read(3))
with io.open(path, encoding="utf-8") as f:
    print(sum(1 for line in f), "two\n" in open(path).read())
with open(path) as f:
    first, second, third = f
    print(first.strip(), second.strip(), third)


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__
    return "no error"


f = open(path)
f.close()
print(message(lambda: next(iter(f))), message(lambda: f.read()), message(lambda: f.flush()))
w = open(path, "a")
print(message(lambda: list(w)))
w.close()
os.remove(path)
