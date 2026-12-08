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

try:
    setattr(A, "i", 50)  # zenpy: a class variable is not written through its class
    assert False
except AttributeError:
    pass
assert getattr(A, "i") == A.i == A().i
name = "ow" + "n"
try:
    setattr(B, name, [name])
    assert False
except AttributeError:
    pass
assert B().own == 2 and getattr(B, "own") == 2
o = B()
o.i = 1
assert o.i == 1 and getattr(A, "i") == A().i

# a field only `self.x = ...` creates is not an attribute of the class; a method of that name is
class Setup:
    declared = None

    def setup(self):
        self.name = "x"
        self.other = 1

class Named(Setup):
    def name(self):
        return "method"

class Grand(Named):
    later = 3

for cls in [Setup, Named, Grand]:
    assert not hasattr(cls, "other") and getattr(cls, "other", "d") == "d"
    try:
        cls.other
        assert False
    except AttributeError:
        pass
    assert hasattr(cls, "declared") and cls.declared is None and getattr(cls, "declared", 1) is None
assert not hasattr(Setup, "name")
for cls in [Named, Grand]:
    assert callable(cls.name) and callable(getattr(cls, "name")) and cls.name(cls()) == "method"
assert Grand.later == 3 and not hasattr(Named, "later")

# setting an attribute on None or a number is an AttributeError (it was a RuntimeError)
for obj in [None, 5, "s"]:
    try:
        obj.control = 1
        assert False
    except AttributeError:
        pass
print("ok")
