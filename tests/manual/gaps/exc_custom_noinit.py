class E(ValueError):
    def __init__(self, a, b):
        self.a = a
try:
    raise E(1, 2)
except ValueError as e:
    print(e, e.a)
