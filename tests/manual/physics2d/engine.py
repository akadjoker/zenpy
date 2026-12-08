# A small 2D game engine on top of physics.py-style code: scene tree, signals, tweens,
# coroutines, state machines, timers, events, save/load. Ordinary Python; runs under CPython
# and zen, the printed trace must match.
import math
import json


# ---------------------------------------------------------------- math

class V:
    def __init__(self, x=0.0, y=0.0):
        self.x = x
        self.y = y

    def __add__(self, o):
        return V(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return V(self.x - o.x, self.y - o.y)

    def __mul__(self, s):
        return V(self.x * s, self.y * s)

    def __eq__(self, o):
        return self.x == o.x and self.y == o.y

    def __repr__(self):
        return "(%.3f, %.3f)" % (self.x, self.y)

    def rotated(self, a):
        c, s = math.cos(a), math.sin(a)
        return V(self.x * c - self.y * s, self.x * s + self.y * c)

    def length(self):
        return math.hypot(self.x, self.y)

    def lerp(self, o, t):
        return V(self.x + (o.x - self.x) * t, self.y + (o.y - self.y) * t)


class Transform:
    def __init__(self, pos=None, rot=0.0, scale=1.0):
        self.pos = pos if pos is not None else V()
        self.rot = rot
        self.scale = scale

    def apply(self, p):
        return (p * self.scale).rotated(self.rot) + self.pos

    def combine(self, child):
        return Transform(self.apply(child.pos), self.rot + child.rot, self.scale * child.scale)


# ---------------------------------------------------------------- signals

class Signal:
    def __init__(self, name):
        self.name = name
        self.slots = []

    def connect(self, fn, bound=(), once=False):
        self.slots.append([fn, bound, once])
        return len(self.slots) - 1

    def disconnect(self, fn):
        self.slots = [s for s in self.slots if s[0] is not fn]

    def emit(self, *args, **kwargs):
        fired = 0
        for slot in list(self.slots):
            fn, bound, once = slot
            fn(*(list(bound) + list(args)), **kwargs)
            fired += 1
            if once:
                self.slots.remove(slot)
        return fired


# ---------------------------------------------------------------- easing / tweens

def linear(t):
    return t


def ease_in_quad(t):
    return t * t


def ease_out_quad(t):
    return 1 - (1 - t) * (1 - t)


def ease_in_out_cubic(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_bounce(t):
    n1, d1 = 7.5625, 2.75
    if t < 1 / d1:
        return n1 * t * t
    elif t < 2 / d1:
        t -= 1.5 / d1
        return n1 * t * t + 0.75
    elif t < 2.5 / d1:
        t -= 2.25 / d1
        return n1 * t * t + 0.9375
    t -= 2.625 / d1
    return n1 * t * t + 0.984375


EASINGS = {f.__name__: f for f in (linear, ease_in_quad, ease_out_quad, ease_in_out_cubic, ease_out_bounce)}


class Tween:
    def __init__(self, target, attr, start, end, duration, easing="linear", loops=1):
        self.target = target
        self.attr = attr
        self.start = start
        self.end = end
        self.duration = duration
        self.easing = EASINGS[easing]
        self.loops = loops
        self.elapsed = 0.0
        self.finished = Signal("finished")
        self.done = False

    def step(self, dt):
        if self.done:
            return
        self.elapsed += dt
        t = min(self.elapsed / self.duration, 1.0)
        k = self.easing(t)
        if isinstance(self.start, V):
            value = self.start.lerp(self.end, k)
        else:
            value = self.start + (self.end - self.start) * k
        setattr(self.target, self.attr, value)
        if t >= 1.0:
            self.loops -= 1
            if self.loops > 0:
                self.elapsed = 0.0
                self.start, self.end = self.end, self.start
            else:
                self.done = True
                self.finished.emit(self)


# ---------------------------------------------------------------- scene tree

NODE_COUNT = [0]


class Node:
    def __init__(self, name, **props):
        NODE_COUNT[0] += 1
        self.name = name
        self.parent = None
        self.children = []
        self.local = Transform()
        self.groups = set()
        self.alive = True
        self.tree_entered = Signal("tree_entered")
        self.tree_exited = Signal("tree_exited")
        for k, v in props.items():
            setattr(self, k, v)

    def add(self, child):
        if child.parent is not None:
            child.parent.children.remove(child)
        child.parent = self
        self.children.append(child)
        child.tree_entered.emit(child)
        return child

    def remove(self):
        if self.parent:
            self.parent.children.remove(self)
            self.parent = None
        self.alive = False
        self.tree_exited.emit(self)

    def path(self):
        parts = []
        n = self
        while n is not None:
            parts.append(n.name)
            n = n.parent
        return "/" + "/".join(reversed(parts))

    def world(self):
        if self.parent is None:
            return self.local
        return self.parent.world().combine(self.local)

    def walk(self, depth=0):
        yield (self, depth)
        for c in self.children:
            for item in c.walk(depth + 1):
                yield item

    def find(self, name):
        for n, _ in self.walk():
            if n.name == name:
                return n
        return None

    def update(self, dt):
        pass

    def to_dict(self):
        d = {"type": type(self).__name__, "name": self.name,
             "pos": [round(self.local.pos.x, 6), round(self.local.pos.y, 6)],
             "rot": round(self.local.rot, 6), "groups": sorted(self.groups)}
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d

    def __repr__(self):
        return f"<{type(self).__name__} {self.path()}>"


class Sprite(Node):
    def __init__(self, name, frame=0, **props):
        super().__init__(name, **props)
        self.frame = frame
        self.opacity = 1.0

    def update(self, dt):
        self.frame = (self.frame + 1) % 8


class Timer(Node):
    def __init__(self, name, wait, repeat=True):
        super().__init__(name)
        self.wait = wait
        self.left = wait
        self.repeat = repeat
        self.timeout = Signal("timeout")
        self.fired = 0

    def update(self, dt):
        if self.left <= 0:
            return
        self.left -= dt
        if self.left <= 1e-9:
            self.fired += 1
            self.timeout.emit(self.fired)
            if self.repeat:
                self.left += self.wait


class StateMachine:
    def __init__(self, owner, initial):
        self.owner = owner
        self.state = None
        self.history = []
        self.change(initial)

    def change(self, name):
        if self.state == name:
            return False
        exit_fn = getattr(self.owner, "exit_" + self.state, None) if self.state else None
        if exit_fn:
            exit_fn()
        self.history.append(name)
        self.state = name
        enter = getattr(self.owner, "enter_" + name, None)
        if enter is not None:
            enter()
        return True

    def update(self, dt):
        fn = getattr(self.owner, "state_" + self.state)
        nxt = fn(dt)
        if nxt:
            self.change(nxt)


class Enemy(Sprite):
    def __init__(self, name, x, y, hp=3):
        super().__init__(name)
        self.local.pos = V(x, y)
        self.hp = hp
        self.target = None
        self.idle_time = 0.0
        self.log = []
        self.fsm = StateMachine(self, "idle")
        self.groups.add("enemies")

    def enter_idle(self):
        self.idle_time = 0.0
        self.log.append("idle")

    def state_idle(self, dt):
        self.idle_time += dt
        if self.target and (self.target.local.pos - self.local.pos).length() < 6.0:
            return "chase"
        if self.idle_time > 1.0:
            return "patrol"

    def enter_patrol(self):
        self.log.append("patrol")

    def state_patrol(self, dt):
        self.local.pos = self.local.pos + V(math.sin(self.local.rot), 0.0) * dt
        self.local.rot += dt
        if self.target and (self.target.local.pos - self.local.pos).length() < 6.0:
            return "chase"

    def exit_patrol(self):
        self.log.append("/patrol")

    def enter_chase(self):
        self.log.append("chase")

    def state_chase(self, dt):
        d = self.target.local.pos - self.local.pos
        dist = d.length()
        if dist > 9.0:
            return "idle"
        if dist > 0.5:
            self.local.pos = self.local.pos + d * (2.0 * dt / dist)
        else:
            return "attack"

    def enter_attack(self):
        self.log.append("attack")
        self.target.hit(1)

    def state_attack(self, dt):
        return "chase"

    def update(self, dt):
        super().update(dt)
        self.fsm.update(dt)


class Player(Sprite):
    def __init__(self, name):
        super().__init__(name)
        self.hp = 10
        self.died = Signal("died")
        self.damaged = Signal("damaged")
        self.inventory = {}

    def hit(self, n):
        if self.hp <= 0:
            return
        self.hp -= n
        self.damaged.emit(n, hp=self.hp)
        if self.hp <= 0:
            self.died.emit()

    def pick(self, item, qty=1):
        self.inventory[item] = self.inventory.get(item, 0) + qty


# ---------------------------------------------------------------- coroutines

def wait(seconds):
    # yields the time left until it reaches zero; resumed with dt via send()
    left = seconds
    while left > 0:
        dt = yield left
        left -= dt
    return seconds


def cutscene(player, log, clock, results):
    log.append("cutscene start")
    left = 0.5
    while left > 0:
        yield left
        left -= clock.dt
    log.append(f"waited {round(0.5 - left, 3)}")
    for i in range(3):
        player.local.pos = player.local.pos + V(1.0, 0.0)
        left = 0.25
        while left > 0:
            yield left
            left -= clock.dt
        log.append(f"step {i} at {player.local.pos}")
    log.append("cutscene end")
    results["cutscene"] = len(log)


class Scheduler:
    def __init__(self):
        self.tasks = []
        self.results = {}
        self.dt = 0.0

    def start(self, name, gen):
        next(gen)
        self.tasks.append((name, gen))

    def step(self, dt):
        self.dt = dt
        alive = []
        for name, gen in self.tasks:
            try:
                next(gen)
                alive.append((name, gen))
            except StopIteration:
                self.results.setdefault(name, None)
        self.tasks = alive


# ---------------------------------------------------------------- events

class EventQueue:
    def __init__(self):
        self.queue = []
        self.handlers = {}
        self.seq = 0

    def on(self, kind, fn):
        self.handlers.setdefault(kind, []).append(fn)

    def post(self, kind, when, **data):
        self.seq += 1
        self.queue.append((when, self.seq, kind, data))
        self.queue.sort(key=lambda e: (e[0], e[1]))

    def dispatch(self, now):
        n = 0
        while self.queue and self.queue[0][0] <= now:
            when, seq, kind, data = self.queue.pop(0)
            for fn in self.handlers.get(kind, []):
                fn(**data)
                n += 1
        return n


# ---------------------------------------------------------------- game

class Game:
    def __init__(self):
        self.root = Node("root")
        self.time = 0.0
        self.frame = 0
        self.tweens = []
        self.sched = Scheduler()
        self.events = EventQueue()
        self.log = []
        self.score = 0
        self.spawned = 0

    def tween(self, *args, **kwargs):
        t = Tween(*args, **kwargs)
        self.tweens.append(t)
        return t

    def setup(self):
        world = self.root.add(Node("world"))
        ui = self.root.add(Node("ui", visible=True))
        self.player = world.add(Player("player"))
        self.player.local.pos = V(0.0, 0.0)
        hand = self.player.add(Node("hand"))
        hand.local.pos = V(0.5, 0.0)
        sword = hand.add(Sprite("sword"))
        sword.local.pos = V(0.3, 0.1)
        sword.local.rot = 0.25
        self.hud = ui.add(Sprite("hud"))

        log = self.log
        counts = {"damage": 0}

        def on_damage(n, hp=None):
            counts["damage"] += n
            log.append(f"damage {n} hp={hp}")

        self.player.damaged.connect(on_damage)
        self.player.died.connect(lambda: log.append("player died"), once=True)
        self.counts = counts

        spawner = world.add(Timer("spawner", 0.4))

        def spawn(n):
            if self.spawned >= 12:
                return
            k = self.spawned
            self.spawned += 1
            ang = k * 2.399963
            e = world.add(Enemy(f"enemy{k}", math.cos(ang) * (4 + k % 5), math.sin(ang) * (4 + k % 5), hp=1 + k % 3))
            e.target = self.player
            e.tree_exited.connect(self.on_enemy_gone)
            self.tween(e, "opacity", 0.0, 1.0, 0.3, easing="ease_out_quad")

        spawner.timeout.connect(spawn)

        self.tween(self.hud, "opacity", 1.0, 0.2, 0.7, easing="ease_in_out_cubic", loops=4)
        self.tween(sword.local, "rot", 0.25, -1.2, 0.35, easing="ease_out_bounce", loops=6)
        drift = self.tween(world.local, "pos", V(0.0, 0.0), V(3.0, -1.0), 2.0)
        drift.finished.connect(lambda tw: log.append(f"drift done {tw.target.pos}"))

        self.sched.start("cutscene", cutscene(self.player, log, self.sched, self.sched.results))
        for i, item in enumerate(["potion", "key", "potion", "coin", "coin", "coin"]):
            self.events.post("pickup", 0.3 * (i + 1), item=item, qty=i % 2 + 1)
        self.events.post("quake", 1.0, strength=2.5)
        self.events.on("pickup", lambda item, qty: self.player.pick(item, qty))
        self.events.on("pickup", lambda item, qty: log.append(f"picked {qty} {item}"))
        self.events.on("quake", self.on_quake)

    def on_quake(self, strength):
        for n, depth in self.root.walk():
            if isinstance(n, Enemy):
                n.local.pos = n.local.pos * (1.0 + strength * 0.05)
        self.log.append(f"quake {strength}")

    def on_enemy_gone(self, enemy):
        self.score += 10 * enemy.hp + len(enemy.log)
        self.log.append(f"{enemy.name} gone, log={'>'.join(enemy.log[-4:])}")

    def step(self, dt):
        self.frame += 1
        self.time += dt
        for n, _ in list(self.root.walk()):
            if n.alive:
                n.update(dt)
        for t in self.tweens:
            t.step(dt)
        self.tweens = [t for t in self.tweens if not t.done]
        self.sched.step(dt)
        self.events.dispatch(self.time)
        # enemies that reached the player too often are removed
        for e in [n for n, _ in self.root.walk() if isinstance(n, Enemy)]:
            if e.log.count("attack") >= 2:
                e.remove()

    def snapshot(self):
        nodes = [(n.path(), d) for n, d in self.root.walk()]
        enemies = sorted([n for n, _ in self.root.walk() if isinstance(n, Enemy)], key=lambda n: n.name)
        states = {e.name: e.fsm.state for e in enemies}
        sword = self.root.find("sword")
        w = sword.world()
        return len(nodes), states, w


def main():
    g = Game()
    g.setup()
    dt = 1.0 / 30.0
    for i in range(240):
        g.step(dt)
        if g.frame % 40 == 0:
            count, states, w = g.snapshot()
            busy = {s: sum(1 for v in states.values() if v == s) for s in sorted(set(states.values()))}
            print(f"t={g.time:.3f} nodes={count} hp={g.player.hp} score={g.score} states={busy} "
                  f"sword={w.pos!r} rot={w.rot:.4f} hud={g.hud.opacity:.4f} tweens={len(g.tweens)}")
    print("log:")
    for line in g.log:
        print("  " + line)
    print("results", g.sched.results)
    print("inventory", sorted(g.player.inventory.items()))
    print("damage", g.counts, "Node.count", NODE_COUNT[0])
    tree = g.root.to_dict()
    text = json.dumps(tree)
    back = json.loads(text)
    print("json", len(text), back["children"][0]["children"][0]["name"], back == tree)
    for n, d in g.root.walk():
        print("  " * d + repr(n), n.local.pos)


main()
