class A: pass
a = A()
a.x = 1
setattr(a, "y", 2)
print(a.x, getattr(a, "y"))
del a.x
print(hasattr(a, "x"))
