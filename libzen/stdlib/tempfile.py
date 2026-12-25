# tempfile: files and folders with names nobody else has. See docs/zenpy_pathlib.md.
import os
from shutil import rmtree
from time import time_ns

tempdir = None
template = "tmp"
_LETTERS = "abcdefghijklmnopqrstuvwxyz0123456789_"
_state = 0


def gettempdir():
    if tempdir is not None:
        return tempdir
    for name in ("TMPDIR", "TEMP", "TMP"):
        folder = os.getenv(name)
        if folder and os.path.isdir(folder):
            return os.path.abspath(folder)
    for folder in ("C:/TEMP", "C:/TMP") if os.name == "nt" else ("/tmp", "/var/tmp", "/usr/tmp"):
        if os.path.isdir(folder):
            return folder
    return os.getcwd()


def gettempprefix():
    return "tmp"


def _new_name():
    # not the numbers of `random`: a program that seeds them would get the same names twice
    global _state
    _state = (_state * 8191 + time_ns() % 1099511627776 * 31 + os.getpid() * 7919 + 11) % 35184372088832
    n = _state
    name = ""
    for i in range(8):
        name += _LETTERS[n % 37]
        n //= 37
    return name


def _create(suffix, prefix, dir, make):
    folder = gettempdir() if dir is None else os.fspath(dir)
    for attempt in range(100):
        path = os.path.abspath(os.path.join(folder, ("tmp" if prefix is None else prefix) + _new_name() + (suffix or "")))
        try:
            return path, make(path)
        except FileExistsError:
            pass
    raise FileExistsError(17, "No usable temporary name found", folder)


def mkdtemp(suffix=None, prefix=None, dir=None):
    return _create(suffix, prefix, dir, lambda path: os.mkdir(path, 0o700))[0]


def mktemp(suffix="", prefix="tmp", dir=None):
    folder = gettempdir() if dir is None else os.fspath(dir)
    while True:
        path = os.path.join(folder, prefix + _new_name() + suffix)
        if not os.path.lexists(path):
            return path


class TemporaryDirectory:
    def __init__(self, suffix=None, prefix=None, dir=None, ignore_cleanup_errors=False, delete=True):
        self.name = mkdtemp(suffix, prefix, dir)
        self._ignore = ignore_cleanup_errors
        self._delete = delete

    def __repr__(self):
        return "<TemporaryDirectory " + repr(self.name) + ">"

    def __enter__(self):
        return self.name

    def __exit__(self, kind, value, trace):
        if self._delete:
            self.cleanup()

    def cleanup(self):
        if os.path.exists(self.name):
            rmtree(self.name, ignore_errors=self._ignore)


class _TemporaryFile:
    def __init__(self, name, file, delete):
        self.name = name
        self.file = file
        self.closed = False
        self._delete = delete

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        self.close()

    def __iter__(self):
        return iter(self.file)

    def read(self, n=-1):
        return self.file.read(n)

    def readline(self):
        return self.file.readline()

    def readlines(self):
        return self.file.readlines()

    def write(self, data):
        return self.file.write(data)

    def writelines(self, lines):
        for line in lines:
            self.file.write(line)

    def seek(self, offset, whence=0):
        return self.file.seek(offset, whence)

    def tell(self):
        return self.file.tell()

    def flush(self):
        self.file.flush()

    def close(self):
        if not self.closed:
            self.closed = True
            self.file.close()
            if self._delete and os.path.lexists(self.name):
                os.remove(self.name)


def NamedTemporaryFile(mode="w+b", buffering=-1, encoding=None, newline=None, suffix=None, prefix=None, dir=None,
                       delete=True, errors=None, delete_on_close=True):
    path, first = _create(suffix, prefix, dir, lambda path: open(path, "x"))
    first.close()
    kind = mode.replace("w", "r").replace("x", "r")     # the file is there, and empty
    return _TemporaryFile(path, open(path, kind if "+" in kind else kind + "+", newline=newline), delete)


def TemporaryFile(mode="w+b", buffering=-1, encoding=None, newline=None, suffix=None, prefix=None, dir=None, errors=None):
    return NamedTemporaryFile(mode, newline=newline, suffix=suffix, prefix=prefix, dir=dir)
