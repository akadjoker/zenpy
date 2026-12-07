# A class that extends a class imported in the same file (the compiler cannot know the parent's field slots): its
# fields used to be written over the parent's, and values came out wrong with no error.
from mod181_base import Node, Fail
import mod181_base
from mod181_child import Tank

class Car(Node):
    speed = 3.5          # overrides the parent's class variable
    gears = [1, 2]       # new one
    label = "car"

    def __init__(self):
        super().__init__(20)
        self.fuel = 100
        self.x, self.y = 1.5, 2.5
        self.odo = [0, 0]

    def drive(self):
        self.fuel -= 1
        self.x += self.y
        self.odo[1] += 3
        cb = self.tick
        cb()
        self.a = self.a + 1
        return [self.fuel, self.x, self.odo, self.hits, self.a, self.b]

c = Car()
assert c.drive() == [99, 4.0, [0, 3], 1, 21, 21]
assert c.describe() == ["node", 3.5, 21, 21]
assert c.log == [20] and c.gears == [1, 2] and c.label == "car"
assert Car.speed == 3.5 and Car.kind == "node" and Node.speed == 1.0 and Node().describe() == ["node", 1.0, 10, 11]
assert isinstance(c, Node)
del c.fuel
assert not hasattr(c, "fuel")

class Sports(Car):
    label = "sports"

    def boost(self):
        self.nitro = self.a * 2
        return [self.nitro, self.x, self.fuel, self.label, self.speed, self.kind]

s = Sports()
assert s.boost() == [40, 1.5, 100, "sports", 3.5, "node"]
assert s.drive()[:3] == [99, 4.0, [0, 3]]

t = Tank()
assert t.hit() == 4 and t.a == 110 and t.b == 11 and t.tick() == 1 and t.describe() == ["node", 1.0, 110, 11]

Alias = mod181_base.Node
class Viaalias(Alias):
    def go(self):
        self.z = 7
        return [self.a, self.b, self.z, self.tick()]

assert Viaalias(1).go() == [1, 2, 7, 1]

class Worse(Fail):
    def __init__(self):
        super().__init__(7)
        self.extra = "e"

try:
    raise Worse()
except Fail as err:
    assert err.code == 7 and err.extra == "e" and str(err) == "code 7"

def typed(n: Car):
    n.fuel = 5
    n.fuel += 1
    return [n.fuel, n.a, n.x]

assert typed(Car()) == [6, 20, 1.5]

# a class of this file has the name before the import rebinds it
class Same:
    def __init__(self):
        self.only = 1

from mod181_base import Same

class Child(Same):
    def more(self):
        self.third = 3
        return self.read() + [self.third]

assert Child().more() == ["mod", "mod2", 3]
print("ok")
