# J62 B8: words of zenpy that Python uses as names.
match = "k=12".split("=")
if match:
    assert match[1] == "12"
record = {"a": 1}
record["b"] = 2
const = 3
using = [const]
enum = len(record) + const
assert enum == 5 and using == [3]


def save(record, match=None, print=None):
    return [record, match, print]


assert save(1, match=2) == [1, 2, None]


class Route:
    def __init__(self):
        self.record = 1
        self.match = 2

    def enum(self, const):
        return self.record + const


r = Route()
assert r.enum(4) == 5 and r.match == 2


def kind(v):
    match v:
        case 0:
            return "zero"
        case "a" | "b":
            return "letter"
        case _:
            return "other"


assert [kind(0), kind("b"), kind(9)] == ["zero", "letter", "other"]
lines = []
log = print
log("logged", 1, sep=":")
for show in (lines.append, len):
    show("x")
assert lines == ["x"]
list(map(print, ["m1", "m2"]))
print("ok")
