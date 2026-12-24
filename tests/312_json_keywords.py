# J62: json.dumps with ensure_ascii, separators, default, a string indent; NaN and Infinity; its messages.
import json


class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y


data = {"name": "caf\u00e9 \u20ac \U0001f600", "n": [1, 2.5, None, True], "p": {}}
print(json.dumps(data))
print(len(json.dumps(data, ensure_ascii=False)) < len(json.dumps(data)))
assert json.loads(json.dumps(data)) == data == json.loads(json.dumps(data, ensure_ascii=False))
print(json.dumps(data["n"], separators=(",", ":")), json.dumps({"a": [1, 2]}, indent=2, separators=(", ", " = ")))
print(json.dumps({"a": [1, {"b": 2}]}, indent="\t"))
print(json.dumps([1, 2], indent=-1))
print(json.dumps({"at": Point(1, 2)}, default=lambda p: [p.x, p.y]))
print(json.dumps([{1}, Point(3, 4)], default=str) != "", json.dumps({1.5: 1, 2: "\x7f\x01"}))
print(json.dumps([float("inf"), float("-inf"), float("nan")]), json.loads("[NaN, Infinity, -Infinity, -1]")[1:])


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


loop = []
loop.append(loop)
print(message(lambda: json.dumps(Point(1, 2))))
print(message(lambda: json.dumps({"a": {1, 2}})))
print(message(lambda: json.dumps({(1, 2): 3}))[:52])
print(message(lambda: json.dumps(loop)))
print(message(lambda: json.dumps(Point(1, 2), default=lambda p: 1 // 0)))
print(message(lambda: json.dumps(Point(1, 2), default=lambda p: p)))

for text in ["", "{", '{"a" 1}', "[1 2]", "[1,]", '{"a":1,}', '"abc', "nul", "1 2", '{"a":1 "b"}', '"\\q"', "[1,\n x]", '"a\nb"',
             "-", "01", "1.", "[1", '{"a":', "  ", "[01]", "2e", "[\u00e9]"]:
    try:
        json.loads(text)
    except ValueError as e:
        print(repr(text), e)
print(json.loads("-0.5e-2"), json.loads("[0, -0, 1E3, 10]"))
