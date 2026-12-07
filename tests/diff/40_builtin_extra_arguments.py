import math

def kind(fn):
    try:
        fn()
    except Exception as e:
        return type(e).__name__
    return "none"

for fn in (lambda: abs(-1, 0), lambda: set([1], 0), lambda: sorted([2, 1], 0), lambda: round(1.5, 1, 0),
           lambda: reversed([1], 0), lambda: dict({}, 0), lambda: list([1], 0), lambda: math.sin()):
    print(kind(fn))
print(kind(lambda: int(1.5, 0)), kind(lambda: int(7, 2)))
xs = []
print(kind(lambda: xs.append(1, 2)), xs)
xs.append(3)
print(xs, int("12", 8), round(2.567, 1), sorted([3, 1], key=lambda v: -v), sum([1, 2], 10))
