# main.py: as cenas do motor physics3d. A saida tem de ser igual no CPython e no zen.
#   P3D_LEVEL=small  cenas mais pequenas (GC stress, valgrind)
#   P3D_TIMES=1      mede cada passo do mundo (so para o zen; a saida muda)
import math
import os
from vmath import Vec3, Quat, Transform, quat_axis_angle, fmt_vec, fmt_quat, Hasher
from shapes import Sphere, Box, Capsule, ConvexHull, Heightfield
from body import RigidBody, STATIC, DYNAMIC, KINEMATIC
from narrow import STATS
from joints import BallJoint, HingeJoint, SliderJoint, SpringJoint
from soft import make_jelly, make_cloth
from world import World, load_world
from nodes import Node, SceneTree, RigidBody3D, StaticBody3D, Area3D, CharacterBody3D

LEVEL = os.getenv("P3D_LEVEL") or "normal"
SMALL = LEVEL == "small"
TIMES = os.getenv("P3D_TIMES") == "1"
DT = 1.0 / 60.0


class Rng:
    def __init__(self, seed):
        self.s = seed

    def next_int(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s

    def uniform(self, lo, hi):
        return lo + (hi - lo) * (self.next_int() / 2147483647.0)


class FrameClock:
    # tempos por passo (so com P3D_TIMES=1)
    def __init__(self):
        self.samples = []
        self.gc = []
        self.timer = None
        if TIMES:
            import time
            self.timer = time.perf_counter

    def gc_count(self):
        try:
            return gc_stats()["collections"]
        except NameError:
            return -1

    def run(self, fn, arg):
        if self.timer is None:
            fn(arg)
            return
        g0 = self.gc_count()
        t0 = self.timer()
        fn(arg)
        t1 = self.timer()
        self.samples.append((t1 - t0) * 1000.0)
        self.gc.append(self.gc_count() - g0)

    def report(self, name):
        if self.timer is None or not self.samples:
            return
        xs = sorted(self.samples)
        n = len(xs)
        tot = 0.0
        for x in xs:
            tot += x
        gtot = 0
        gmax = 0
        for g in self.gc:
            gtot += g
            gmax = max(gmax, g)
        p99 = xs[min(n - 1, int(n * 0.99))]
        print(f"times {name:8s} frames {n:4d} median {xs[n // 2]:7.3f} ms  p99 {p99:7.3f} ms  "
              f"worst {xs[n - 1]:7.3f} ms  mean {tot / n:7.3f} ms  gc {gtot} (max {gmax}/frame)")


CLOCK_ALL = FrameClock()


def hash_world(w):
    h = Hasher()
    for bid in sorted(w.bodies):
        b = w.bodies[bid]
        if b.body_type == STATIC:
            continue
        h.feed(f"{bid}|{fmt_vec(b.pos)}|{fmt_quat(b.rot)}|{fmt_vec(b.vel)}|{fmt_vec(b.angvel)}")
    for s in w.softs:
        parts = []
        for i in range(s.count()):
            parts.append(f"{s.x[i]:.6f},{s.y[i]:.6f},{s.z[i]:.6f}")
        h.feed(";".join(parts))
    return h.hexdigest()


def report(name, w, extra=""):
    st = w.stats
    print(f"[{name}] step {w.step_count:4d} hash {hash_world(w)} bodies {len(w.bodies):3d} pairs {st.pairs:3d} "
          f"manifolds {st.manifolds:3d} contacts {st.contacts:3d} islands {st.islands:3d} "
          f"sleeping {st.sleeping:3d}{extra}")


def run_steps(name, w, steps, every, clock, extra_fn=None):
    for i in range(steps):
        clock.run(w.step, DT)
        if w.step_count % every == 0:
            report(name, w, extra_fn() if extra_fn is not None else "")


def add_ground(w, half=12.0):
    g = RigidBody(Box(half, 0.5, half), Vec3(0.0, -0.5, 0.0), body_type=STATIC)
    g.name = "ground"
    g.friction = 0.6
    w.add_body(g)
    return g


def add_box(w, pos, h, rot=None, density=1.0):
    b = RigidBody(Box(h.x, h.y, h.z), pos, rot, DYNAMIC, density)
    w.add_body(b)
    return b


# --- cena 1: pilha e piramide de caixas ---
def scene_stack():
    name = "stack"
    clock = FrameClock()
    w = World()
    add_ground(w)
    n_stack = 4 if SMALL else 8
    for i in range(n_stack):
        rot = quat_axis_angle(Vec3(0.0, 1.0, 0.0), 0.05 * (i % 3))
        add_box(w, Vec3(-3.0, 0.5 + i * 1.0, 0.0), Vec3(0.5, 0.5, 0.5), rot)
    base = 3 if SMALL else 5
    for row in range(base):
        for i in range(base - row):
            x = 2.0 + (i - (base - row - 1) * 0.5) * 1.05
            add_box(w, Vec3(x, 0.5 + row * 1.0, 0.0), Vec3(0.5, 0.5, 0.5))
    steps = 90 if SMALL else 240
    run_steps(name, w, steps, 30, clock)
    # raios contra a pilha
    hits = []
    for k in range(5):
        o = Vec3(-6.0, 0.3 + k * 1.1, 0.1)
        r = w.raycast(o, Vec3(1.0, 0.0, 0.0), 20.0)
        if r is None:
            hits.append("-")
        else:
            hits.append(f"{r[0].id}@{r[1]:.4f}")
    print(f"[{name}] rays {' '.join(hits)}")
    top = w.bodies[n_stack + 1]
    print(f"[{name}] top {fmt_vec(top.pos)} tree depth {w.tree.depth()} reinserts {w.tree.reinserts} "
          f"bad {w.tree.validate()}")
    clock.report(name)
    return clock


def terrain_heights(nx, nz):
    hs = []
    for j in range(nz + 1):
        for i in range(nx + 1):
            hs.append(0.6 * math.sin(i * 0.7) * math.cos(j * 0.5) + 0.25 * math.sin((i + j) * 1.3))
    return hs


def rock_points(rng, r):
    pts = []
    for k in range(9):
        a = rng.uniform(0.0, 6.283)
        b = rng.uniform(-1.2, 1.2)
        rr = r * rng.uniform(0.7, 1.0)
        pts.append(Vec3(rr * math.cos(a) * math.cos(b), rr * math.sin(b), rr * math.sin(a) * math.cos(b)))
    pts.append(pts[0].copy())
    return pts


# --- cena 2: chuva de formas mistas sobre o terreno ---
def scene_rain():
    name = "rain"
    clock = FrameClock()
    w = World()
    w.verify_broadphase = True
    nx = 8 if SMALL else 12
    hf = Heightfield(nx, nx, 1.0, terrain_heights(nx, nx))
    print(f"[{name}] {hf.describe()}")
    ground = RigidBody(hf, pos=Vec3(0.0, 0.0, 0.0), body_type=STATIC)
    w.add_body(ground)
    rng = Rng(7)
    total = 8 if SMALL else 24
    spawned = 0
    steps = 100 if SMALL else 300
    mismatches = 0
    hulls = []
    for i in range(steps):
        if spawned < total and i % 8 == 0:
            kind = spawned % 4
            x = rng.uniform(-3.5, 3.5)
            z = rng.uniform(-3.5, 3.5)
            pos = Vec3(x, 4.0 + rng.uniform(0.0, 1.0), z)
            rot = quat_axis_angle(Vec3(rng.uniform(-1, 1), 1.0, rng.uniform(-1, 1)), rng.uniform(0.0, 3.0))
            if kind == 0:
                shape = Sphere(rng.uniform(0.25, 0.45))
            elif kind == 1:
                shape = Box(rng.uniform(0.2, 0.45), rng.uniform(0.2, 0.45), rng.uniform(0.2, 0.45))
            elif kind == 2:
                shape = Capsule(rng.uniform(0.15, 0.3), rng.uniform(0.2, 0.4))
            else:
                shape = ConvexHull(rock_points(rng, 0.45))
                hulls.append(shape)
            b = RigidBody(shape, pos, rot, DYNAMIC, 1.0)
            b.name = shape.kind
            b.angvel = Vec3(rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(-2, 2))
            w.add_body(b)
            spawned += 1
        clock.run(w.step, DT)
        mismatches += w.stats.broad_mismatch
        if w.step_count % 25 == 0:
            report(name, w, f" mismatch {mismatches}")
    for hshape in hulls[:3]:
        print(f"[{name}] {hshape.describe()}")
    hits = []
    for k in range(9):
        o = Vec3(-3.0 + (k % 3) * 3.0, 8.0, -3.0 + (k // 3) * 3.0)
        r = w.raycast(o, Vec3(0.05, -1.0, 0.02), 20.0)
        if r is None:
            hits.append("-")
        else:
            hits.append(f"{r[0].name}{r[0].id}@{r[1]:.4f}/{r[3].y:.3f}")
    print(f"[{name}] rays {' '.join(hits)}")
    print(f"[{name}] gjk {STATS.gjk_calls} iters {STATS.gjk_iters} epa {STATS.epa_calls} fail {STATS.epa_fail} "
          f"fast {STATS.fast_calls} clip {STATS.clip_calls} reinserts {w.tree.reinserts} bad {w.tree.validate()}")
    clock.report(name)
    return clock


def make_ragdoll(w, origin, tag):
    parts = {}

    def cap(key, pos, r, hh, rot=None):
        b = RigidBody(Capsule(r, hh), origin + pos, rot, DYNAMIC, 1.0)
        b.name = tag + key
        w.add_body(b)
        parts[key] = b
        return b

    side = quat_axis_angle(Vec3(0.0, 0.0, 1.0), math.pi * 0.5)
    cap("pelvis", Vec3(0.0, 0.0, 0.0), 0.15, 0.1, side)
    cap("torso", Vec3(0.0, 0.45, 0.0), 0.17, 0.15)
    head = RigidBody(Sphere(0.15), origin + Vec3(0.0, 0.95, 0.0), None, DYNAMIC, 1.0)
    head.name = tag + "head"
    w.add_body(head)
    parts["head"] = head
    cap("uarm_l", Vec3(-0.45, 0.65, 0.0), 0.07, 0.13, side)
    cap("larm_l", Vec3(-0.85, 0.65, 0.0), 0.06, 0.12, side)
    cap("uarm_r", Vec3(0.45, 0.65, 0.0), 0.07, 0.13, side)
    cap("larm_r", Vec3(0.85, 0.65, 0.0), 0.06, 0.12, side)
    cap("uleg_l", Vec3(-0.15, -0.45, 0.0), 0.09, 0.17)
    cap("lleg_l", Vec3(-0.15, -1.0, 0.0), 0.08, 0.17)
    cap("uleg_r", Vec3(0.15, -0.45, 0.0), 0.09, 0.17)
    cap("lleg_r", Vec3(0.15, -1.0, 0.0), 0.08, 0.17)
    ys = Vec3(0.0, 1.0, 0.0)
    xs = Vec3(1.0, 0.0, 0.0)
    w.add_joint(BallJoint(parts["pelvis"], parts["torso"], origin + Vec3(0.0, 0.2, 0.0), ys, 0.5))
    w.add_joint(BallJoint(parts["torso"], head, origin + Vec3(0.0, 0.78, 0.0), ys, 0.6))
    w.add_joint(BallJoint(parts["torso"], parts["uarm_l"], origin + Vec3(-0.25, 0.65, 0.0), Vec3(-1.0, 0.0, 0.0), 1.2))
    w.add_joint(BallJoint(parts["torso"], parts["uarm_r"], origin + Vec3(0.25, 0.65, 0.0), xs, 1.2))
    w.add_joint(HingeJoint(parts["uarm_l"], parts["larm_l"], origin + Vec3(-0.65, 0.65, 0.0), ys, -2.4, 0.0))
    w.add_joint(HingeJoint(parts["uarm_r"], parts["larm_r"], origin + Vec3(0.65, 0.65, 0.0), ys, 0.0, 2.4))
    w.add_joint(BallJoint(parts["pelvis"], parts["uleg_l"], origin + Vec3(-0.15, -0.2, 0.0), -ys, 0.9))
    w.add_joint(BallJoint(parts["pelvis"], parts["uleg_r"], origin + Vec3(0.15, -0.2, 0.0), -ys, 0.9))
    w.add_joint(HingeJoint(parts["uleg_l"], parts["lleg_l"], origin + Vec3(-0.15, -0.72, 0.0), xs, -2.2, 0.0))
    w.add_joint(HingeJoint(parts["uleg_r"], parts["lleg_r"], origin + Vec3(0.15, -0.72, 0.0), xs, -2.2, 0.0))
    return parts


def joint_error(w):
    e = 0.0
    worst = 0.0
    for j in w.joints:
        if j.kind == "ball" or j.kind == "hinge":
            x = j.point.error(j.a, j.b)
            e += x
            worst = max(worst, x)
    return f" jerr {e:.6f} worst {worst:.6f}"


def hinge_angles(w):
    out = []
    for j in w.joints:
        if j.kind == "hinge":
            out.append(f"{j.current_angle():.3f}")
    return " ".join(out)


# --- cena 3: ragdoll de capsulas ---
def scene_ragdoll():
    name = "ragdoll"
    clock = FrameClock()
    w = World()
    w.iterations = 12
    add_ground(w)
    step = RigidBody(Box(1.0, 0.4, 1.0), Vec3(0.3, 0.4, 0.0), quat_axis_angle(Vec3(1.0, 0.0, 0.0), 0.2), STATIC)
    w.add_body(step)
    n = 1 if SMALL else 2
    dolls = []
    for k in range(n):
        d = make_ragdoll(w, Vec3(k * 2.5, 3.0 + k * 0.8, k * 0.3), f"d{k}.")
        d["torso"].angvel = Vec3(1.5, 0.0, 2.0 - k * 3.0)
        dolls.append(d)
    steps = 90 if SMALL else 300
    run_steps(name, w, steps, 30, clock, lambda: joint_error(w))
    print(f"[{name}] hinge angles {hinge_angles(w)}")
    for d in dolls:
        print(f"[{name}] head {fmt_vec(d['head'].pos)} pelvis {fmt_vec(d['pelvis'].pos)}")
    clock.report(name)
    return clock


# --- cena 4: veiculo com rodas em dobradicas com motor, e um elevador de mola ---
def scene_vehicle():
    name = "vehicle"
    clock = FrameClock()
    w = World()
    w.iterations = 12
    add_ground(w, 20.0)
    for k in range(4):
        bump = RigidBody(Box(0.25, 0.05, 2.0), Vec3(3.0 + k * 2.5, 0.05, 0.0), None, STATIC)
        w.add_body(bump)
    chassis = add_box(w, Vec3(0.0, 0.9, 0.0), Vec3(1.0, 0.2, 0.6), None, 2.0)
    chassis.name = "chassis"
    wheels = []
    axis = Vec3(0.0, 0.0, 1.0)
    for k in range(4):
        x = -0.8 if k < 2 else 0.8
        z = -0.85 if k % 2 == 0 else 0.85
        wh = RigidBody(Sphere(0.4), Vec3(x, 0.4, z), density=1.0)
        wh.friction = 1.0
        wh.name = f"wheel{k}"
        wh.can_sleep = False
        w.add_body(wh)
        hj = w.add_joint(HingeJoint(chassis, wh, Vec3(x, 0.4, z), axis))
        hj.set_motor(-6.0, 40.0)
        wheels.append(hj)
    # elevador: plataforma num trilho vertical, segura por uma mola
    post = RigidBody(Box(0.2, 1.5, 0.2), Vec3(-4.0, 1.5, 3.0), None, STATIC)
    w.add_body(post)
    plat = add_box(w, Vec3(-3.2, 1.0, 3.0), Vec3(0.5, 0.1, 0.5))
    plat.name = "platform"
    w.add_joint(SliderJoint(post, plat, Vec3(0.0, 1.0, 0.0), -1.2, 0.6))
    sp = w.add_joint(SpringJoint(w.anchor, plat, Vec3(-3.2, 3.0, 3.0), plat.pos, 2.0, 60.0, 2.0))
    load = add_box(w, Vec3(-3.2, 2.5, 3.0), Vec3(0.3, 0.3, 0.3))
    load.name = "load"
    steps = 90 if SMALL else 300

    def extra():
        return f" car {fmt_vec(chassis.pos)} plat {plat.pos.y:.4f} spring {sp.length:.4f}"

    for i in range(steps):
        if w.step_count == steps // 2:
            for hj in wheels:
                hj.set_motor(4.0, 60.0)
        clock.run(w.step, DT)
        if w.step_count % 30 == 0:
            report(name, w, extra())
    print(f"[{name}] wheel angles {hinge_angles(w)}")
    clock.report(name)
    return clock


# --- cena 5: geleia e pano sobre rigidos, com o pano a rasgar ---
def scene_soft():
    name = "soft"
    clock = FrameClock()
    w = World()
    w.soft_substeps = 5 if SMALL else 6
    add_ground(w)
    ball = RigidBody(Sphere(0.6), Vec3(-2.0, 0.6, 0.0), None, STATIC)
    w.add_body(ball)
    crate = add_box(w, Vec3(-2.0, 0.4, 1.6), Vec3(0.4, 0.4, 0.4), None, 0.5)
    crate.name = "crate"
    jelly = make_jelly(Vec3(-2.4, 2.0, 0.6), 2, 0.4, 2.0, 0.0001, 0.0)
    jelly.name = "jelly"
    w.add_soft(jelly)
    v0 = jelly.total_volume()
    nw = 7 if SMALL else 10
    sp = 0.25
    pins = [0, nw - 1, nw * (nw - 1), nw * nw - 1]
    cloth = make_cloth(Vec3(1.0, 2.0, -1.0), nw, nw, sp, 1.0, 0.0, 0.5, pins)
    cloth.tear_ratio = 1.6
    cloth.name = "cloth"
    w.add_soft(cloth)
    c = 1.0 + (nw - 1) * sp * 0.5
    weight = add_box(w, Vec3(c, 3.2, -1.0 + (nw - 1) * sp * 0.5), Vec3(0.3, 0.3, 0.3), None, 40.0)
    weight.name = "weight"
    # um pano solto que cai sobre a esfera e dobra sobre si proprio
    dn = 6 if SMALL else 8
    drape = make_cloth(Vec3(-2.0 - (dn - 1) * 0.1, 1.3, -2.7 - (dn - 1) * 0.1), dn, dn, 0.2, 0.5, 0.0, 0.2, [])
    drape.radius = 0.09
    drape.name = "drape"
    w.add_soft(drape)
    rod = RigidBody(Capsule(0.04, 1.2), Vec3(-2.0, 1.0, -2.7),
                    rot=quat_axis_angle(angle=math.pi * 0.5, axis=Vec3(0.0, 0.0, 1.0)), body_type=STATIC)
    w.add_body(rod)
    steps = 60 if SMALL else 200

    def extra():
        vol = jelly.total_volume() / v0
        return (f" vol {vol:.4f} torn {cloth.torn} self {cloth.self_hits}/{drape.self_hits} "
                f"rigid {jelly.rigid_hits}/{cloth.rigid_hits}/{drape.rigid_hits}"
                f" weight {weight.pos.y:.4f} crate {fmt_vec(crate.pos)}")

    run_steps(name, w, steps, 20, clock, extra)
    print(f"[{name}] jelly center {fmt_vec(jelly.center())} cloth center {fmt_vec(cloth.center())} "
          f"drape center {fmt_vec(drape.center())}")
    clock.report(name)
    return clock


# --- cena 6: o jogo de nos ---
class Crate(RigidBody3D):
    def __init__(self, name, pos):
        super().__init__(name, Box(0.3, 0.3, 0.3), pos, 0.6)
        self.hits = 0

    def _ready(self):
        self.connect("body_entered", self.on_hit)

    def on_hit(self, other):
        self.hits += 1


class Bomb(RigidBody3D):
    # ao tocar no chao: o corpo sai e nascem tres estilhacos (tudo dentro do passo, adiado pelo mundo)
    def __init__(self, name, pos, game):
        super().__init__(name, Sphere(0.25), pos, 2.0)
        self.game = game
        self.exploded = False

    def _ready(self):
        self.connect("body_entered", self.on_touch)

    def on_touch(self, other):
        if self.exploded or other.name != "floor":
            return
        self.exploded = True
        w = self.tree.world
        w.remove_body(self.body)
        for k in range(3):
            a = k * 2.094
            d = Crate(f"{self.name}.debris{k}", self.position + Vec3(0.4 * math.cos(a), 0.5, 0.4 * math.sin(a)))
            d.linear_velocity = Vec3(2.0 * math.cos(a), 3.0, 2.0 * math.sin(a))
            self.game.add_child(d)
            self.game.spawned += 1
        self.game.explosions += 1
        self.queue_free()


class Spawner(Area3D):
    def __init__(self, name, pos, game):
        super().__init__(name, Box(0.8, 1.0, 0.8), pos)
        self.game = game
        self.armed = True

    def _ready(self):
        self.connect("body_entered", self.on_enter)
        self.connect("body_exited", self.on_exit)

    def on_enter(self, body):
        if body.name == "player" and self.armed:
            self.armed = False
            for k in range(3):
                c = Crate(f"crate{self.game.spawned}", self.position + Vec3(-1.5 + k * 0.7, 3.0 + k * 0.7, 1.5))
                self.game.add_child(c)
                self.game.spawned += 1
            b = Bomb(f"bomb{self.game.spawned}", self.position + Vec3(0.0, 4.0, -1.5), self.game)
            self.game.add_child(b)
            self.game.spawned += 1

    def on_exit(self, bid):
        self.game.exits += 1


class KillZone(Area3D):
    def __init__(self, name, pos, game):
        super().__init__(name, Box(30.0, 1.0, 30.0), pos)
        self.game = game

    def _ready(self):
        self.connect("body_entered", self.on_enter)

    def on_enter(self, body):
        if body.node is not None and body.node is not self.game.player:
            body.node.queue_free()
            self.game.killed += 1


class JumpPad(Area3D):
    def __init__(self, name, pos):
        super().__init__(name, Box(0.6, 0.3, 0.6), pos)
        self.launches = 0

    def _ready(self):
        self.connect("body_entered", self.on_enter)

    def on_enter(self, body):
        if body.node is not None and isinstance(body.node, RigidBody3D):
            body.node.apply_impulse(Vec3(0.0, 4.0 * body.mass, -1.0 * body.mass))
            self.launches += 1


class Player(CharacterBody3D):
    def __init__(self, waypoints):
        super().__init__("player", 0.3, 0.4, Vec3(-6.0, 0.75, -4.0))
        self.waypoints = waypoints
        self.speed = 3.0
        self.brain = None
        self.target = 0

    def _ready(self):
        self.brain = self.think()

    def think(self):
        # a "IA" e um gerador: anda de ponto em ponto, espera um pouco em cada um
        for k in range(len(self.waypoints)):
            self.target = k
            goal = self.waypoints[k]
            frames = 0
            while frames < 400:
                d = Vec3(goal.x - self.position.x, 0.0, goal.z - self.position.z)
                if d.length() < 0.25:
                    break
                yield d.normalized() * self.speed
                frames += 1
            for i in range(10):
                yield Vec3()
        while True:
            yield Vec3()

    def _physics_process(self, dt):
        want = next(self.brain)
        g = self.tree.world.gravity
        vy = self.velocity.y + g.y * dt
        if self.on_floor and vy < 0.0:
            vy = -0.1
        self.velocity = Vec3(want.x, vy, want.z)
        self.move_and_slide(dt)


class Game(Node):
    def __init__(self):
        super().__init__("game")
        self.spawned = 0
        self.explosions = 0
        self.killed = 0
        self.exits = 0
        self.player = None


def build_level(game):
    floor = StaticBody3D("floor", Box(8.0, 0.5, 8.0), Vec3(0.0, -0.5, 0.0))
    game.add_child(floor)
    ramp_rot = quat_axis_angle(Vec3(0.0, 0.0, 1.0), 0.3)
    game.add_child(StaticBody3D("ramp", Box(2.0, 0.2, 1.0), Vec3(-2.0, 0.3, -4.0), ramp_rot))
    game.add_child(StaticBody3D("plateau", Box(1.5, 0.45, 1.5), Vec3(1.3, 0.45, -4.0)))
    for k in range(3):
        game.add_child(StaticBody3D(f"stair{k}", Box(0.4, 0.1 + k * 0.1, 1.0),
                                    Vec3(3.5 + k * 0.8, 0.1 + k * 0.1, 0.0)))
    game.add_child(StaticBody3D("wall", Box(0.2, 1.0, 3.0), Vec3(-4.0, 1.0, 3.0)))


def scene_game():
    name = "game"
    clock = FrameClock()
    w = World()
    tree = SceneTree(w)
    game = Game()
    build_level(game)
    pts = [Vec3(-3.5, 0.0, -4.0), Vec3(1.3, 0.0, -4.0), Vec3(1.3, 0.0, 0.0), Vec3(5.5, 0.0, 0.0),
           Vec3(0.0, 0.0, 3.0), Vec3(-3.0, 0.0, 2.0), Vec3(-6.0, 0.0, 4.0)]
    player = Player(pts)
    game.player = player
    game.add_child(player)
    game.add_child(Spawner("spawner", Vec3(1.3, 1.0, 0.0), game))
    game.add_child(KillZone("killzone", Vec3(0.0, -6.0, 0.0), game))
    pad = JumpPad("pad", Vec3(-1.5, 0.2, 1.5))
    game.add_child(pad)
    for k in range(4):
        game.add_child(Crate(f"box{k}", Vec3(-1.5 + (k % 2) * 0.1, 0.4 + k * 0.7, 1.5)))
    tree.root.add_child(game)
    frames = 120 if SMALL else 420
    for i in range(frames):
        clock.run(tree.physics_frame, DT)
        if tree.frame % 30 == 0:
            report(name, w, f" nodes {tree.count_nodes()} player {fmt_vec(player.position)} "
                            f"floor {1 if player.on_floor else 0} wp {player.target}")
    print(f"[{name}] spawned {game.spawned} explosions {game.explosions} killed {game.killed} freed "
          f"{tree.freed_count} exits {game.exits} pad {pad.launches} steps {player.steps_climbed} "
          f"slides {player.slides} begins {w.total_begins} ends {w.total_ends}")
    names = sorted([n.get_path() for n in game.children if isinstance(n, RigidBody3D)])
    print(f"[{name}] bodies {' '.join(names)}")
    hits = []
    for n in game.children:
        if isinstance(n, Crate):
            hits.append(f"{n.name}:{n.hits}")
    print(f"[{name}] crate hits {' '.join(hits)}")
    clock.report(name)
    return clock


# --- cena 7: gravar a meio, carregar e comparar ---
def build_save_world():
    w = World()
    add_ground(w)
    for i in range(3):
        add_box(w, Vec3(0.0, 0.5 + i * 1.0, 0.0), Vec3(0.5, 0.5, 0.5))
    pend = add_box(w, Vec3(3.0, 3.0, 0.0), Vec3(0.2, 0.2, 0.2))
    w.add_joint(BallJoint(w.anchor, pend, Vec3(2.0, 4.0, 0.0)))
    arm = RigidBody(Capsule(0.1, 0.5), Vec3(-2.0, 3.0, 0.0), quat_axis_angle(Vec3(0.0, 0.0, 1.0), 1.2), DYNAMIC)
    w.add_body(arm)
    hj = w.add_joint(HingeJoint(w.anchor, arm, Vec3(-2.0, 3.0, 0.0), Vec3(0.0, 0.0, 1.0), -1.0, 1.0))
    hj.set_motor(1.5, 5.0)
    hull = ConvexHull(rock_points(Rng(3), 0.4))
    rock = RigidBody(hull, Vec3(0.2, 5.0, 0.3), None, DYNAMIC)
    w.add_body(rock)
    cloth = make_cloth(Vec3(-1.5, 2.5, 2.0), 5, 5, 0.25, 0.5, 0.0, 0.5, [0, 4])
    w.add_soft(cloth)
    return w


def scene_save():
    name = "save"
    clock = FrameClock()
    w = build_save_world()
    first = 40 if SMALL else 100
    rest = 40 if SMALL else 150
    run_steps(name, w, first, 20, clock)
    text = w.save()
    w2 = load_world(text)
    text2 = w2.save()
    print(f"[{name}] saved {len(text)} chars, bodies {len(w.bodies)}, joints {len(w.joints)}, "
          f"manifolds {len(w.manifolds)}, json same {1 if text == text2 else 0}")
    same = 0
    diff = 0
    for i in range(rest):
        clock.run(w.step, DT)
        w2.step(DT)
        if w.step_count % 10 == 0:
            ha = hash_world(w)
            hb = hash_world(w2)
            if ha == hb:
                same += 1
            else:
                diff += 1
            if w.step_count % 30 == 0:
                print(f"[{name}] step {w.step_count:4d} original {ha} loaded {hb} {'same' if ha == hb else 'DIFF'}")
    print(f"[{name}] compared {same + diff} same {same} diff {diff}")
    clock.report(name)
    return clock


def main():
    print(f"physics3d level {LEVEL}")
    scenes = [["stack", scene_stack], ["rain", scene_rain], ["ragdoll", scene_ragdoll], ["vehicle", scene_vehicle],
              ["soft", scene_soft], ["game", scene_game], ["save", scene_save]]
    only = os.getenv("P3D_ONLY")
    clocks = []
    for sc in scenes:
        if only is not None and only != sc[0]:
            continue
        STATS.reset()
        clocks.append(sc[1]())
    if TIMES:
        for c in clocks:
            CLOCK_ALL.samples = CLOCK_ALL.samples + c.samples
            CLOCK_ALL.gc = CLOCK_ALL.gc + c.gc
        CLOCK_ALL.report("all")
    print("done")


main()
