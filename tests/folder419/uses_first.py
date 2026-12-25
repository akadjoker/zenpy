def early(): return OUT, answer()
from folder419.first import *
TWICE = OUT * 2
class Child(Base):
    copied = OUT
    def who(self): return "child of " + super().who()
    def names(self): return OUT, [OUT for _ in range(1)], (lambda: OUT)(), eval("OUT + TWICE")
def biggest(): return max(1, 2)
def gen(x=OUT):
    yield x
    yield OUT
def change(v):
    global OUT
    OUT = v
def has_hidden():
    try:
        return _hidden
    except NameError:
        return "no _hidden"
