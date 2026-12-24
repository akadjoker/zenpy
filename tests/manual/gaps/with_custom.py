class C:
    def __enter__(self): return 1
    def __exit__(self, t, v, tb):
        print("exit", t is None)
        return True
with C() as x:
    raise ValueError("a")
print("after")
