# | & ^ on operands they do not support raise TypeError (a dict | dict used to give 0, with no error).
# Ints, bools and sets work as before.

def refused(f, text):
    try:
        f()
    except TypeError as e:
        assert text in str(e), str(e)
        return True
    return False

class Thing:
    pass

d = {"a": 1}
assert d | {"b": 2} == {"a": 1, "b": 2} and refused(lambda: d | 1, "for |: 'dict' and 'int'")
assert refused(lambda: d & d, "for &")
assert refused(lambda: d ^ 1, "for ^")
assert refused(lambda: [1] | [2], "for |")
assert refused(lambda: "a" | "b", "for |")
assert refused(lambda: {1} | [1], "for |")
assert refused(lambda: Thing() ^ 1, "for ^")

def in_place():
    x = {"a": 1}
    x ^= {"b": 2}

assert refused(in_place, "for ^")

assert {1, 2} | {2, 3} == {1, 2, 3}
assert {1, 2} & {2, 3} == {2}
assert {1, 2} ^ {2, 3} == {1, 3}
assert 6 | 1 == 7 and 6 & 3 == 2 and 6 ^ 3 == 5
assert True | False == 1
print("ok")
