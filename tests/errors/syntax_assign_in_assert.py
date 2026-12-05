# expect: '=' cannot assign here
class C: pass
a = C()
assert a.n = 5
