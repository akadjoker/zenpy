class P:
    def __init__(self, x):
        self.x = x
    def __eq__(self, o):
        return self.x == o.x
    def __hash__(self):
        return self.x
d = {P(1): "a"}
print(d.get(P(1)), P(1) in d, len({P(1), P(1), P(2)}))
