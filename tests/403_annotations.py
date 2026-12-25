# f.__annotations__: worked out at the def, in the order they were written
def checked(f):
    kinds = f.__annotations__

    def wrapper(*args):
        for value, (name, kind) in zip(args, kinds.items()):
            if name != "return" and not isinstance(value, kind):
                raise TypeError(f"{name} must be {kind.__name__}")
        return f(*args)
    return wrapper


@checked
def area(w: int, h: int = 2, *rest: str, key=lambda a: a, **kw: float) -> float:
    return w * h


print(area(2, 3))
try:
    area("2", 3)
except TypeError as e:
    print(e)


def plain(a, b=[1, 2][0]):
    pass


def notes(a: "text", b: None = None, *, c: int = 3) -> None:
    pass


print(plain.__annotations__, list(notes.__annotations__.items())[:2], list(notes.__annotations__))


def outer(kind):
    def inner(x: kind):
        return x
    return inner


print(outer(int).__annotations__["x"] is int, outer(str).__annotations__["x"] is str)


class C:
    def method(self, a: int) -> "C":
        return self


print(C.method.__annotations__["a"] is int, C.method.__annotations__["return"], C().method(1) is not None)
