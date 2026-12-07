# getattr/hasattr/setattr on a class resolve what `Cls.name` does: class variables (inherited too), methods, __name__.
# hasattr used to answer False for every class variable.
class A:
    n = None
    i = 5
    s = ""
    lst = [1]
    flag = False

    def go(self):
        return self.i

class B(A):
    own = 2

for name, value in [["n", None], ["i", 5], ["s", ""], ["lst", [1]], ["flag", False], ["own", 2]]:
    assert hasattr(B, name), name
    assert getattr(B, name) == value, name
    assert getattr(B, name, "d") == value, name

assert hasattr(B, "go") and hasattr(A, "go") and callable(getattr(B, "go"))
assert getattr(B, "__name__") == "B"
assert not hasattr(A, "own") and not hasattr(B, "zz")
assert getattr(B, "zz", 7) == 7
try:
    getattr(B, "zz")
    assert False
except AttributeError:
    pass

setattr(A, "i", 50)
assert getattr(A, "i") == 50 and A.i == 50 and A().i == 50
name = "ow" + "n"
setattr(B, name, [name])
assert B().own == ["own"] and getattr(B, "own") == ["own"]
o = B()
o.i = 1
assert o.i == 1 and getattr(A, "i") == 50
print("ok")
