# J62: the parts of os and os.path an ordinary script uses.
import os

root = "test_311_tmp"
os.makedirs(root + "/a/b")
os.makedirs(root + "/a/b", exist_ok=True)
print(os.path.isdir(root + "/a/b"), os.listdir(root), sorted(os.listdir(root + "/a")))
with open(os.path.join(root, "f.txt"), "w") as f:
    f.write("12345")
print(os.path.getsize(root + "/f.txt"))
os.replace(root + "/f.txt", root + "/g.txt")
os.unlink(root + "/g.txt")


def message(f):
    try:
        f()
    except OSError as e:
        return str(e)
    except TypeError as e:
        return "TypeError"
    return "no error"


print(message(lambda: os.makedirs(root + "/a")))
print(message(lambda: os.mkdir(root + "/x/y")))
print(message(lambda: os.remove(root + "/none")))
print(message(lambda: os.listdir(root + "/none")))
print(message(lambda: os.path.getsize(root + "/none")))
print(message(lambda: os.mkdir(5)), message(lambda: os.path.join("a", 5)))
os.rmdir(root + "/a/b")
os.rmdir(root + "/a")
os.rmdir(root)
print(os.path.exists(root))

print(os.getenv("NO_SUCH_VAR_ZEN"), os.getenv("NO_SUCH_VAR_ZEN", "x"), os.environ.get("NO_SUCH_VAR_ZEN", 1))
print(os.environ["PATH"] == os.getenv("PATH"), os.name in ("posix", "nt"), len(os.sep), os.linesep.endswith("\n"))

for p in ["a/b/c.png", "/a", "a", "a/", "/", "", "a//b", "//x"]:
    if p != "//x":
        print(repr(p), list(os.path.split(p)), repr(os.path.dirname(p)), repr(os.path.basename(p)))
for p in ["a//b/../c", "/a/./b/", "../../x/..", "/..", "", ".", "a/..", "a/b/../../..", "/a/../../b", "./x"]:
    print(repr(p), repr(os.path.normpath(p)))
print(os.path.join("a", ""), os.path.join("", "b"), os.path.join("a", "", "b"), os.path.join("a", "/b", "c"))
print(os.path.abspath("x/../y") == os.path.join(os.getcwd(), "y"), os.path.isabs("/x"), os.path.isabs("x"))
print(os.path.expanduser("a/~"), os.path.expanduser("~") != "~")
long = "/".join(["part"] * 2000)
print(len(os.path.normpath(long)), len(os.path.join(long, "z")))
