# read() reads to the end also where a seek gives no size (/proc, pipes); read(-1) is read(); readbytes(n) past the
# end gives only the bytes there are (it padded the buffer with zeros)
import os
import io

def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

if os.path.exists("/proc/self/status"):  # Linux
    check(len(open("/proc/self/status").read()) > 20, True)
    check(len(open("/proc/self/status").readlines()) > 3, True)
    check(len(io.read("/proc/self/status")) > 20, True)
    check(len(io.readlines("/proc/self/status")) > 3, True)
    check(len(io.readbytes("/proc/self/status")) > 20, True)

name = "_zen_test_205.txt"  # beside the test run: Windows has no /tmp
f = open(name, "w")
f.write("abcdef\nline2\n")
f.close()
f = open(name)
check(f.read(3), "abc")
check(f.read(-1), "def\nline2\n")
check(f.read(), "")
f.close()
check(open(name).read(100), "abcdef\nline2\n")
g = File(name, "rb")
check(len(g.readbytes(100)), 11 + 2 * len(os.linesep))  # "\r\n" on the disk in Windows, as in CPython
g.close()
g = File(name, "rb")
check(len(g.readbytes(4)), 4)
check(len(g.readbytes()), 7 + 2 * len(os.linesep))
g.close()
os.remove(name)
print("ok")
