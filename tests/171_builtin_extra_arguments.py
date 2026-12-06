import math

def kind(fn):
    try:
        fn()
    except Exception as e:
        return type(e).__name__
    return "none"

assert kind(lambda: abs(-1, 0)) == "TypeError"
assert kind(lambda: set([1], 0)) == "TypeError"
assert kind(lambda: sorted([2, 1], 0)) == "TypeError"
assert kind(lambda: round(1.5, 1, 0)) == "TypeError"
assert kind(lambda: reversed([1], 0)) == "TypeError"
assert kind(lambda: dict({}, 0)) == "TypeError"
assert kind(lambda: list([1], 0)) == "TypeError"
assert kind(lambda: math.sin()) == "TypeError"
assert kind(lambda: int(1.5, 0)) == "TypeError" and kind(lambda: int(7, 2)) == "TypeError"
xs = []
assert kind(lambda: xs.append(1, 2)) == "TypeError"
assert xs == []
xs.append(3)
xs.push(4, 5)
assert xs == [3, 4, 5]
assert int("12", 8) == 10 and round(2.567, 1) == 2.6 and sorted([3, 1], key=lambda v: -v) == [3, 1]
assert sum([1, 2], 10) == 13 and dict(a=1) == {"a": 1} and list("ab") == ["a", "b"]
