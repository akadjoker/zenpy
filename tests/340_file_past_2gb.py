# J61: positions past 2 GB in seek and tell (they were cut to 32 bits on Windows and in wasm). Nothing is written there.
import io
import os

opener = io.File if hasattr(io, "File") else open  # zenpy: the class with seek and tell
name = "_zen_test_340.tmp"
with open(name, "wb") as f:
    pass
with opener(name, "rb") as f:
    for where in (0, 2147483647, 2147483648, 4294967296, 5000000001):
        f.seek(where)
        assert f.tell() == where
    f.seek(10, 1)
    assert f.tell() == 5000000011
    f.seek(0, 2)
    assert f.tell() == 0
os.remove(name)

# a name with accents is the same name for open, listdir, rename and the tests of os.path
folder = "_zen_ação_340"
os.mkdir(folder)
path = folder + "/maçã €.txt"
with open(path, "w") as f:
    f.write("olá\n")
assert os.listdir(folder) == ["maçã €.txt"]
assert os.path.isfile(path) and os.path.exists(path) and os.path.isdir(folder)
os.rename(path, folder + "/ñ.txt")
assert os.listdir(folder) == ["ñ.txt"] and not os.path.exists(path)
with open(folder + "/ñ.txt") as f:
    assert f.read() == "olá\n"
os.remove(folder + "/ñ.txt")
try:
    os.listdir(folder + "/nada")
    assert False
except FileNotFoundError:
    pass
if hasattr(os, "rmdir"):
    os.rmdir(folder)
else:
    os.remove(folder)  # zenpy's os.remove takes an empty folder
print("ok")
