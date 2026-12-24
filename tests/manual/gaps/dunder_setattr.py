class C:
    def __setattr__(self, n, v):
        print("set", n)
c = C()
c.x = 1
