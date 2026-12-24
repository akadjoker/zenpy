# Text files: "\n" in the script whatever the disk has; positions from tell() go back to the same place, also in Windows,
# where a text file has "\r\n" on the disk. A file the script dropped can be removed and replaced at once.
import os

path = "_zen_test_347.txt"
other = "_zen_test_347_b.txt"


def check(got, want):
    if got != want:
        raise AssertionError("got " + repr(got) + ", want " + repr(want))


def raw(data):
    with open(path, "wb") as f:
        f.write(data.encode())


end = len(os.linesep)
text = "one\n\ntwo\nthree\n" * 50 + "last"
with open(path, "w") as f:
    check(f.write(text), len(text))
    check(f.tell(), len(text) + text.count("\n") * (end - 1))
with open(path, "a") as f:
    f.writelines(["\n", "a\nb", "\n"])
text += "\na\nb\n"
check(os.path.getsize(path), len(text) + text.count("\n") * (end - 1))

for size in (1, 2, 3, 4, 5, 7, 64, 100000):
    with open(path) as f:
        parts = []
        while True:
            part = f.read(size)
            if not part:
                break
            parts.append(part)
        check("".join(parts), text)
        for part in parts[:-1]:
            check(len(part), size)
with open(path) as f:
    check("".join([line for line in f]), text)

# every position tell() gives
with open(path) as f:
    left = text
    while left:
        here = f.tell()
        check(f.read(), left)
        f.seek(here)
        check(f.read(1), left[0])
        left = left[1:]

# the ends the other systems write
for data in ("a\nbc\n\nd", "a\r\nbc\r\n\r\nd"):
    raw(data)
    with open(path) as f:
        check([line for line in f], ["a\n", "bc\n", "\n", "d"])
    with open(path) as f:
        f.readline()
        here = f.tell()
        check(here, data.index("b"))
        check(f.readline(), "bc\n")
        f.seek(here)
        check(f.readline(), "bc\n")
# every mix of ends, read in every way
class Sizes:
    def __init__(self):
        self.seed = 7

    def next(self, n):
        self.seed = (self.seed * 1103515245 + 12345) % 2147483648
        return self.seed // 65536 % n


def model(data, newline):
    """The lines CPython gives."""
    lines, line, i = [], "", 0
    while i < len(data):
        c = data[i]
        i += 1
        if c == "\r" and i < len(data) and data[i] == "\n" and newline != "\n" and newline != "\r":
            c = "\r\n"
            i += 1
        ends = c == newline if newline else c in ("\n", "\r", "\r\n")
        line += "\n" if ends and newline is None else c
        if ends:
            lines.append(line)
            line = ""
    return lines + [line] if line else lines


sizes = Sizes()
for turn in range(60):
    data = "".join([("a", "\r", "\n", "\r\n", "bc")[sizes.next(5)] for i in range(turn)])
    raw(data)
    for newline in (None, "", "\n", "\r", "\r\n"):
        want = model(data, newline)
        with open(path, newline=newline) as f:
            check([line for line in f], want)
        with open(path, newline=newline) as f:
            check(f.readlines(), want)
        with open(path, newline=newline) as f:
            got = f.readline()
            check([got] + f.readlines() if got else [], want)
        with open(path, newline=newline) as f:
            check(f.read(), "".join(want))
        with open(path, newline=newline) as f:
            parts, part = [], "x"
            while part:
                part = f.read(1 + sizes.next(4))
                parts.append(part)
            check("".join(parts), "".join(want))
    with open(path, "rb") as f:
        check(f.read(), data.encode())
raw("a\nb\x1ac\n")  # a Ctrl-Z ends nothing
with open(path) as f:
    check(f.read(), "a\nb\x1ac\n")
with open(path, "rb") as f:
    check(f.read(), "a\nb\x1ac\n".encode())

# newline= says what the disk gets
for newline, want in ((None, os.linesep), ("", "\n"), ("\n", "\n"), ("\r", "\r"), ("\r\n", "\r\n")):
    with open(path, "w", newline=newline) as f:
        check(f.write("a\nb\n"), 4)
        f.writelines(["c\n", "d"])
    with open(path, "rb") as f:
        check(f.read(), "a\nb\nc\nd".replace("\n", want).encode())
with open(path, "w", encoding="utf-8", newline="", errors="strict", buffering=1) as f:
    f.write("a\nb\r\n")
check(os.path.getsize(path), 5)
with open(path, "r", 1, "utf-8", None, "") as f:  # by position too
    check(f.readline(), "a\n")
for wrong in (lambda: open(path, "r", "a"), lambda: open(path, "r", 1, 2), lambda: open(path, "r", 1, None, 3)):
    try:
        wrong()
        raise AssertionError("no TypeError")
    except TypeError as e:
        print(e)
for mode, newline in (("w", "x"), ("wb", ""), ("w", 3)):
    try:
        open(path, mode, newline=newline)
        raise AssertionError("newline=" + repr(newline))
    except (ValueError, TypeError) as e:
        print(type(e).__name__, e)

# read and write in one file
with open(path, "w+") as f:
    f.write("x\ny\n")
    f.seek(0)
    check(f.read(), "x\ny\n")


# files nobody closed
def fill(name, data):
    with open(name, "w") as f:
        f.write(data)


for i in range(20):
    assert callable(open(path).read)
os.remove(path)
assert not os.path.exists(path)
fill(path, "new\n")
fill(other, "old\n")
check(open(other).read(), "old\n")
os.replace(path, other)
check(open(other).read(), "new\n")
os.rename(other, path)
try:
    os.rename(other, path)
except FileNotFoundError:
    print("no such file")
os.remove(path)
os.mkdir("_zen_test_347_d")
fill("_zen_test_347_d/f", "1")
try:
    os.rmdir("_zen_test_347_d")
    raise AssertionError("a folder with a file went")
except OSError as e:
    print(type(e).__name__)
os.remove("_zen_test_347_d/f")
os.rmdir("_zen_test_347_d")
print("ok")
