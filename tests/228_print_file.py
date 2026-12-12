# print(file=): the text goes to the write method of any object, one call per piece, as in CPython.
import io


class Sink:
    def __init__(self):
        self.parts = []

    def write(self, text):
        self.parts.append(text)

    def take(self):
        out = self.parts
        self.parts = []
        return out


class Shown:
    def __init__(self, n):
        self.n = n

    def __str__(self):
        return f"<{self.n}>"


s = Sink()
print("a", 1, None, True, 2.5, file=s)
assert s.take() == ["a", " ", "1", " ", "None", " ", "True", " ", "2.5", "\n"]
print(file=s)
assert s.take() == ["\n"]
print("x", "y", sep="-", end="!", file=s)
assert s.take() == ["x", "-", "y", "!"]
print("k", file=s, end="")
assert "".join(s.take()) == "k"
xs = [1, 2, 3]
print(*xs, file=s)
assert "".join(s.take()) == "1 2 3\n"
print("n", *xs, Shown(4), sep=",", file=s)
assert "".join(s.take()) == "n,1,2,3,<4>\n"
print(*[], file=s)
assert "".join(s.take()) == "\n"
print([1, "b"], {"k": (1.5, None)}, file=s)
assert "".join(s.take()).startswith("[1, 'b'] {'k': ")


def log(out, *args):
    print("log:", *args, file=out)


log(s, "to the sink", 7)
assert "".join(s.take()) == "log: to the sink 7\n"
log(None, "to stdout")


class Nested:
    # a __str__ that prints to the same place while it is being printed
    def __str__(self):
        print("in", file=s)
        return "out"


print(Nested(), file=s)
assert "".join(s.take()) == "in\nout\n"

for i in range(300):
    print(i, Shown(i), file=s)
assert len("".join(s.take()).split("\n")) == 301


class Bad:
    def write(self, text):
        raise ValueError("full")


def message(fn):
    try:
        fn()
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    return "no error"


def to_bad():
    print("x", file=Bad())


def to_int():
    print("x", file=5)


def bad_str():
    class Broken:
        def __str__(self):
            raise KeyError("no text")
    print(Broken(), file=s)


assert message(to_bad) == "ValueError: full"
assert message(to_int) == "AttributeError: 'int' object has no attribute 'write'"
assert message(bad_str) == "KeyError: 'no text'"
assert s.take() == []
print("ok")
