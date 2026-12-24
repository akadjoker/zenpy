class C:
    __slots__ = ("a",)
    def __init__(self): self.a = 1
c = C()
print(c.a)
try:
    c.b = 2
except AttributeError:
    print("AttributeError")
