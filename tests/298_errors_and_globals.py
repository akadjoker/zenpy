# sys.exc_info, traceback, f.__defaults__, globals(), sys.modules, sys.stdout = obj, contextlib.redirect_stdout.
import contextlib
import io
import sys
import traceback

LIMIT = 7


def fail(n):
    if n == 0:
        raise ValueError("deep")
    fail(n - 1)


def caught():
    try:
        fail(2)
    except ValueError:
        return traceback.format_exc()


print(sys.exc_info())
text = caught()
lines = text.split("\n")
print(lines[0], lines[-2], len([l for l in lines if l.startswith("  File")]))
print([l.strip() for l in lines if l.startswith("    ") and "^" not in l])
print([l.split(", in ")[1] for l in lines if l.startswith("  File")])


def report():
    kind, value, tb = sys.exc_info()
    return kind, value, tb is not None


try:
    {}["key"]
except KeyError as e:
    kind, value, has_tb = report()
    print(kind is KeyError, value is e, has_tb)
    try:
        1 / 0
    except ZeroDivisionError:
        print(sys.exc_info()[0].__name__)
    print(sys.exc_info()[0].__name__)
    print(traceback.format_exception_only(e))
print(sys.exc_info()[0])

try:
    try:
        int("x")
    except ValueError as e:
        raise RuntimeError("outer") from e
except RuntimeError:
    buf = io.StringIO()
    traceback.print_exc(file=buf)
    shown = buf.getvalue()
    print("direct cause" in shown, shown.count("Traceback (most"), shown.strip().split("\n")[-1])


class Quiet(Exception):
    pass


def leave_early():
    for i in range(3):
        try:
            raise Quiet
        except Quiet:
            if i == 1:
                return traceback.format_exc().strip().split("\n")[-1]


print(leave_early(), sys.exc_info()[1])


# an error inside an except clause still reaches the try around it
def nested():
    try:
        try:
            raise KeyError("a")
        except KeyError:
            raise ValueError("b")
        finally:
            print("finally")
    except ValueError as e:
        return str(e), type(sys.exc_info()[1]).__name__


print(nested())


def f(a, b=2, c="x", d=None):
    """doc"""


print(f.__defaults__, f.__name__, f.__doc__, fail.__defaults__)

g = globals()
print(g["LIMIT"], "caught" in g, "nothing" in g, g["__name__"], g["fail"] is fail, "len" in g)


def look(name):
    return globals()[name]


print(look("LIMIT"), globals().get("nope", "-"))
print("sys" in sys.modules, "traceback" in sys.modules, "zzz" in sys.modules, sys.modules["sys"] is sys)
print(getattr(sys.modules[__name__], "LIMIT"), hasattr(sys.modules[__name__], "nope"))
print(hasattr(sys, "exc_info"), hasattr(sys, "nope"))


class Upper:
    def __init__(self):
        self.parts = []

    def write(self, text):
        self.parts.append(text.upper())

    def flush(self):
        pass


old = sys.stdout
up = Upper()
sys.stdout = up
print("hidden", 1, None, sep="-")
print("more")
emit = print
emit("value")
sys.stdout = old
print("".join(up.parts))

with contextlib.redirect_stdout(io.StringIO()) as out:
    print("in", "side")
    with contextlib.redirect_stdout(io.StringIO()) as inner:
        print("deeper", end="")
    print([1, 2.5])
print(repr(out.getvalue()), repr(inner.getvalue()))
try:
    with contextlib.redirect_stdout(io.StringIO()):
        raise OSError("out")
except OSError as e:
    print("back", e)
