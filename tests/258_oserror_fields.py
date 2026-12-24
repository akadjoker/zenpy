# errno, strerror and filename of an OSError, raised by the library or by the script, and the module errno.
import errno
import os


def caught(f):
    try:
        f()
    except OSError as e:
        return e


for call in (lambda: open("/nonexistent_zz/a.txt"), lambda: os.remove("/nonexistent_zz/a.txt"),
             lambda: os.listdir("/nonexistent_zz/a.txt")):
    e = caught(call)
    assert e.errno == errno.ENOENT and e.strerror == "No such file or directory" and e.filename == "/nonexistent_zz/a.txt"
    assert e.filename2 is None and e.args[0] == errno.ENOENT and len(e.args) == 2 and type(e) is FileNotFoundError
    assert str(e) == "[Errno %d] No such file or directory: '/nonexistent_zz/a.txt'" % errno.ENOENT

e = caught(lambda: os.rename("/nonexistent_zz/a", "/nonexistent_zz/b"))
assert e.errno == errno.ENOENT and e.filename == "/nonexistent_zz/a" and e.filename2 == "/nonexistent_zz/b"

e = OSError(errno.ENOENT, "gone", "file")
assert type(e) is FileNotFoundError and isinstance(e, OSError)
assert (e.errno, e.strerror, e.filename) == (errno.ENOENT, "gone", "file") and len(e.args) == 2
assert str(e) == "[Errno %d] gone: 'file'" % errno.ENOENT
assert type(OSError(errno.EEXIST, "x")) is FileExistsError and type(OSError(errno.EINVAL, "x")) is OSError
assert str(OSError(errno.EACCES, "no")) == "[Errno %d] no" % errno.EACCES

e = OSError("only a text")
assert e.errno is None and e.strerror is None and e.filename is None and str(e) == "only a text" and e.args[0] == "only a text"
e = FileNotFoundError("gone")
assert e.errno is None and e.filename is None and str(e) == "gone"


class Disk(OSError):
    pass


try:
    raise Disk(errno.ENOSPC, "full", "/data")
except OSError as e:
    assert type(e) is Disk and e.errno == errno.ENOSPC and e.filename == "/data" and str(e) == "[Errno %d] full: '/data'" % errno.ENOSPC

try:
    os.mkdir(".")
    assert False
except OSError as e:
    assert e.errno in (errno.EEXIST, errno.EACCES)
print("ok")
