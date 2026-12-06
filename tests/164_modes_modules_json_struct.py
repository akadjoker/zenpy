# file modes, hasattr/getattr/setattr on modules, json keys, struct ranges
import os, json, struct, math
import mod164_helper as mg

path = "t164_tmp.txt"
w = open(path, "w")
assert w.write("abc") == 3
n = 0
try:
    w.read()
except OSError:
    n += 1
w.close()
r = open(path)
try:
    r.write("zzz")
except OSError:
    n += 1
assert r.read() == "abc"
r.close()
a = open(path, "a")
a.write("d")
a.close()
rp = open(path, "r+")
assert rp.read() == "abcd"
rp.write("e")
rp.close()
assert n == 2
os.remove(path)

assert hasattr(math, "sqrt") and hasattr(math, "pi") and not hasattr(math, "nope")
assert getattr(math, "pi", 0) > 3 and getattr(math, "nope", "d") == "d"
assert hasattr(mg, "SCALE") and hasattr(mg, "f") and getattr(mg, "SCALE") == 2 and getattr(mg, "zz", 7) == 7
setattr(mg, "SCALE", 9)
assert mg.SCALE == 9 and mg.f() == 9
setattr(mg, "NEWV", 5)
assert mg.NEWV == 5

assert json.loads(json.dumps({True: 1, False: 2, None: 3, 4: 5, "k": 6})) == {"true": 1, "false": 2, "null": 3, "4": 5, "k": 6}
try:
    json.dumps({(1, 2): 1})
    assert False
except TypeError:
    pass

q = struct.pack("<Q", 2 ** 40 + 7)
assert struct.unpack("<Q", q)[0] == 2 ** 40 + 7
for fmt, bad in (("B", 256), ("B", -1), ("b", 128), ("h", 40000), ("H", -1), ("i", 2 ** 31), ("I", -5), ("Q", -1)):
    try:
        struct.pack("<" + fmt, bad)
        assert False
    except Exception as e:
        assert not isinstance(e, AssertionError)
assert struct.unpack("<BbhHiI", struct.pack("<BbhHiI", 255, -128, -32768, 65535, -2 ** 31, 2 ** 32 - 1)) == [255, -128, -32768, 65535, -2 ** 31, 2 ** 32 - 1]

keep = []
for i in range(3000):
    f = open("t164_a.txt", "w")
    f.write("x")
    keep.append(f.write("y"))
os.remove("t164_a.txt")
import json
import os
assert json.dumps([100.0, 1e16, 0.5, 2.0, 1e-05]) == "[100.0, 1e+16, 0.5, 2.0, 1e-05]"
assert json.dumps({"a": 100.0}) == '{"a": 100.0}'
assert json.loads(json.dumps([100.0]))[0] == 100.0
assert sorted(os.listdir()) == sorted(os.listdir("."))
assert struct.calcsize("<i i") == 8 and struct.calcsize("i i ") == 8
assert struct.unpack("< h b", struct.pack("<hb", 7, -2)) == [7, -2]
print("ok")
