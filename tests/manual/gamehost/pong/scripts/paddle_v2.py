# paddle.py, version 2, for the script reload (44c): the AI moves differently (wider dead zone, ai_speed changed in the
# class body), a field is added (_boosts, with a class value; _combo, without one) and one is gone (_flash -> _glow).
import math


class Paddle(Body3D):
    speed = 12.0
    ai_speed = 5.5
    limit = 3.7
    ai = 0
    _boosts = 0
    _glow = 0.0

    def _ready(self):
        base = self.get_node("Mesh").color
        self._base = Color(base.r, base.g, base.b, base.a)
        self._touches = 0
        self.connect("body_entered", self.on_body)
        self._pulse = self.pulse()

    def pulse(self):
        n = 0
        while True:
            n += 1
            self.get_tree().count("pulse_v2", 1)
            yield n

    def read_touches(self):
        return [self._touches, self._boosts]

    def on_body(self, other):
        self._touches += 1

    def on_hit(self):
        self._glow = 1.0
        self._boosts += 1
        # a field this version reads that no reload assigned: _ready did not run on the reloaded instance
        try:
            self._combo += 1
        except AttributeError:
            self._combo = 1
            self.get_tree().count("combo_new", 1)

    def _physics_process(self, delta):
        direction = 0.0
        move_speed = self.speed
        if self.ai:
            move_speed = self.ai_speed
            ball = self.get_node("../Ball")
            if ball != None:
                diff = ball.position.z - self.position.z
                if diff > 0.6:
                    direction = 1.0
                elif diff < -0.6:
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
            self._pulse = self.pulse()
            self.get_tree().count("pulse_restart", 1)
        if self._glow > 0.0:
            self._glow = math.max(self._glow - delta * 5.0, 0.0)
            g = self._glow
            b = self._base
            self.get_node("Mesh").color = Color(math.lerp(b.r, 1.0, g), math.lerp(b.g, 1.0, g), math.lerp(b.b, 1.0, g), 1.0)
