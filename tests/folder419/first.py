OUT = "first"
def answer(): return 7
def max(*a): return "first max"
def set_out(v):
    global OUT
    OUT = v
class Base:
    kind = "first base"
    def who(self): return "first"
_hidden = 1
