import math


class Ball(Body3D):
    start_speed = 28.0
    max_speed = 36.0
    hit_boost = 1.2
    min_x_ratio = 0.35
    direction = 1.0

    def _ready(self):
        self._speed = self.start_speed
        self._wait = 0.15
        self._squash = 0.0
        self._hits = 0
        self._resets = 0
        self.set_linear_velocity(Vec3(0.0, 0.0, 0.0))

    def on_round_reset(self):
        self._resets += 1

    def burst(self, count):
        self.get_node("Sparks").emit_burst(count)

    def _physics_process(self, delta):
        if self._wait > 0.0:
            self._wait = self._wait - delta
            if self._wait <= 0.0:
                angle = math.random(-0.7, 0.7)
                vx = math.cos(angle) * self.direction * self._speed
                vz = math.sin(angle) * self._speed
                self.set_linear_velocity(Vec3(vx, 0.0, vz))
            return
        v = self.get_linear_velocity()
        length = math.hypot(v.x, v.z)
        if length < 0.01:
            v = Vec3(self.direction, 0.0, 0.0)
            length = 1.0
        x = v.x / length
        z = v.z / length
        if abs(x) < self.min_x_ratio:
            sign = 1.0
            if x < 0.0:
                sign = -1.0
            x = sign * self.min_x_ratio
            scale = math.sqrt(1.0 - x * x)
            if z < 0.0:
                scale = -scale
            z = scale
        self.set_linear_velocity(Vec3(x * self._speed, 0.0, z * self._speed))
        p = self.position
        if p.x < -9.5:
            self.get_parent().goal_scored(1)
        elif p.x > 9.5:
            self.get_parent().goal_scored(0)

    def _process(self, delta):
        if self._squash > 0.0:
            self._squash = math.max(self._squash - delta * 6.0, 0.0)
            s = 1.0 + 0.5 * self._squash
            self.get_node("Mesh").scale = Vec3(s, s, s)

    def _body_entered(self, other):
        if other == None:
            return
        if other.is_in_group("paddle"):
            self._speed = math.min(self._speed + self.hit_boost, self.max_speed)
            self._squash = 1.0
            self._hits += 1
            other.on_hit()
            sound = self.get_parent().get_node("HitSound")
            sound.pitch_scale = 0.9 + 0.05 * self._hits
            sound.play()
            self.burst(14)
            spark = self.get_tree().instantiate("scenes/spark.scene")
            spark.position = self.position
            self.get_parent().add_child(spark)
        elif other.is_in_group("wall"):
            self.get_parent().get_node("WallSound").play()
            self.burst(6)
