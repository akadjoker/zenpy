import math


class Paddle(Body3D):
    speed = 12.0
    ai_speed = 4.5
    limit = 3.7
    ai = 0
    # a class value: a reload from a version without _flash leaves it unassigned otherwise (_ready does not run)
    _flash = 0.0

    def _ready(self):
        base = self.get_node("Mesh").color
        self._base = Color(base.r, base.g, base.b, base.a)
        self._flash = 0.0
        self._touches = 0
        self.connect("body_entered", self.on_body)
        self._pulse = self.pulse()

    # a generator resumed every frame: after a reload the new instance holds the old one (the field is copied), which
    # runs the old code on the old instance
    def pulse(self):
        n = 0
        while True:
            n += 1
            if n % 120 == 0:
                z = self.position.z  # native: a stale reference on the old instance
                self.get_tree().count("pulse_native", 1)
            yield n

    def read_touches(self):
        return [self._touches, self.position.z]

    def on_body(self, other):
        self._touches += 1

    def on_hit(self):
        self._flash = 1.0

    def _physics_process(self, delta):
        direction = 0.0
        move_speed = self.speed
        if self.ai:
            move_speed = self.ai_speed
            ball = self.get_node("../Ball")
            if ball != None:
                diff = ball.position.z - self.position.z
                if diff > 0.3:
                    direction = 1.0
                elif diff < -0.3:
                    direction = -1.0
        else:
            if keyboard_check(KEY_W):
                direction = direction - 1.0
            if keyboard_check(KEY_S):
                direction = direction + 1.0
        if direction == 0.0:
            return
        p = self.position
        z = math.clamp(p.z + direction * move_speed * delta, -self.limit, self.limit)
        self.position = Vec3(p.x, p.y, z)

    def _process(self, delta):
        try:
            next(self._pulse)
        except StopIteration:
            # a generator that failed (a stale reference after a reload) is over: start one of this version
            self._pulse = self.pulse()
            self.get_tree().count("pulse_restart", 1)
        if self._flash > 0.0:
            self._flash = math.max(self._flash - delta * 5.0, 0.0)
            f = self._flash
            b = self._base
            self.get_node("Mesh").color = Color(math.lerp(b.r, 1.0, f), math.lerp(b.g, 1.0, f), math.lerp(b.b, 1.0, f), 1.0)
