# J47: json.dump(value, file, indent=) and json.load(file). Also bug 183: the host call that writes to the file
# (VM::invoke on a native method with an argument) was "expected 0 args but got 1". Expected values from CPython.
import json
import os

path = os.path.join(os.getenv("TMPDIR") or "/tmp", "zen_test_219.json")
data = {"name": "lvl", "pos": [1.5, -2], "tags": ["a", "b"], "n": None, "ok": True}
with open(path, "w") as f:
    json.dump(data, f)
with open(path) as f:
    back = json.load(f)
assert back == data and sorted(back) == ["n", "name", "ok", "pos", "tags"]
with open(path, "w") as f:
    json.dump(data, f, indent=2)
with open(path) as f:
    lines = f.read().splitlines()
assert len(lines) == 13 and lines[1] == '  "name": "lvl",'
with open(path) as f:
    assert json.load(f)["pos"] == [1.5, -2]
os.remove(path)


def not_a_file():
    try:
        json.dump(data, "not a file")
    except AttributeError:
        return "AttributeError"
    return "none"


assert not_a_file() == "AttributeError"
print("ok")
