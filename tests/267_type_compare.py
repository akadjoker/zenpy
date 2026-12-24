# type(x) compared with a builtin type, by `is`, `==` and `in`; two types of the same kind are one object.
def kind(x):
    if type(x) is int:
        return "int"
    if type(x) == str:
        return "str"
    if type(x) in (list, tuple):
        return "seq"
    if type(x) is not dict and x is not None:
        return "other"
    return "dict or None"


assert [kind(v) for v in (1, "a", [1], (1,), {}, None, 2.5, True)] == [
    "int", "str", "seq", "seq", "dict or None", "dict or None", "other", "other"]
a, b = [1], [2]
assert type(a) is type(b) and type(a) == type(b) and type(a) is not type("s") and type(1) is not type(1.0)
assert type(None) is type(None) and type(a) is list and list is type(a) and int != type("1")
assert not (type(True) is int) and type(True) is bool and type({1}) is set and type(range(3)) is range


class A:
    pass


class B(A):
    pass


assert type(B()) is B and type(B()) is not A and type(A) is type and A().__class__ is A
assert "int" != "str" and [int, str][0] is int and int is not float
counts = {}
for v in (1, 2, "x", 3.5):
    counts[type(v)] = counts.get(type(v), 0) + 1
assert counts[type(0)] == 2 and len(counts) == 3
assert f"{int} {[list, dict]} {len}" == "<class 'int'> [<class 'list'>, <class 'dict'>] <built-in function len>"
print("ok")
