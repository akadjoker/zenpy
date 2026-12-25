# What a pattern binds: only after the whole pattern matched, never over the value that is compared.
def swap(n):
    match n:
        case [n, m]:
            return n, m
        case n:
            return "other", n


print(swap([1, 2]), swap([1, 2, 3]), swap(7))


def failed(v):
    a = b = "old"
    match v:
        case [a, 1]:
            return "one", a
        case {"k": a, "z": b}:
            return "map", a, b
        case [a, b] if a > 5:
            return "big", a, b
        case _:
            return "none", a, b


print(failed([3, 1]), failed({"k": 1}), failed({"k": 1, "z": 2}), failed([9, 2]), failed([2, 2]), failed("x"))


def rest(v):
    match v:
        case [a, *b]:
            return a, b, type(b).__name__
        case a, :
            return a


print(rest((1, 2, 3)), rest([1]), rest((4,)))


class Point:
    __match_args__ = ("x", "y")

    def __init__(self, x, y):
        self.x = x
        self.y = y


def nested(p):
    match p:
        case Point(0, y=p) | Point(p, 0):
            return p
        case Point(x=Point(x=a) as inner, y=[p, *_]):
            return a, inner.y, p
        case (x, (y, x2)) as whole:
            return x, y, x2, whole
        case {"a": [p, q], **others}:
            return p, q, others
        case str() | None as p:
            return "text", p


print(nested(Point(0, 5)), nested(Point(6, 0)), nested(Point(Point(1, 2), [3, 4])), nested((1, (2, 3))))
print(nested({"a": [1, 2], "b": 3}), nested("s"), nested(None), nested(1.5))

x = [1, 2]
match x:
    case [y, 5]:
        print("no")
    case [x, y]:
        print(x, y)
print(x, y)


def loop(items):
    out = []
    for item in items:
        match item:
            case ("add", item):
                out.append(item)
            case ("two", a, b) if a != b:
                out.append((a, b))
            case ("two", a, _):
                out.append(a)
            case item:
                out.append(["?", item])
    return out


print(loop([("add", 1), ("two", 1, 2), ("two", 3, 3), 9]))
