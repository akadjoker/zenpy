class Bullet(Body3D):
    def _physics_process(self, delta):
        z = self.position.z
        if z < -14.0:
            self.queue_free()

    def _body_entered(self, other):
        if other.is_in_group("enemy"):
            other.hit(1)
            self.queue_free()
        elif other.is_in_group("ebullet"):
            # both sides of the collision see it, and both die in the same step
            self.queue_free()
            other.queue_free()
            self.get_tree().count("clash", 1)


class EBullet(Body3D):
    def _physics_process(self, delta):
        p = self.position
        if p.z > 14.0 or p.z < -14.0 or p.x > 12.0 or p.x < -12.0:
            self.queue_free()

    def _body_entered(self, other):
        if other.is_in_group("ship"):
            other.hit_by(self)
            # gone at once: between this _physics_process and the _process of the frame
            self.free()
        elif other.is_in_group("pbullet"):
            self.queue_free()
            other.queue_free()


class Spark(Particles):
    life_mode = 0

    def _ready(self):
        self.life = 8 + self.get_tree().frame() % 5
        self.emit_burst(6)

    def _process(self, delta):
        self.life -= 1
        if self.life <= 0:
            if self.life_mode == 1:
                self.free()  # in the middle of the walk
            else:
                self.queue_free()


class Shield(Node3D):
    def _ready(self):
        self.spin = 0

    def _process(self, delta):
        self.spin += 1
