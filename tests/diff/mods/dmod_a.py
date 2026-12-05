SCALE = 2
NAME = "dmod_a"
items = []

def scaled(x):
    return x * SCALE

def helper():
    return "orig"

def call_helper():
    return helper()

class Fig:
    def line(self, x0, y0, x1, y1, width=1, z=0):
        return "width %d z %d" % (width, z)

    def area(self, w=1, h=2):
        return w * 100 + h

def line(a, b=2, c=3):
    return a * 100 + b * 10 + c

def make_counter():
    n = 0
    def inc():
        nonlocal n
        n += 1
        return n
    return inc
