# pathlib, shutil, tempfile, os.stat and os.path.relpath. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import os
import shutil
import tempfile
from pathlib import Path, PurePath
root = None


def t(f):
    try:
        out(repr(f()).replace("WindowsPath(", "PosixPath("))
    except OSError as e:
        out(type(e).__name__)
    except Exception as e:
        out(type(e).__name__, str(e).replace("WindowsPath(", "PosixPath("))


for text in ("a/b.tar.gz", "/a/./b//c/", "", ".", "/", "..", "a/..", ".bashrc", "x.", "/a/b/../c.txt", "a b/ç.txt"):
    p = Path(text)
    out(p, p.name, p.stem, p.suffix, p.suffixes, p.parent, [str(x) for x in p.parents], p.parts, p.anchor, p.root, p.is_absolute())
a = Path("a")
for g in (lambda: a/"b"/"c", lambda: "x"/a, lambda: a/"/etc", lambda: Path("a","b/c",Path("d")), lambda: a.joinpath("b","c"), lambda: Path("a/b.txt").with_suffix(".md"), lambda: Path("a/b").with_suffix(".x"), lambda: Path("a/b.x").with_suffix(""), lambda: Path("a/b.x").with_name("q"), lambda: Path("a/b.x").with_stem("q"),
  lambda: Path("a").with_suffix("x"), lambda: Path("/").with_name("x"), lambda: Path("/a/b/c").relative_to("/a"), lambda: Path("/a/b").relative_to("/c"), lambda: Path("/a/b").relative_to("/a/c", walk_up=True), lambda: Path("/a/b").is_relative_to("/a"), lambda: Path("a/b")==Path("a//b/"), lambda: Path("a")=="a", lambda: sorted([Path("b"),Path("a/c"),Path("a")]), lambda: {Path("a"):1}[Path("a")],
  lambda: Path("a/b.py").match("*.py"), lambda: Path("a/b.py").match("a/*"), lambda: Path("a/b.py").match("/a/*"), lambda: Path("a/b.py").match("b"), lambda: Path(None), lambda: isinstance(a, PurePath), lambda: f"{a} {a!s:>4}", lambda: os.path.join(a,"b"), lambda: os.fspath(a), lambda: os.path.splitext(Path("a/b.c")), lambda: os.path.basename(Path("a/b.c")), lambda: str(a)+"x", lambda: Path.cwd()==Path(os.getcwd()), lambda: Path("~/x").expanduser()==Path.home()/"x",
  lambda: os.path.relpath("/a/b/c","/a/d"), lambda: os.path.relpath("/a","/a"), lambda: os.path.relpath("/a","/"), lambda: os.path.relpath("/","/a/b"), lambda: os.path.relpath("a/b"), lambda: os.path.relpath("a/b","a"), lambda: os.path.relpath("/ab","/a"), lambda: os.path.relpath(""), lambda: os.fspath(3)):
    t(g)
with tempfile.TemporaryDirectory(prefix="zt-") as folder:
    root = Path(folder)
    out(root.name.startswith("zt-"), root.is_dir())
    def names(ps):
        return sorted(p.relative_to(root).as_posix() for p in ps)
    for g in (lambda: (root/"x/y").mkdir(), lambda: (root/"x/y/z").mkdir(parents=True), lambda: (root/"x").mkdir(), lambda: (root/"x").mkdir(exist_ok=True), lambda: (root/"a.txt").write_text("one\ntwo\n"), lambda: (root/"x/b.txt").write_bytes("abc".encode()), lambda: (root/"x/y/c.py").touch(), lambda: (root/"x/y/z/d.txt").touch(),
      lambda: (root/"a.txt").read_text(), lambda: (root/"x/b.txt").read_bytes().decode(), lambda: (root/"no").read_text(), lambda: names(root.iterdir()), lambda: names(root.glob("*.txt")), lambda: names(root.glob("**/*.txt")), lambda: names(root.rglob("*")), lambda: names(root.rglob("*.py")), lambda: names(root.glob("x/*")), lambda: names(root.glob("**")), lambda: names(root.glob("*/y")), lambda: names(root.glob("nope/*")), lambda: names(root.glob("x/b.txt")), lambda: list(root.glob("")),
      lambda: (root/"a.txt").stat().st_size - (2 if os.sep == "\\" else 0), 
      lambda: abs((root/"a.txt").stat().st_mtime-os.path.getmtime(root/"a.txt"))<1e-3, lambda: (root/"no").stat(), lambda: (root/"no").exists(), lambda: (root/"no").unlink(), lambda: (root/"no").unlink(missing_ok=True), lambda: (root/"x").unlink(), lambda: (root/"x").rmdir(), lambda: (root/"a.txt").rename(root/"q.txt").name, lambda: (root/"q.txt").replace(root/"a.txt").name,
      lambda: [l for l in (root/"a.txt").open()], lambda: (root/"a.txt").open("x"), lambda: (root/"a.txt").touch(exist_ok=False), lambda: os.listdir(root/"x/y/z"), lambda: os.path.exists(root), lambda: (root/"a.txt").samefile(root/"x"/".."/"a.txt"), lambda: (root/"x/../a.txt").resolve()==(root/"a.txt").resolve(),
      lambda: [(str(Path(d).relative_to(root)), sorted(ds), sorted(fs)) for d,ds,fs in os.walk(root)], lambda: [(d.name if d!=root else "", sorted(ds), sorted(fs)) for d,ds,fs in root.walk()],
      lambda: Path(shutil.copy(root/"a.txt", root/"x")).name, lambda: shutil.copyfile(root/"a.txt", root/"a.txt"), lambda: Path(shutil.copytree(root/"x", root/"X2", ignore=shutil.ignore_patterns("*.py"))).name, lambda: names((root/"X2").rglob("*")), lambda: shutil.copytree(root/"x", root/"X2"), lambda: names(Path(shutil.copytree(root/"x", root/"X2", dirs_exist_ok=True)).rglob("*.py")),
      lambda: Path(shutil.move(root/"a.txt", root/"X2")), lambda: shutil.move(root/"X2", root/"X3")==root/"X3", lambda: names(root.rglob("*")), lambda: shutil.rmtree(root/"X3"), lambda: shutil.rmtree(root/"nope"), lambda: shutil.rmtree(root/"nope", ignore_errors=True), lambda: names(root.iterdir()), lambda: shutil.which("nope-zz"), lambda: os.path.lexists(root/"q"), lambda: os.path.islink(root)):
        t(g)
out(root.exists())
with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
    f.write("hi")
name = f.name
out(name.endswith(".txt"), Path(name).read_text())
os.unlink(name)
with tempfile.NamedTemporaryFile("w+") as f:
    f.write("a\nb\n")
    f.seek(0)
    out(f.read(), [l for l in f], os.path.exists(f.name))
name = f.name
out(os.path.exists(name))

EXPECTED = r"""
a/b.tar.gz b.tar.gz b.tar .gz ['.tar', '.gz'] a ['a', '.'] ('a', 'b.tar.gz')   False
/a/b/c c c  [] /a/b ['/a/b', '/a', '/'] ('/', 'a', 'b', 'c') / / True
.    [] . [] ()   False
.    [] . [] ()   False
/    [] / [] ('/',) / / True
.. .. ..  [] . ['.'] ('..',)   False
a/.. .. ..  [] a ['a', '.'] ('a', '..')   False
.bashrc .bashrc .bashrc  [] . ['.'] ('.bashrc',)   False
x. x. x.  [] . ['.'] ('x.',)   False
/a/b/../c.txt c.txt c .txt ['.txt'] /a/b/.. ['/a/b/..', '/a/b', '/a', '/'] ('/', 'a', 'b', '..', 'c.txt') / / True
a b/ç.txt ç.txt ç .txt ['.txt'] a b ['a b', '.'] ('a b', 'ç.txt')   False
PosixPath('a/b/c')
PosixPath('x/a')
PosixPath('/etc')
PosixPath('a/b/c/d')
PosixPath('a/b/c')
PosixPath('a/b.md')
PosixPath('a/b.x')
PosixPath('a/b')
PosixPath('a/q')
PosixPath('a/q.x')
ValueError Invalid suffix 'x'
ValueError PosixPath('/') has an empty name
PosixPath('b/c')
ValueError '/a/b' is not in the subpath of '/c'
PosixPath('../b')
True
True
False
[PosixPath('a'), PosixPath('a/c'), PosixPath('b')]
1
True
True
False
False
TypeError argument should be a str or an os.PathLike object where __fspath__ returns a str, not 'NoneType'
True
'a    a'
'a/b'
'a'
('a/b', '.c')
'b.c'
'ax'
True
True
'../b/c'
'.'
'a'
'../..'
'a/b'
'b'
'../ab'
ValueError no path specified
TypeError expected str, bytes or os.PathLike object, not int
True True
FileNotFoundError
None
FileExistsError
None
8
3
None
None
'one\ntwo\n'
'abc'
FileNotFoundError
['a.txt', 'x']
['a.txt']
['a.txt', 'x/b.txt', 'x/y/z/d.txt']
['a.txt', 'x', 'x/b.txt', 'x/y', 'x/y/c.py', 'x/y/z', 'x/y/z/d.txt']
['x/y/c.py']
['x/b.txt', 'x/y']
['.', 'x', 'x/y', 'x/y/z']
['x/y']
[]
['x/b.txt']
ValueError Unacceptable pattern: ''
8
True
FileNotFoundError
False
FileNotFoundError
None
IsADirectoryError
OSError
'q.txt'
'a.txt'
['one\n', 'two\n']
FileExistsError
FileExistsError
['d.txt']
True
True
True
[('.', ['x'], ['a.txt']), ('x', ['y'], ['b.txt']), ('x/y', ['z'], ['c.py']), ('x/y/z', [], ['d.txt'])]
[('', ['x'], ['a.txt']), ('x', ['y'], ['b.txt']), ('y', ['z'], ['c.py']), ('z', [], ['d.txt'])]
'a.txt'
SameFileError
'X2'
['X2/a.txt', 'X2/b.txt', 'X2/y', 'X2/y/z', 'X2/y/z/d.txt']
FileExistsError
['X2/y/c.py']
Error
True
['X3', 'X3/a.txt', 'X3/b.txt', 'X3/y', 'X3/y/c.py', 'X3/y/z', 'X3/y/z/d.txt', 'a.txt', 'x', 'x/a.txt', 'x/b.txt', 'x/y', 'x/y/c.py', 'x/y/z', 'x/y/z/d.txt']
None
FileNotFoundError
None
['a.txt', 'x']
None
False
False
False
True hi
a
b
 [] True
False
"""
expected = EXPECTED[1:-1].split("\n")
wrong = [f"line {i}: {LINES[i]!r}, not {expected[i]!r}" for i in range(min(len(LINES), len(expected))) if LINES[i] != expected[i]]
assert not wrong, "; ".join(wrong)
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
