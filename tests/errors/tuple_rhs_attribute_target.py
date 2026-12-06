# expect: A tuple needs parentheses here
class A:
    def __init__(self):
        self.p = 0
def f(a, x, y):
    a.p = x, y
