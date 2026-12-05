# expect: '=' cannot assign here
class C: pass
a = C()
print(a.n = 9, a.n)
