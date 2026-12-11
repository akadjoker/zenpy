# nodes.py: arvore de nos ao estilo Godot por cima do mundo.
from vmath import Vec3, Quat, Transform
from shapes import Capsule
from body import RigidBody, DYNAMIC, KINEMATIC, STATIC

FLOOR_COS = 0.7


class Node:
    def __init__(self, name):
        self.name = name
        self.children = []
        self.parent = None
        self.tree = None
        self.is_ready = False
        self.freed = False
        self.signals = {}

    def add_child(self, n):
        n.parent = self
        self.children.append(n)
        if self.tree is not None:
            n.enter_tree(self.tree)
        return n

    def remove_child(self, n):
        self.children = [c for c in self.children if c is not n]
        n.parent = None

    def enter_tree(self, tree):
        self.tree = tree
        self._enter_tree()
        for c in list(self.children):
            c.enter_tree(tree)
        if not self.is_ready:
            self.is_ready = True
            self._ready()

    def exit_tree(self):
        for c in list(self.children):
            c.exit_tree()
        self._exit_tree()
        self.tree = None

    def _enter_tree(self):
        pass

    def _exit_tree(self):
        pass

    def _ready(self):
        pass

    def _physics_process(self, dt):
        pass

    def _after_physics(self, dt):
        pass

    def get_node(self, path):
        n = self
        for part in path.split("/"):
            if part == "" or part == ".":
                continue
            if part == "..":
                n = n.parent
                continue
            found = None
            for c in n.children:
                if c.name == part:
                    found = c
                    break
            if found is None:
                return None
            n = found
        return n

    def get_path(self):
        if self.parent is None:
            return "/" + self.name
        return self.parent.get_path() + "/" + self.name

    def walk(self):
        yield self
        for c in list(self.children):
            for n in c.walk():
                yield n

    def connect(self, signal, fn):
        if signal in self.signals:
            self.signals[signal].append(fn)
        else:
            self.signals[signal] = [fn]

    def emit(self, signal, *args):
        if signal not in self.signals:
            return 0
        fns = list(self.signals[signal])
        for fn in fns:
            fn(*args)
        return len(fns)

    def queue_free(self):
        if self.tree is not None and not self.freed:
            self.freed = True
            self.tree.free_queue.append(self)

    def world(self):
        return self.tree.world


class SceneTree:
    def __init__(self, world):
        self.world = world
        self.root = Node("root")
        self.free_queue = []
        self.frame = 0
        self.freed_count = 0
        self.root.enter_tree(self)
        world.connect_begin(self.on_contact_begin)
        world.connect_end(self.on_contact_end)

    def on_contact_begin(self, a, b):
        if a.node is not None:
            a.node.emit("body_entered", b)
        if b.node is not None:
            b.node.emit("body_entered", a)

    def on_contact_end(self, a, b):
        if a.node is not None:
            a.node.emit("body_exited", b)
        if b.node is not None:
            b.node.emit("body_exited", a)

    def physics_frame(self, dt):
        for n in list(self.root.walk()):
            if not n.freed:
                n._physics_process(dt)
        self.world.step(dt)
        for n in list(self.root.walk()):
            if not n.freed:
                n._after_physics(dt)
        q = self.free_queue
        self.free_queue = []
        for n in q:
            if n.parent is not None:
                n.parent.remove_child(n)
            n.exit_tree()
            self.freed_count += 1
        self.frame += 1

    def count_nodes(self):
        c = 0
        for n in self.root.walk():
            c += 1
        return c


class RigidBody3D(Node):
    def __init__(self, name, shape, pos, density=1.0, body_type=DYNAMIC):
        super().__init__(name)
        self.shape = shape
        self.position = pos.copy()
        self.rotation = Quat()
        self.linear_velocity = Vec3()
        self.density = density
        self.body_type = body_type
        self.body = None
        self.friction = 0.5
        self.restitution = 0.1

    def _enter_tree(self):
        b = RigidBody(self.shape, self.position, self.rotation, self.body_type, self.density)
        b.name = self.name
        b.friction = self.friction
        b.restitution = self.restitution
        b.vel = self.linear_velocity.copy()
        b.node = self
        self.body = b
        self.tree.world.add_body(b)

    def _exit_tree(self):
        if self.body is not None:
            self.tree.world.remove_body(self.body)

    def _after_physics(self, dt):
        b = self.body
        self.position = b.pos
        self.rotation = b.rot
        self.linear_velocity = b.vel

    def apply_impulse(self, imp):
        self.body.apply_central_impulse(imp)
        self.body.wake()


class StaticBody3D(RigidBody3D):
    def __init__(self, name, shape, pos, rot=None):
        super().__init__(name, shape, pos, 1.0, STATIC)
        if rot is not None:
            self.rotation = rot


class Area3D(Node):
    def __init__(self, name, shape, pos):
        super().__init__(name)
        self.shape = shape
        self.position = pos.copy()
        self.inside = set()
        self.entered_total = 0
        self.exited_total = 0

    def _after_physics(self, dt):
        w = self.tree.world
        found = set()
        for b in w.query_shape(self.shape, Transform(self.position)):
            if b.body_type != STATIC:
                found.add(b.id)
        for bid in sorted(found - self.inside):
            self.entered_total += 1
            self.emit("body_entered", w.body(bid))
        for bid in sorted(self.inside - found):
            self.exited_total += 1
            self.emit("body_exited", bid)
        self.inside = found


class CharacterBody3D(Node):
    def __init__(self, name, radius, half_height, pos):
        super().__init__(name)
        self.shape = Capsule(radius, half_height)
        self.position = pos.copy()
        self.velocity = Vec3()
        self.on_floor = False
        self.floor_normal = Vec3(0.0, 1.0, 0.0)
        self.step_height = 0.35
        self.snap = 0.2
        self.body = None
        self.steps_climbed = 0
        self.slides = 0

    def _enter_tree(self):
        b = RigidBody(self.shape, self.position, None, KINEMATIC)
        b.name = self.name
        b.node = self
        self.body = b
        self.tree.world.add_body(b)

    def _exit_tree(self):
        self.tree.world.remove_body(self.body)

    def collide_at(self, pos):
        return self.tree.world.contacts_for(self.shape, Transform(pos), self.body)

    def depenetrate(self, pos, vel):
        # empurra a capsula para fora do que toca; devolve [pos, vel, tocou_parede]
        wall = False
        for it in range(4):
            deepest = None
            for c in self.collide_at(pos):
                p = c[1]
                if p.sep < -1e-4 and (deepest is None or p.sep < deepest[1].sep):
                    deepest = c
            if deepest is None:
                break
            p = deepest[1]
            n = -p.normal
            pos = pos + n * (-p.sep)
            if n.y > FLOOR_COS:
                self.on_floor = True
                self.floor_normal = n
            elif abs(n.y) < 0.3:
                wall = True
            vn = vel.dot(n)
            if vn < 0.0:
                vel = vel - n * vn
                self.slides += 1
        return [pos, vel, wall]

    def move_and_slide(self, dt):
        start = self.position
        was_on_floor = self.on_floor
        self.on_floor = False
        vel = self.velocity
        motion = vel * dt
        r = self.depenetrate(start + motion, vel)
        pos = r[0]
        vel = r[1]
        # degrau: se bateu numa parede no chao, tenta por cima
        if r[2] and was_on_floor:
            up = Vec3(0.0, self.step_height, 0.0)
            horiz = Vec3(motion.x, 0.0, motion.z)
            high = start + up + horiz
            if not self.collide_hits(high):
                down = self.tree.world.raycast(high, Vec3(0.0, -1.0, 0.0), self.step_height + 1.0, self.body)
                foot = self.shape.half_height + self.shape.radius
                if down is not None and down[1] < self.step_height + foot + 0.05 and down[3].y > FLOOR_COS:
                    pos = Vec3(high.x, high.y - (down[1] - foot), high.z)
                    vel = Vec3(self.velocity.x, 0.0, self.velocity.z)
                    self.on_floor = True
                    self.steps_climbed += 1
        # agarra ao chao a descer rampas
        if was_on_floor and not self.on_floor and vel.y <= 0.0:
            foot = self.shape.half_height + self.shape.radius
            down = self.tree.world.raycast(pos, Vec3(0.0, -1.0, 0.0), foot + self.snap, self.body)
            if down is not None and down[3].y > FLOOR_COS:
                pos = Vec3(pos.x, pos.y - (down[1] - foot), pos.z)
                self.on_floor = True
                self.floor_normal = down[3]
                vel = Vec3(vel.x, 0.0, vel.z)
        self.position = pos
        self.velocity = vel
        b = self.body
        b.vel = (pos - b.pos) * (1.0 / dt)
        return self.on_floor

    def collide_hits(self, pos):
        for c in self.collide_at(pos):
            if c[1].sep < -1e-3:
                return True
        return False
