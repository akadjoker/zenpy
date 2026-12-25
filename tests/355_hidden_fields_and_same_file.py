# setattr on the fields behind library objects never reaches other memory; a copy or a move onto the file itself loses nothing (CPython 3.12 passes too)
import os
import re
import shutil
import subprocess
import sys
import tempfile


def survives(make, names, uses, right):
    """After a setattr each use gives the right value or a clean error."""
    for name in names:
        for value in (None, 5, "", "zz", [1], [], (1, 2, 3), {"a": 1}, re.compile("(q)(w)(e)"), re.compile("q")):
            thing = make()
            try:
                setattr(thing, name, value)
            except (AttributeError, TypeError):
                pass
            for use in uses:
                try:
                    got = use(thing)
                except (RuntimeError, TypeError, StopIteration, IndexError) as e:
                    continue
                assert got in right or got == value or isinstance(value, re.Pattern), (name, value, got)


TEXT = "say hello world, " * 40
survives(lambda: re.search(r"(?P<a>h\w+) (w\w+)", TEXT), ("__re", "__string"),
         (lambda m: m.group(), lambda m: m.group("a"), lambda m: m.groups(), lambda m: list(m.groupdict().values()),
          lambda m: m.expand(r"\2 \1"), lambda m: m.lastindex, lambda m: m.lastgroup, lambda m: m.span(2),
          lambda m: len(repr(m)) > 0),
         ("hello world", "hello", ("hello", "world"), ["hello"], "world hello", 2, None, (10, 15), True))
survives(lambda: re.compile(r"(h)ello"), ("__pattern", "__groupindex"),
         (lambda p: p.search(TEXT).group(1), lambda p: len(p.findall(TEXT)), lambda p: p.sub("x", "hello"),
          lambda p: len(repr(p)) > 0, lambda p: re.compile("(h)ello").groups),
         ("h", 40, "x", True, 1))
survives(lambda: re.finditer(r"h\w+", TEXT), ("__re", "__string"), (lambda i: next(i).group(), lambda i: len(list(i))),
         ("hello", 39, 40, 0))

# what the iterator was made from is gone, and something else is in its place
many = re.finditer("(h)(e)(l)", "hello " * 50)
next(many)
for name, value in (("__string", "x" * 3), ("__re", re.compile("h"))):
    try:
        setattr(many, name, value)
    except AttributeError:
        pass
junk = [re.compile("(%d)" % i) for i in range(300)]
try:
    next(many)
except RuntimeError:
    pass

old = list(sys.path)
for value in (7, "abc", None, (1,), {}):
    try:
        setattr(sys.path, "__items", value)
    except AttributeError:
        pass
    [len(sys.path), "x" in sys.path, repr(sys.path), list(sys.path)]


class Folder:
    def __fspath__(self):           # the list goes away while it is asked
        try:
            setattr(sys.path, "__items", None)
        except AttributeError:
            pass
        return "no-such-folder"


sys.path.append(str("no-such-folder"))
try:
    sys.path.insert(0, Folder())
except TypeError:
    pass
assert "no-such-folder" in sys.path

where = os.path.realpath(tempfile.mkdtemp())
walk = os.walk(where)
for name in ("__todo", "__last"):
    for value in (3, [4, None], [5, [6], []], ["x", ["y"], 0]):
        walk = os.walk(where)
        try:
            setattr(walk, name, value)
        except AttributeError:
            pass
        list(walk)

# ---- the same file ----
a, b = where + "/a", where + "/b"


def put(path, text):
    with open(path, "w") as f:
        f.write(text)


def get(path):
    with open(path) as f:
        return f.read()


def refused(f, *args):
    try:
        f(*args)
    except shutil.SameFileError as e:
        assert str(e) == repr(args[0]) + " and " + repr(args[1]) + " are the same file", str(e)
        return True
    return False


put(a, "data")
assert refused(shutil.copy, a, a) and refused(shutil.copyfile, a, where + "/./a") and get(a) == "data"
assert os.path.samefile(a, where + "/./a")
put(b, "other")
assert not os.path.samefile(a, b)
assert shutil.copy(a, b) == b and get(b) == "data"
shutil.move(a, a)
os.replace(a, a)
os.rename(a, a)
assert get(a) == "data"
os.remove(b)
try:
    os.path.samefile(a, b)
    assert False
except FileNotFoundError:
    pass

if os.name == "posix" and sys.platform != "emscripten":
    os.makedirs(where + "/d/in")
    put(where + "/d/in/keep", "kept")
    if subprocess.call(["sh", "-c", "cd '" + where + "' && ln -s a b && ln a c && ln -s d link && ln -s d/in deep && ln -s loop loop && ln -s nowhere/x gone"]) == 0:
        for name in ("/b", "/c", "/link/../a"):
            assert refused(shutil.copy, a, where + name), name
            assert refused(shutil.copyfile, where + name, a), name
            assert refused(shutil.copy2, where + name, a), name
            assert get(a) == "data" and os.path.samefile(a, where + name)
        assert os.path.realpath(b) == a and os.path.realpath(where + "/c") == where + "/c"
        assert os.path.realpath(where + "/deep/../z/./y") == where + "/d/z/y"
        assert os.path.realpath(where + "/gone") == where + "/nowhere/x"
        assert os.path.realpath(where + "/link/in/keep") == where + "/d/in/keep"
        assert os.path.realpath(where + "/loop").endswith("/loop")
        assert os.path.realpath("/") == "/" and os.path.realpath("/../") == "/"
        # a folder into itself; by way of a link CPython copies until the name is too long
        for place in ("/d/in/d",) if "zen" not in sys.version else ("/d/in/d", "/link/in", "/deep/x"):
            try:
                shutil.move(where + "/d", where + place)
                assert False, place
            except shutil.Error:
                pass
            assert get(where + "/d/in/keep") == "kept", place
shutil.rmtree(where)
print("OK")
