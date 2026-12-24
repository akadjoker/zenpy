import logging
import sys
from logging import Formatter, StreamHandler, Handler

# the lines on stderr come first: python3 buffers stdout when it is not a terminal
logging.getLogger("nobody").warning("to the last resort, on stderr")
logging.getLogger("nobody").info("below it")
logging.warning("before any setup %s", [1, 2])
quiet = logging.getLogger("quiet.child")
logging.basicConfig(force=True, stream=sys.stdout, level="DEBUG",
                    format="%(levelname)-8s|%(name)s|%(message)s 100%%")
logging.debug("root %d %5.1f %r", 3, 2.25, "x")
logging.info("%(a)s and %(b)s", {"a": 1, "b": 2})
logging.info("no args %s")
logging.info("list %s dict %s", [1], {})
logging.info(["not", "a", "string"])
logging.log(25, "custom level")
logging.addLevelName(25, "NOTICE")
logging.log(25, "named")
print(logging.getLevelName(25), logging.getLevelName("ERROR"), logging.getLevelName(99))

parent = logging.getLogger("quiet")
parent.setLevel(logging.ERROR)
quiet.warning("hidden")
quiet.error("shown")
print(quiet.getEffectiveLevel(), quiet.parent is parent, parent.parent is logging.root,
      quiet.isEnabledFor(logging.INFO), logging.getLogger("quiet") is parent)
print(logging.getLogger(), parent, quiet, logging.getLogger("root") is logging.root)
late = logging.getLogger("a.b.c")
middle = logging.getLogger("a.b")
top = logging.getLogger("a")
print(late.parent is middle, middle.parent is top, top.getChild("b") is middle)


class Keep(Handler):
    def __init__(self):
        super().__init__()
        self.seen = []

    def emit(self, rec):
        self.seen.append(self.format(rec))


keep = Keep()
keep.setLevel("WARNING")
keep.setFormatter(Formatter("%(levelno)d %(message)s <%(user)s>"))
top.addHandler(keep)
top.addHandler(keep)
late.info("not kept", extra={"user": "ana"})
late.error("kept %s", 1, extra={"user": "ana"})
top.propagate = False
late.critical("kept only here", extra={"user": "rui"})
print(keep.seen, late.hasHandlers())
top.removeHandler(keep)
top.propagate = True

# an error that was never raised has no traceback, which zen cannot print
late.error("with the error", exc_info=KeyError("k"))
late.error("and an empty one", exc_info=ValueError())
try:
    late.info("x", extra={"message": 1})
except KeyError as e:
    print("KeyError", e)
try:
    late.setLevel("LOUD")
except ValueError as e:
    print(e)
try:
    Formatter("plain")
except ValueError as e:
    print(e)

logging.disable(logging.WARNING)
logging.warning("disabled")
logging.error("still on")
logging.disable(logging.NOTSET)
top.disabled = True
top.error("disabled logger")
top.disabled = False


class Stamp(Formatter):
    def formatTime(self, rec, datefmt=None):
        return "TIME"


h = StreamHandler(sys.stdout)
h.setFormatter(Stamp("%(asctime)s %(message)s"))
quiet.addHandler(h)
quiet.error("stamped")

f = logging.FileHandler("edge.log", mode="w", encoding="utf-8")
f.setFormatter(Formatter("%(name)s: %(message)s"))
quiet.addHandler(f)
quiet.error("ação %d%%", 5)
with open("edge.log", encoding="utf-8") as g:
    print(g.read(), end="")
f.close()
again = logging.FileHandler("edge.log", delay=True)
quiet.addHandler(again)
quiet.error("appended")
logging.shutdown()
with open("edge.log", encoding="utf-8") as g:
    print(g.read(), end="")
