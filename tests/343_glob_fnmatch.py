# J60: glob and fnmatch, written in zenpy. Runs the same under python3.
import fnmatch
import glob
import os

cases = [
    ("a.png", "*.png"), ("a.pngx", "*.png"), ("abc", "a?c"), ("abc", "a??c"), ("", "*"), ("", ""), ("x", ""),
    ("aéc", "a?c"), ("é", "[è-ê]"), ("z", "[!a-c]"), ("b", "[!a-c]"), ("]", "[]]"), ("-", "[a-]"), ("[a", "[a"),
    ("b", "[z-a]"), ("b", "[!z-a]"), ("mississippi", "m*iss*pi"), ("mississippi", "m*iss*pix"), ("a*b", "a[*]b"),
    ("axb", "a[*]b"), ("aba", "ab*ba"), ("€uro.txt", "?uro.*"),
]
got = "".join("1" if fnmatch.fnmatchcase(name, pat) else "0" for name, pat in cases)
assert got == "1010110111011101101001"
assert fnmatch.filter(["b.py", "a.txt", "a.py"], "*.py") == ["b.py", "a.py"]
assert fnmatch.fnmatch("one.py", "o[mn]e.*")

root = "_zen_glob_343"
folders = [root, root + "/a", root + "/a/b", root + "/.h"]
files = ["t.png", "u.txt", "a/1.png", "a/.2.png", "a/b/3.png", ".h/4.png", "a/b/ç.png"]
for f in folders:
    os.mkdir(f)
for f in files:
    with open(root + "/" + f, "w") as out:
        out.write("x")


def find(pattern, **options):
    return sorted(p.replace("\\", "/").replace(root + "/", "") for p in glob.glob(root + "/" + pattern, **options))


try:
    assert find("*.png") == ["t.png"]
    assert find("*/*.png") == ["a/1.png"]
    assert find("*") == ["a", "t.png", "u.txt"]
    assert find("*/") == ["a/"]
    assert find("a/b/?.png") == ["a/b/3.png", "a/b/ç.png"]
    assert find("**/*.png", recursive=True) == ["a/1.png", "a/b/3.png", "a/b/ç.png", "t.png"]
    assert find("**/*.png") == ["a/1.png"]
    assert find("**", recursive=True) == ["", "a", "a/1.png", "a/b", "a/b/3.png", "a/b/ç.png", "t.png", "u.txt"]
    assert find("**/", recursive=True) == ["", "a/", "a/b/"]
    assert len(find("**/*.png", recursive=True, include_hidden=True)) == 6
    assert find("a/1.png") == ["a/1.png"] and find("nope") == [] and find("nope/*") == []
    assert sorted(glob.glob("*.png", root_dir=root + "/a")) == ["1.png"]
    assert next(glob.iglob(root + "/t.*")).endswith("t.png")
    assert glob.escape("a[1]*?.x") == "a[[]1][*][?].x"
finally:
    remove_folder = os.rmdir if hasattr(os, "rmdir") else os.remove
    for f in files:
        os.remove(root + "/" + f)
    for f in reversed(folders):
        remove_folder(f)
print("ok")
