class P:
    def init(self, x, y):
        self.x = x
        self.y = y
def run():
    t = 0
    p = P()
    for r in range(20):
        xs = [None] * 200000
        for i in range(200000):
            p.init(i, r)
            xs[i] = p
        t += xs[r].x + len(xs)
    return t
print(run())
