# Value types, the deterministic generator and the world state of the fake engine. Runs the same under CPython and zenpy.
import math

class Rng:
    def __init__(self, seed):
        self.state = (seed * 7919 + 12345) % 2147483646 + 1

    def next(self):
        self.state = (self.state * 48271) % 2147483647
        return self.state

    def random(self):
        return (self.next() - 1) / 2147483646.0

    def randint(self, a, b):
        return a + self.next() % (b - a + 1)

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def chance(self, p):
        return self.random() < p

    def choice(self, items):
        return items[self.next() % len(items)]

class World:
    def __init__(self):
        self.trace = False
        self.frame = 0
        self.delta = 1.0 / 60.0
        self.time_scale = 1.0
        self.rng = Rng(1)
        self.uid = 0
        self.root = None
        self.tree = None
        self.current_scene = None
        self.pending_scene = None
        self.free_queue = []
        self.timers = []
        self.scripts = {}
        self.script_vars = {}
        self.scenes = {}
        self.counts = {}
        self.errors = []

    def next_uid(self):
        self.uid += 1
        return self.uid

    def count(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1

W = World()

class Vec2:
    def __init__(self, x=0.0, y=0.0):
        self.x = float(x)
        self.y = float(y)

    def __add__(self, o):
        return Vec2(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return Vec2(self.x - o.x, self.y - o.y)

    def __mul__(self, o):
        if isinstance(o, Vec2):
            return Vec2(self.x * o.x, self.y * o.y)
        return Vec2(self.x * o, self.y * o)

    def __rmul__(self, o):
        return Vec2(self.x * o, self.y * o)

    def __truediv__(self, s):
        return Vec2(self.x / s, self.y / s)

    def __neg__(self):
        return Vec2(-self.x, -self.y)

    def __eq__(self, o):
        return isinstance(o, Vec2) and self.x == o.x and self.y == o.y

    def length(self):
        return math.sqrt(self.x * self.x + self.y * self.y)

    def length_sq(self):
        return self.x * self.x + self.y * self.y

    def normalized(self):
        n = self.length()
        if n == 0.0:
            return Vec2()
        return Vec2(self.x / n, self.y / n)

    def dot(self, o):
        return self.x * o.x + self.y * o.y

    def cross(self, o):
        return self.x * o.y - self.y * o.x

    def distance(self, o):
        return (self - o).length()

    def distance_sq(self, o):
        return (self - o).length_sq()

    def lerp(self, o, t):
        return Vec2(self.x + (o.x - self.x) * t, self.y + (o.y - self.y) * t)

    def abs(self):
        return Vec2(abs(self.x), abs(self.y))

    def with_x(self, x):
        return Vec2(x, self.y)

    def with_y(self, y):
        return Vec2(self.x, y)

    def to_list(self):
        return [self.x, self.y]

class Vec3:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    def __add__(self, o):
        return Vec3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return Vec3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, o):
        if isinstance(o, Vec3):
            return Vec3(self.x * o.x, self.y * o.y, self.z * o.z)
        return Vec3(self.x * o, self.y * o, self.z * o)

    def __rmul__(self, o):
        return Vec3(self.x * o, self.y * o, self.z * o)

    def __truediv__(self, s):
        return Vec3(self.x / s, self.y / s, self.z / s)

    def __neg__(self):
        return Vec3(-self.x, -self.y, -self.z)

    def __eq__(self, o):
        return isinstance(o, Vec3) and self.x == o.x and self.y == o.y and self.z == o.z

    def length(self):
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)

    def length_sq(self):
        return self.x * self.x + self.y * self.y + self.z * self.z

    def normalized(self):
        n = self.length()
        if n == 0.0:
            return Vec3()
        return Vec3(self.x / n, self.y / n, self.z / n)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return Vec3(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)

    def distance(self, o):
        return (self - o).length()

    def distance_sq(self, o):
        return (self - o).length_sq()

    def lerp(self, o, t):
        return Vec3(self.x + (o.x - self.x) * t, self.y + (o.y - self.y) * t, self.z + (o.z - self.z) * t)

    def abs(self):
        return Vec3(abs(self.x), abs(self.y), abs(self.z))

    def with_x(self, x):
        return Vec3(x, self.y, self.z)

    def with_y(self, y):
        return Vec3(self.x, y, self.z)

    def with_z(self, z):
        return Vec3(self.x, self.y, z)

    def to_list(self):
        return [self.x, self.y, self.z]

class Vec4:
    def __init__(self, x=0.0, y=0.0, z=0.0, w=0.0):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
        self.w = float(w)

class Quat:
    def __init__(self, x=0.0, y=0.0, z=0.0, w=1.0):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
        self.w = float(w)

class Color:
    def __init__(self, r=0.0, g=0.0, b=0.0, a=1.0):
        self.r = float(r)
        self.g = float(g)
        self.b = float(b)
        self.a = float(a)

class Aabb:
    def __init__(self, lo=None, hi=None):
        self.min = lo if lo is not None else Vec3(-0.5, -0.5, -0.5)
        self.max = hi if hi is not None else Vec3(0.5, 0.5, 0.5)

class Ray:
    def __init__(self, origin, direction):
        self.origin = origin
        self.direction = direction

class RayHit:
    def __init__(self, node, position, normal, distance):
        self.node = node
        self.position = position
        self.normal = normal
        self.distance = distance
        self.triangle = -1
        self.surface = -1
        self.material = ""
        self.shape = None

class InputEvent:
    def __init__(self, kind):
        self.type = kind
        self.pressed = False
        self.echo = False
        self.key = 0
        self.scancode = 0
        self.modifiers = 0
        self.position = Vec2(640, 360)
        self.relative = Vec2()
        self.button = 0
        self.button_mask = 0
        self.wheel = Vec2()
        self.codepoint = 0
        self.touch_id = 0
        self.pressure = 0.0
        self.action = ""
        self.strength = 0.0
        self.device = 0
        self.axis = 0
        self.axis_value = 0.0

    def is_action(self, action):
        return self.action == action

    def is_action_pressed(self, action):
        return self.action == action and self.pressed

    def is_action_released(self, action):
        return self.action == action and not self.pressed

    def get_action_strength(self, action):
        return self.strength if self.action == action else 0.0
