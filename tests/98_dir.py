# dir(obj): the sorted names of a module, a class or an instance
import math

names = dir(math)
assert 'sqrt' in names and 'pi' in names and names == sorted(names), names

class A:
    def __init__(self):
        self.x = 1
        self.y = 2
    def m(self):
        return 1

class B(A):
    def n(self):
        return 2

assert dir(A()) == ['__init__', 'm', 'x', 'y']
assert dir(A) == ['__init__', 'm', 'x', 'y']
names = dir(B())
assert 'm' in names and 'n' in names and 'x' in names, names
assert names == sorted(names)

try:
    dir(1)
    assert False, "dir(1) must raise"
except Exception as e:
    assert 'dir()' in str(e) and 'int' in str(e), str(e)
print("dir OK")
