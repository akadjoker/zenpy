# comparisons with a number constant too big for the immediate branch on it directly
class V:
    def __init__(s, v): s.v = v
    def __lt__(s, o): return s.v < o
    def __le__(s, o): return s.v <= o
    def __gt__(s, o): return s.v > o
    def __ge__(s, o): return s.v >= o
def f(x):
    r = []
    if x < 0.5: r.append("lt")
    if x <= 0.5: r.append("le")
    if x > 0.5: r.append("gt")
    if x >= 0.5: r.append("ge")
    if x < 1000: r.append("lti")
    if x >= 1000: r.append("gei")
    if x > 0.5 and x < 7.5: r.append("band")
    while x > 100000:
        x = x - 50000
    return r

expected = [['lt', 'le', 'lti'], ['gt', 'ge', 'lti', 'band'], ['le', 'ge', 'lti'], ['lt', 'le', 'lti'], ['gt', 'ge', 'lti', 'band'], ['lt', 'le', 'lti'], ['gt', 'ge', 'lti', 'band'], ['gt', 'ge', 'lti'], ['gt', 'ge', 'gei'], ['gt', 'ge', 'lti'], ['gt', 'ge', 'gei'], ['gt', 'ge', 'gei'], ['gt', 'ge', 'lti', 'band']]
values = (0, 1, 0.5, 0.25, 0.75, -3, 7, 8.0, 1000, 999, 1000.5, 250000, True)
for i in range(len(values)):
    assert f(values[i]) == expected[i]
assert f(V(0.5)) == ['le', 'ge', 'lti']
assert f(V(1)) == ['gt', 'ge', 'lti', 'band']
try:
    f("a")
    assert False
except TypeError:
    pass
try:
    f(None)
    assert False
except TypeError:
    pass

def g(n):
    i = 0
    while i < 5000000.5:
        i += 2500000
    return i

assert g(0) == 7500000
