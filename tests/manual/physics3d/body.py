# body.py: o corpo rigido.
from vmath import Vec3, Quat, Mat3, Transform, vec_from_list, quat_from_list

STATIC = 0
DYNAMIC = 1
KINEMATIC = 2


class RigidBody:
    def __init__(self, shape, pos, rot=None, body_type=DYNAMIC, density=1.0):
        self.id = -1
        self.name = ""
        self.shape = shape
        self.pos = pos.copy()
        self.rot = rot if rot is not None else Quat()
        self.vel = Vec3()
        self.angvel = Vec3()
        self.body_type = body_type
        self.density = density
        self.friction = 0.5
        self.restitution = 0.1
        self.lin_damping = 0.02
        self.ang_damping = 0.05
        self.gravity_scale = 1.0
        self.force = Vec3()
        self.torque = Vec3()
        self.sleeping = False
        self.sleep_timer = 0.0
        self.can_sleep = True
        self.proxy = None
        self.node = None
        self.island = -1
        self.ignore = set()
        self.layer = 1
        self.mask = 0xFFFF
        self.removed = False
        self.tf = Transform(self.pos, self.rot)
        self.mass = 0.0
        self.inv_mass = 0.0
        self.inertia = Mat3([0.0] * 9)
        self.inv_inertia = Mat3([0.0] * 9)
        self.inv_inertia_world = Mat3([0.0] * 9)
        self.set_mass_from_shape()

    def set_mass_from_shape(self):
        if self.body_type != DYNAMIC:
            self.mass = 0.0
            self.inv_mass = 0.0
            self.inertia = Mat3([0.0] * 9)
            self.inv_inertia = Mat3([0.0] * 9)
        else:
            mp = self.shape.mass_props(self.density)
            self.mass = mp[0]
            self.inv_mass = 1.0 / mp[0]
            self.inertia = mp[1]
            self.inv_inertia = mp[1].inverse()
        self.update_inertia()

    def is_dynamic(self):
        return self.body_type == DYNAMIC

    def is_static(self):
        return self.body_type == STATIC

    def update_inertia(self):
        if self.body_type != DYNAMIC:
            self.inv_inertia_world = Mat3([0.0] * 9)
            return
        r = self.rot.to_mat3()
        self.inv_inertia_world = r * self.inv_inertia * r.transpose()

    def sync(self):
        self.tf = Transform(self.pos, self.rot)
        self.update_inertia()

    def get_transform(self):
        return self.tf

    def velocity_at(self, p):
        return self.vel + self.angvel.cross(p - self.pos)

    def apply_impulse(self, imp, r):
        if self.body_type != DYNAMIC:
            return
        self.vel = self.vel + imp * self.inv_mass
        self.angvel = self.angvel + self.inv_inertia_world * r.cross(imp)

    def apply_central_impulse(self, imp):
        if self.body_type != DYNAMIC:
            return
        self.vel = self.vel + imp * self.inv_mass

    def apply_angular_impulse(self, imp):
        if self.body_type != DYNAMIC:
            return
        self.angvel = self.angvel + self.inv_inertia_world * imp

    def add_force(self, f):
        self.force = self.force + f

    def add_force_at(self, f, p):
        self.force = self.force + f
        self.torque = self.torque + (p - self.pos).cross(f)

    def wake(self):
        if self.sleeping:
            self.sleeping = False
        self.sleep_timer = 0.0

    def energy(self):
        if self.body_type != DYNAMIC:
            return 0.0
        lin = 0.5 * self.mass * self.vel.length2()
        iw = self.angvel
        ang = 0.5 * iw.dot(self.rot.rotate(self.inertia * self.rot.inv_rotate(iw)))
        return lin + ang

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "shape": self.shape.to_dict(), "pos": self.pos.as_list(),
            "rot": self.rot.as_list(), "vel": self.vel.as_list(), "angvel": self.angvel.as_list(),
            "type": self.body_type, "density": self.density, "friction": self.friction,
            "restitution": self.restitution, "lin_damping": self.lin_damping, "ang_damping": self.ang_damping,
            "gravity_scale": self.gravity_scale, "sleeping": self.sleeping, "sleep_timer": self.sleep_timer,
            "can_sleep": self.can_sleep, "ignore": sorted(self.ignore), "layer": self.layer, "mask": self.mask,
        }


def body_from_dict(d, shape):
    b = RigidBody(shape, vec_from_list(d["pos"]), quat_from_list(d["rot"]), d["type"], d["density"])
    b.id = d["id"]
    b.name = d["name"]
    b.vel = vec_from_list(d["vel"])
    b.angvel = vec_from_list(d["angvel"])
    b.friction = d["friction"]
    b.restitution = d["restitution"]
    b.lin_damping = d["lin_damping"]
    b.ang_damping = d["ang_damping"]
    b.gravity_scale = d["gravity_scale"]
    b.sleeping = d["sleeping"]
    b.sleep_timer = d["sleep_timer"]
    b.can_sleep = d["can_sleep"]
    b.ignore = set(d["ignore"])
    b.layer = d["layer"]
    b.mask = d["mask"]
    b.sync()
    return b
