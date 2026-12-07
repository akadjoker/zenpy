class Node:
    kind = "node"
    speed = 1.0

    def __init__(self, n=10):
        self.a = n
        self.b = n + 1
        self.log = []
        self.hits = 0

    def tick(self):
        self.hits += 1
        self.log.append(self.a)
        return self.hits

    def describe(self):
        return [self.kind, self.speed, self.a, self.b]

class Fail(Exception):
    def __init__(self, code):
        super().__init__("code %d" % code)
        self.code = code

class Same:
    def __init__(self):
        self.first = "mod"
        self.second = "mod2"

    def read(self):
        return [self.first, self.second]
