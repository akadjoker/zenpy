# expect: '=' cannot assign here
class C: pass
a = C(); a.n = 1
if a.n = 5: pass
