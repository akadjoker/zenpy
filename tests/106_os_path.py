# os.path with the functions scripts written for Python use: exists, isfile, isdir,
# join, basename, dirname, splitext (the rest of the path module is there too).
import os
import os.path
from os.path import join, splitext as split_ext
import os.path as osp

here = os.getcwd()
assert os.path.exists(here) and os.path.isdir(here) and not os.path.isfile(here)
assert not os.path.exists(here + "/__nope_zz__")

name = here + "/__os_path_probe_zz.txt"
f = open(name, "w")
f.write("hello")
f.close()
assert os.path.exists(name) and os.path.isfile(name) and not os.path.isdir(name)
assert osp.isfile(name)
os.remove(name)
assert not os.path.exists(name)

assert os.path.join("a", "b", "c.png") == "a/b/c.png" == join("a", "b", "c.png")
assert os.path.join("a/", "b") == "a/b"
assert os.path.join("a", "/abs") == "/abs"
assert os.path.basename("/x/y/c.png") == "c.png"
assert os.path.dirname("/x/y/c.png") == "/x/y"
assert os.path.dirname("c.png") == "."
assert os.path.splitext("/x/y/c.png") == ["/x/y/c", ".png"]
r, e = os.path.splitext("pack/art.tar.gz")
assert r == "pack/art.tar" and e == ".gz"
assert split_ext("noext") == ["noext", ""]
assert os.path.splitext("/dir.d/noext") == ["/dir.d/noext", ""]
assert os.path.splitext(".bashrc") == [".bashrc", ""]

# the old spellings still work
assert os.isfile(here) == False and os.isdir(here)
import path
assert path.splitext("a/b.c") == ["a/b", ".c"] and path.ext("a/b.c") == ".c"
print("ok")
