# J47: json.dumps / json.dump with sort_keys=True: every dict's keys in order, nested ones too; mixed str and int
# keys are a TypeError. Expected values from CPython.
import json

d = {"b": 1, "a": {"z": [1, {"y": 2, "x": 3}], "c": None}, "B": 2, "ab": 5}
assert json.dumps(d, sort_keys=True) == '{"B": 2, "a": {"c": null, "z": [1, {"x": 3, "y": 2}]}, "ab": 5, "b": 1}'
assert json.dumps(d, indent=1, sort_keys=True).splitlines()[1:4] == [' "B": 2,', ' "a": {', '  "c": null,']
assert json.dumps({3: "x", 1: "y", 2.5: "z"}, sort_keys=True) == '{"1": "y", "2.5": "z", "3": "x"}'
assert json.dumps(d, sort_keys=False) == '{"b": 1, "a": {"z": [1, {"y": 2, "x": 3}], "c": null}, "B": 2, "ab": 5}'


def mixed():
    try:
        json.dumps({1: "a", "b": 2}, sort_keys=True)
    except TypeError:
        return "TypeError"
    return "none"


assert mixed() == "TypeError"
print("ok")
