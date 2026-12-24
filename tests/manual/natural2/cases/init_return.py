class A:
    def __init__(self, v):
        self.v = v
        if not v:
            return
        self.ok = True
print(A(0) is None)
