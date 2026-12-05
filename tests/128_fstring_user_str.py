# an f-string does not go through the user's `str` or `repr`
def str(x):
    return "SHADOW"


def repr(x):
    return "SHADOW"


n = 5
assert f"a{n}b" == "a5b"
assert f"{1.5}|{[n]}|{None}" == "1.5|[5]|None"
assert f"{'q'!r}|{n!r}|{n!s}|{n:03}" == "'q'|5|5|005"
assert str(n) == "SHADOW" and repr(n) == "SHADOW"

print("ok")
