class P:
    def __init__(self, x, y):
        self.x = x
        self.y = y
def run():
    t = 0
    for r in range(20):
        xs = []
        for i in range(200000):
            xs.append(P(i, r))
        t += xs[r].x + len(xs)
    return t
print(run())
