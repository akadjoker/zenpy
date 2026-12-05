# json and os.path (11, 14)
import json
import os
import os.path
s = json.dumps({"a": 1, "b": [1, 2], "c": None, "d": True, "e": "x", "f": 1.5})
print(s)
print(json.dumps([]), json.dumps({}), json.dumps("a\nb\"c"), json.dumps(3), json.dumps(None))
print(json.dumps((1, 2)), json.dumps([1.0, -0.5, 1e20]))
print(json.dumps("ção"))
print(json.dumps("ção", ensure_ascii=False))
print(json.dumps({"a": [1, {"b": 2}]}, indent=2))
print(json.dumps({"b": 1, "a": 2}, sort_keys=True))
print(json.dumps({"a": 1, "b": 2}, separators=(",", ":")))
print(json.dumps({1: "x", True: "y"}))
v = json.loads('{"a": 1, "b": [true, false, null], "c": {"d": 2.5}, "e": "s\\u00e9"}')
print(v["a"], v["b"], v["c"]["d"], v["e"])
print(type(v["a"]).__name__, type(v["c"]["d"]).__name__, type(v["b"]).__name__)
print(json.loads("[1, 2, 3]"), json.loads('"x"'), json.loads("3"), json.loads("true"), json.loads("null"))
print(json.loads("  { }  "), json.loads("[]"), json.loads("-1.5e2"), json.loads("12345678901234"))
try:
    json.loads("{bad")
    print("no error")
except ValueError:
    print("ValueError")
try:
    json.loads("")
    print("no error")
except ValueError:
    print("ValueError")
try:
    json.loads("[1,]")
    print("no error")
except ValueError:
    print("ValueError")
try:
    json.loads("[1] x")
    print("no error")
except ValueError:
    print("ValueError")
try:
    json.dumps(object())
    print("no error")
except TypeError:
    print("TypeError")
class K: pass
try:
    json.dumps(K())
    print("no error")
except TypeError:
    print("TypeError")
rt = {"list": [1, 2.5, "a", None, False], "nest": {"x": {}}}
print(json.loads(json.dumps(rt)) == rt)
path = "/tmp/_zen_diff31.json"
with open(path, "w") as f:
    json.dump(rt, f)
with open(path, "w") as f: f.write(json.dumps(rt))
with open(path) as f:
    back = json.load(f)
print(back == rt, back["list"][1])
with open(path) as f: back2 = json.loads(f.read())
print(back2 == rt)
with open(path) as f:
    d = json.loads(f.read())
print(type(d).__name__, len(d))
j = os.path.join
print(j("a", "b"), j("a/", "b"), j("a", "/b"), j("a", "b", "c.txt"), j("", "x"), j("a", ""))
print(os.path.basename("/x/y.txt"), os.path.basename("/x/y/"), os.path.basename("y"))
print(os.path.dirname("/x/y.txt"), os.path.dirname("/x/y/"), os.path.dirname("y") == "", os.path.dirname("/y"))
print(list(os.path.splitext("a/b.tar.gz")), list(os.path.splitext("a/.hidden")), list(os.path.splitext("noext")))
print(os.path.exists(path), os.path.isfile(path), os.path.isdir(path), os.path.isdir("/tmp"), os.path.exists("/nonexist"))
print(os.path.abspath("/a/b/../c"), os.path.normpath("a//b/./c"))
print(os.path.isabs("/a"), os.path.isabs("a"))
print(os.path.getsize(path) > 0)
print(list(os.path.split("/a/b/c")))
base = "/tmp/_zen_diff31_dir"
os.makedirs(base, exist_ok=True)
if not os.path.isdir(base): os.mkdir(base)
if not os.path.isdir(base + "/s"): os.mkdir(base + "/s")
with open(base + "/s/one.txt", "w") as f: f.write("1\n2\n")
print(os.listdir(base), sorted(os.listdir(base + "/s")))
with open(base + "/s/one.txt") as f: print(f.readline().strip(), len(f.readlines()))
with open(base + "/s/one.txt") as f:
    for line in f: print(line.strip())
with open(base + "/s/one.txt", "a") as f: f.write("3\n")
with open(base + "/s/one.txt") as f: print(f.read().split())
os.remove(base + "/s/one.txt")
os.rmdir(base + "/s")
os.rmdir(base)
print(os.path.exists(base))
print(os.getcwd() != "", os.environ.get("HOME") != None, os.getenv("NOPE_X", "d"))
import os.path as osp
from os.path import join as pj, exists
print(osp.join("q", "r"), pj("s", "t"), exists(path))
os.remove(path)
