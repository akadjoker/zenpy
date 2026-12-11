# world.py: o mundo. Junta broadphase, narrowphase, eventos, ilhas e sono, solver, juntas e corpos moles.
import json
from vmath import Vec3, vec_from_list
from shapes import Sphere, shape_from_dict
from body import RigidBody, STATIC, DYNAMIC, KINEMATIC, body_from_dict
from broad import AABBTree
from narrow import collide, overlap, raycast_shape
from solver import Manifold, ContactSolver, point_from_dict
from joints import BallJoint, HingeJoint, SliderJoint, SpringJoint
from soft import soft_from_dict

SLEEP_LIN2 = 0.02
SLEEP_ANG2 = 0.02
SLEEP_TIME = 0.5


class UnionFind:
    def __init__(self):
        self.parent = {}

    def add(self, x):
        if x not in self.parent:
            self.parent[x] = x

    def find(self, x):
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            nxt = self.parent[x]
            self.parent[x] = root
            x = nxt
        return root

    def union(self, a, b):
        ra = self.find(a)
        rb = self.find(b)
        if ra == rb:
            return
        if ra < rb:
            self.parent[rb] = ra
        else:
            self.parent[ra] = rb


class StepStats:
    def __init__(self):
        self.pairs = 0
        self.manifolds = 0
        self.contacts = 0
        self.islands = 0
        self.sleeping = 0
        self.begins = 0
        self.ends = 0
        self.broad_mismatch = 0


class World:
    def __init__(self, gravity=None):
        self.gravity = gravity if gravity is not None else Vec3(0.0, -9.81, 0.0)
        self.bodies = {}
        self.next_id = 1
        self.anchor = RigidBody(Sphere(0.01), Vec3(), None, STATIC)
        self.anchor.id = 0
        self.tree = AABBTree(0.1)
        self.manifolds = {}
        self.joints = []
        self.softs = []
        self.solver = ContactSolver()
        self.iterations = 10
        self.soft_substeps = 6
        self.on_begin = []
        self.on_end = []
        self.touching = set()
        self.pending_add = []
        self.pending_remove = []
        self.in_step = False
        self.step_count = 0
        self.verify_broadphase = False
        self.stats = StepStats()
        self.total_begins = 0
        self.total_ends = 0

    # --- corpos ---
    def add_body(self, b):
        if b.id < 0:
            b.id = self.next_id
            self.next_id += 1
        if self.in_step:
            self.pending_add.append(b)
        else:
            self.insert_body(b)
        return b

    def insert_body(self, b):
        b.sync()
        self.bodies[b.id] = b
        bb = b.shape.compute_aabb(b.tf)
        b.proxy = self.tree.create_proxy(bb[0], bb[1], b.id)

    def remove_body(self, b):
        if self.in_step:
            if b not in self.pending_remove:
                self.pending_remove.append(b)
            return
        self.erase_body(b)

    def erase_body(self, b):
        if b.id not in self.bodies or b.removed:
            return
        b.removed = True
        self.tree.destroy_proxy(b.proxy)
        b.proxy = None
        del self.bodies[b.id]
        gone = []
        for key in self.manifolds:
            if key[0] == b.id or key[1] == b.id:
                gone.append(key)
        for key in gone:
            m = self.manifolds[key]
            other = m.b if m.a is b else m.a
            other.wake()
            del self.manifolds[key]
        self.touching = set([k for k in self.touching if k[0] != b.id and k[1] != b.id])
        self.joints = [j for j in self.joints if j.a is not b and j.b is not b]

    def body(self, bid):
        if bid == 0:
            return self.anchor
        return self.bodies.get(bid)

    def add_joint(self, j):
        j.id = len(self.joints) + 1
        self.joints.append(j)
        if not j.collide:
            j.a.ignore.add(j.b.id)
            j.b.ignore.add(j.a.id)
        return j

    def add_soft(self, s):
        s.id = self.next_id
        self.next_id += 1
        self.softs.append(s)
        return s

    def connect_begin(self, fn):
        self.on_begin.append(fn)

    def connect_end(self, fn):
        self.on_end.append(fn)

    # --- o passo ---
    def step(self, dt):
        self.in_step = True
        st = StepStats()
        self.stats = st
        g = self.gravity
        for b in self.bodies.values():
            if b.body_type != DYNAMIC or b.sleeping:
                continue
            b.vel = b.vel + (g * b.gravity_scale + b.force * b.inv_mass) * dt
            b.angvel = b.angvel + b.inv_inertia_world * b.torque * dt
            b.vel = b.vel * (1.0 / (1.0 + dt * b.lin_damping))
            b.angvel = b.angvel * (1.0 / (1.0 + dt * b.ang_damping))
            b.force = Vec3()
            b.torque = Vec3()

        # broadphase
        active = set()
        for b in self.bodies.values():
            if b.body_type == STATIC or b.sleeping:
                continue
            active.add(b.id)
            bb = b.shape.compute_aabb(b.tf)
            self.tree.move_proxy(b.proxy, bb[0], bb[1], b.vel * dt)
        pairs = self.tree.query_pairs(active)
        if self.verify_broadphase:
            brute = self.tree.brute_pairs(active)
            if brute != pairs:
                st.broad_mismatch = 1
        # os pares entre corpos parados nao estao na consulta: ficam os manifolds que ja havia
        known = set(pairs)
        for key in self.manifolds:
            if key not in known:
                known.add(key)
        pairs = sorted(known)
        st.pairs = len(pairs)

        # narrowphase
        fresh = {}
        for key in pairs:
            a = self.bodies[key[0]]
            b = self.bodies[key[1]]
            if a.body_type != DYNAMIC and b.body_type != DYNAMIC:
                continue
            if b.id in a.ignore:
                continue
            if (a.layer & b.mask) == 0 or (b.layer & a.mask) == 0:
                continue
            m = self.manifolds.get(key)
            a_rest = a.sleeping or a.body_type != DYNAMIC
            b_rest = b.sleeping or b.body_type != DYNAMIC
            if a_rest and b_rest:
                if m is not None:
                    fresh[key] = m
                continue
            if m is None:
                m = Manifold(a, b)
            r = collide(a.shape, a.tf, b.shape, b.tf)
            m.update(r[0], r[1])
            if m.points:
                fresh[key] = m
        self.manifolds = fresh

        # eventos
        now = set()
        for key in fresh:
            if fresh[key].touching():
                now.add(key)
        begins = sorted(now - self.touching)
        ends = sorted(self.touching - now)
        self.touching = now
        st.begins = len(begins)
        st.ends = len(ends)
        self.total_begins += len(begins)
        self.total_ends += len(ends)
        for key in begins:
            for fn in self.on_begin:
                fn(self.bodies[key[0]], self.bodies[key[1]])
        for key in ends:
            if key[0] in self.bodies and key[1] in self.bodies:
                for fn in self.on_end:
                    fn(self.bodies[key[0]], self.bodies[key[1]])

        # ilhas: quem toca num corpo acordado acorda
        islands = self.build_islands()
        for isl in islands:
            awake = False
            asleep = False
            for b in isl:
                if b.sleeping:
                    asleep = True
                elif b.sleep_timer < SLEEP_TIME:
                    awake = True
            if awake and asleep:
                for b in isl:
                    b.wake()

        # solver
        ms = []
        for m in self.manifolds.values():
            if (m.a.body_type == DYNAMIC and not m.a.sleeping) or (m.b.body_type == DYNAMIC and not m.b.sleeping):
                ms.append(m)
                st.contacts += len(m.points)
        st.manifolds = len(ms)
        js = []
        for j in self.joints:
            if (j.a.body_type == DYNAMIC and not j.a.sleeping) or (j.b.body_type == DYNAMIC and not j.b.sleeping):
                js.append(j)
        self.solver.prepare(ms, dt)
        for j in js:
            j.prepare(dt)
        for j in js:
            j.warm_start()
        self.solver.warm_start()
        for it in range(self.iterations):
            for j in js:
                j.solve()
            self.solver.solve()

        # posicoes
        for b in self.bodies.values():
            if b.body_type == STATIC or b.sleeping:
                continue
            b.pos = b.pos + b.vel * dt
            b.rot = b.rot.integrate(b.angvel, dt)
            b.sync()
            if b.body_type == DYNAMIC:
                if b.vel.length2() < SLEEP_LIN2 and b.angvel.length2() < SLEEP_ANG2:
                    b.sleep_timer += dt
                else:
                    b.sleep_timer = 0.0

        # sono por ilha
        for isl in islands:
            ready = True
            for b in isl:
                if not b.can_sleep or b.sleep_timer < SLEEP_TIME:
                    ready = False
                    break
            if ready:
                for b in isl:
                    if not b.sleeping:
                        b.sleeping = True
                        b.vel = Vec3()
                        b.angvel = Vec3()
        st.islands = len(islands)
        for b in self.bodies.values():
            if b.sleeping:
                st.sleeping += 1

        self.step_soft(dt)
        self.in_step = False
        self.flush()
        self.step_count += 1

    def build_islands(self):
        uf = UnionFind()
        for b in self.bodies.values():
            if b.body_type == DYNAMIC:
                uf.add(b.id)
        for key in self.manifolds:
            m = self.manifolds[key]
            if m.a.body_type == DYNAMIC and m.b.body_type == DYNAMIC:
                uf.union(key[0], key[1])
        for j in self.joints:
            if j.a.body_type == DYNAMIC and j.b.body_type == DYNAMIC:
                uf.union(j.a.id, j.b.id)
        groups = {}
        for bid in uf.parent:
            r = uf.find(bid)
            if r in groups:
                groups[r].append(self.bodies[bid])
            else:
                groups[r] = [self.bodies[bid]]
        out = []
        for r in sorted(groups):
            out.append(groups[r])
        return out

    def step_soft(self, dt):
        if not self.softs:
            return
        n = self.soft_substeps
        h = dt / n
        for s in self.softs:
            bb = s.aabb()
            cands = [self.bodies[i] for i in sorted(self.tree.query(bb[0], bb[1]))]
            for k in range(n):
                s.predict(h, self.gravity)
                s.solve_distances(h)
                if s.tets:
                    s.solve_volumes(h)
                s.collide_rigid(cands, h, dt)
                s.update_velocities(h)
            s.self_collision()
            s.tear()

    def flush(self):
        adds = self.pending_add
        rems = self.pending_remove
        self.pending_add = []
        self.pending_remove = []
        for b in adds:
            self.insert_body(b)
        for b in rems:
            self.erase_body(b)

    # --- consultas ---
    def raycast(self, o, d, maxt, skip=None):
        dn = d.normalized()
        best = None
        for bid in self.tree.raycast(o, dn, maxt):
            b = self.bodies[bid]
            if skip is not None and b is skip:
                continue
            hit = raycast_shape(b.shape, b.tf, o, dn, maxt)
            if hit is not None and (best is None or hit[0] < best[1]):
                best = [b, hit[0], o + dn * hit[0], hit[1]]
        return best

    def query_shape(self, shape, tf, skip=None):
        bb = shape.compute_aabb(tf)
        out = []
        for bid in sorted(self.tree.query(bb[0], bb[1])):
            b = self.bodies[bid]
            if skip is not None and b is skip:
                continue
            if overlap(shape, tf, b.shape, b.tf):
                out.append(b)
        return out

    def contacts_for(self, shape, tf, skip=None):
        # os pontos de contacto de uma forma solta contra o mundo (para o controlador de personagem)
        bb = shape.compute_aabb(tf)
        m = Vec3(0.05, 0.05, 0.05)
        out = []
        for bid in sorted(self.tree.query(bb[0] - m, bb[1] + m)):
            b = self.bodies[bid]
            if skip is not None and b is skip:
                continue
            r = collide(shape, tf, b.shape, b.tf)
            for p in r[0]:
                out.append([b, p])
        return out

    def body_count(self):
        return len(self.bodies)

    # --- gravar e carregar ---
    def to_dict(self):
        bodies = []
        for b in self.bodies.values():
            d = b.to_dict()
            d["fat"] = [b.proxy.lo.as_list(), b.proxy.hi.as_list()]
            bodies.append(d)
        mans = []
        for key in self.manifolds:
            m = self.manifolds[key]
            md = m.to_dict()
            md["pts"] = [[p.pa.as_list(), p.pb.as_list()] for p in m.points]
            mans.append(md)
        return {
            "gravity": self.gravity.as_list(), "next_id": self.next_id, "step_count": self.step_count,
            "iterations": self.iterations, "soft_substeps": self.soft_substeps,
            "bodies": bodies, "joints": [j.to_dict() for j in self.joints], "manifolds": mans,
            "touching": [list(k) for k in sorted(self.touching)],
            "softs": [s.to_dict() for s in self.softs],
            "begins": self.total_begins, "ends": self.total_ends,
        }

    def save(self):
        return json.dumps(self.to_dict())


def load_world(text):
    d = json.loads(text)
    w = World(vec_from_list(d["gravity"]))
    w.next_id = d["next_id"]
    w.step_count = d["step_count"]
    w.iterations = d["iterations"]
    w.soft_substeps = d["soft_substeps"]
    w.total_begins = d["begins"]
    w.total_ends = d["ends"]
    for bd in d["bodies"]:
        b = body_from_dict(bd, shape_from_dict(bd["shape"]))
        w.bodies[b.id] = b
        fat = bd["fat"]
        b.proxy = w.tree.create_proxy_fat(vec_from_list(fat[0]), vec_from_list(fat[1]), b.id)
    for jd in d["joints"]:
        a = w.body(jd["a"])
        b = w.body(jd["b"])
        k = jd["kind"]
        if k == "ball":
            j = BallJoint(a, b, Vec3(), None, jd["cone"])
        elif k == "hinge":
            j = HingeJoint(a, b, Vec3(), Vec3(1.0, 0.0, 0.0), jd["lo"], jd["hi"])
        elif k == "slider":
            j = SliderJoint(a, b, Vec3(1.0, 0.0, 0.0), jd["lo"], jd["hi"])
        else:
            kk = jd["k"]
            j = SpringJoint(a, b, a.pos, b.pos, kk[0], kk[1], kk[2])
        j.load(jd)
        j.id = jd["id"]
        j.collide = jd["collide"]
        w.joints.append(j)
    for md in d["manifolds"]:
        m = Manifold(w.bodies[md["a"]], w.bodies[md["b"]])
        pts = md["pts"]
        for i in range(len(md["points"])):
            p = point_from_dict(md["points"][i])
            p.pa = vec_from_list(pts[i][0])
            p.pb = vec_from_list(pts[i][1])
            m.points.append(p)
        w.manifolds[m.key] = m
    w.touching = set([(k[0], k[1]) for k in d["touching"]])
    for sd in d["softs"]:
        w.softs.append(soft_from_dict(sd))
    return w
