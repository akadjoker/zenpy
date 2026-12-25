# os.scandir, commonprefix, system, cpu_count; sys.path as a list that import reads; JSONDecodeError; dumps(cls=...).
import json
import os
import sys
import tempfile

assert len(os.urandom(0)) == 0 and [len(os.urandom(n)) for n in (1, 7, 32)] == [1, 7, 32] and os.urandom(16) != os.urandom(16)
for wrong, kind in ((-1, ValueError), ("a", TypeError)):
    try:
        os.urandom(wrong)
        assert False
    except kind:
        pass

with tempfile.TemporaryDirectory() as folder:
    os.mkdir(os.path.join(folder, "sub"))
    with open(os.path.join(folder, "helper_353.py"), "w", newline="\n") as f:
        f.write("def twice(x):\n    return x * 2\n")
    with os.scandir(folder) as entries:
        found = sorted([(e.name, e.is_dir(), e.is_file(), e.is_symlink(), e.path == os.path.join(folder, e.name)) for e in entries])
    assert found == [("helper_353.py", False, True, False, True), ("sub", True, False, False, True)]
    for entry in os.scandir(folder):
        if entry.is_file():
            assert entry.stat().st_size == os.path.getsize(entry) == 31
    try:
        os.scandir(os.path.join(folder, "nope"))
        assert False
    except FileNotFoundError:
        pass

    n = len(sys.path)
    sys.path.insert(0, folder)
    assert sys.path[0] == folder and len(sys.path) == n + 1 and folder in sys.path
    import helper_353
    assert helper_353.twice(4) == 8
    sys.path.remove(folder)
    assert folder not in sys.path and len([p for p in sys.path]) == n
    sys.path.append("a_folder")
    assert sys.path[-1] == "a_folder"

assert os.path.commonprefix(["abc", "abd", "ab"]) == "ab" and os.path.commonprefix([]) == ""
assert os.path.sep == os.sep and os.pardir == ".." and os.path.exists(os.devnull) or sys.platform == "win32"
assert os.cpu_count() >= 1 and os.getpid() > 0
if hasattr(os, "system"):
    assert os.system("exit 0") == 0 and os.system("exit 3") != 0
old = sys.getrecursionlimit()
sys.setrecursionlimit(old + 500)
assert sys.getrecursionlimit() == old + 500
sys.setrecursionlimit(old)
assert isinstance(sys.executable, str) and sys.stdout.isatty() in (True, False)
assert sys.getdefaultencoding() == "utf-8"

for text, message, line, column, at in (('{"a": 1,\n  "b": }', "Expecting value", 2, 8, 16), ("", "Expecting value", 1, 1, 0),
                                        ("[1] x", "Extra data", 1, 5, 4)):
    try:
        json.loads(text)
        assert False
    except json.JSONDecodeError as e:
        assert (e.msg, e.lineno, e.colno, e.pos) == (message, line, column, at), (e.msg, e.lineno, e.colno, e.pos)
        assert str(e) == f"{message}: line {line} column {column} (char {at})" and type(e).__name__ == "JSONDecodeError"
try:
    json.loads("[")
    assert False
except ValueError as e:
    assert isinstance(e, json.JSONDecodeError)
try:
    int("x")
except json.JSONDecodeError:
    assert False
except ValueError:
    pass


class Point:
    def __init__(self, x):
        self.x = x


class Encoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Point):
            return {"x": o.x}
        return super().default(o)


assert json.dumps([Point(1), 2], cls=Encoder) == '[{"x": 1}, 2]'
for bad, cls in ((Encoder, Encoder), (Point(1), None)):
    try:
        json.dumps(bad, cls=cls)
        assert False
    except TypeError as e:
        assert "is not JSON serializable" in str(e)
print("OK")
