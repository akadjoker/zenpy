import mod93_c
W = 2
count = 100
class Box:
    def __init__(self):
        self.v = W * 100
    def get(self):
        return self.v + W
enum Kind { RED, GREEN, BLUE }
def bump():
    global count
    count += 1
    return count
def make():
    return Box().get()
def draw():
    return "b"
def calls_draw():
    return draw()
def tag():
    return "b" + mod93_c.tag()
def kind():
    return Kind.BLUE
