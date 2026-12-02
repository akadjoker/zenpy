import mod93_c
W = 1
count = 0
class Box:
    def __init__(self):
        self.v = W * 10
    def get(self):
        return self.v + W
enum Kind { RED, GREEN }
def bump():
    global count
    count += 1
    return count
def make():
    return Box().get()
def draw():
    return "a"
def calls_draw():
    return draw()
def tag():
    return "a" + mod93_c.tag()
def kind():
    return Kind.GREEN
