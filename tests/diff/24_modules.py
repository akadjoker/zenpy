# modules: assigning attributes (bug 10), import ... as
import dmod_a
import dmod_a as da
from dmod_a import scaled
from dmod_a import scaled as sc, NAME
import dmod_b
print(dmod_a.SCALE, da.SCALE, scaled(3), sc(4), NAME)
print(dmod_a.call_helper())
def mine(): return "mine"
dmod_a.helper = mine
print(dmod_a.call_helper(), da.helper())
dmod_a.SCALE = 5
print(dmod_a.scaled(2), scaled(2), da.SCALE)
print(dmod_b.twice(3))
dmod_b.dmod_a.SCALE = 7
print(dmod_a.SCALE, dmod_b.twice(1))
dmod_a.NAME = "changed"
print(dmod_a.NAME, NAME, da.NAME)
dmod_a.extra = 11
print(dmod_a.extra, da.extra)
dmod_a.SCALE += 1
print(dmod_a.SCALE)
dmod_a.items.append(1)
dmod_a.items += [2]
print(dmod_a.items, da.items)
print(dmod_b.bump(), dmod_b.bump(), dmod_b.state["n"])
c = dmod_a.make_counter()
print(c(), c())
def local_import():
    import dmod_a as inner
    from dmod_a import line
    return [inner.SCALE, line(1)]
print(local_import())
SCALE = 100
print(dmod_a.scaled(1), SCALE)
def line(a): return "local line"
print(line(1), dmod_a.line(1))
f = dmod_a.scaled
dmod_a.scaled = lambda x: -x
print(f(1), dmod_a.scaled(1), dmod_b.twice(2))
print(hasattr(dmod_a, "SCALE"), hasattr(dmod_a, "nothing"))
print(getattr(dmod_a, "SCALE"), getattr(dmod_a, "nothing", "d"))
setattr(dmod_a, "SCALE", 42)
print(dmod_a.SCALE)
print(dmod_a.__name__, __name__)
mods = [dmod_a, dmod_b]
print(mods[0].SCALE, mods[1].state["n"])
def use(m): return m.line(1, c=8)
print(use(dmod_a), use(da))
import math
import math as m2
from math import sqrt, floor as fl
print(math.floor(2.5), m2.ceil(2.5), sqrt(16), fl(-1.5))
print(math.pi > 3, m2.e > 2)
from dmod_a import Fig
print(Fig().line(0, 0, 0, 0, z=3))
class Fig2(Fig):
    def extra(self): return self.line(0, 0, 0, 0, width=4)
print(Fig2().extra())
class Fig3(dmod_a.Fig):
    def area(self, w=1, h=2): return dmod_a.Fig.area(self, w=w, h=h) + 1
print(Fig3().area(h=5))
try:
    import nao_existe
except ImportError as e:
    print(type(e).__name__, e)
try:
    from dmod_a import nao_ha
except ImportError as e:
    print("ImportError")
try:
    dmod_a.nao_ha
except AttributeError as e:
    print(e)
