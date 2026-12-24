class C:
    a = 1
print(hasattr(C(), "a"), hasattr(C(), "b"), getattr(C(), "b", 5), getattr(C(), "a"))
