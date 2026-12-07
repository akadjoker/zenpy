# The script the chaos of a long session attaches, and reloads: copied as chaos_v0.py to chaos_v9.py.


class Ticker(Node):
    def _ready(self):
        self.count = 0
        self.total = 0
        self.seen = []

    def _process(self, delta):
        self.count += 1
        if self.count % 500 == 0:
            self.seen = (self.seen + [self.count])[-20:]
            raise ValueError("chaos %d" % self.count)
        self.total += self.count % 7


class Spark(Node3D):
    def _ready(self):
        self.age = 0

    def _process(self, delta):
        self.age += 1


def descend(n, trail):
    if n == 0:
        return len(trail)
    if n % 90 == 0:
        trail = trail + [str(n)]
    return descend(n - 1, trail) + 1
