# `del` takes a name, an item, an attribute, and several of them. Expected values from CPython.

said = []


def say(*parts):
    said.append(" ".join([str(p) for p in parts]))

x = 1
del x
try:
    say(x)
except NameError as e:
    say("NameError", e)
x = 2
say(x)


class Box:
    pass


def local():
    value = [1, 2, 3, 4]
    other = {"a": 1, "b": 2, "c": 3}
    box = Box()
    box.name = "n"
    box.size = 3
    del value[0], other["b"], box.name
    say(value, other, hasattr(box, "name"), box.size)
    del (value[0], other["a"])
    say(value, other)
    del value[:1]
    say(value)
    last = value
    del value
    try:
        say(value)
    except UnboundLocalError as e:
        say("UnboundLocalError", e)
    value = "again"
    say(value, last)


local()

items = [5, 6, 7]
for item in list(items):
    if item == 6:
        del items[items.index(item)]
del item
say(items)
try:
    del items[9]
except IndexError as e:
    say("IndexError")
try:
    d = {}
    del d["k"]
except KeyError as e:
    say("KeyError", e)

expected = [
    "NameError name 'x' is not defined",
    "2",
    "[2, 3, 4] {'a': 1, 'c': 3} False 3",
    "[3, 4] {'c': 3}",
    "[4]",
    "UnboundLocalError cannot access local variable 'value' where it is not associated with a value",
    "again [4]",
    "[5, 7]",
    "IndexError",
    "KeyError 'k'",
]
for i, line in enumerate(expected):
    assert said[i] == line, f"{i}: {said[i]!r}, not {line!r}"
assert len(said) == len(expected)
print("ok")
