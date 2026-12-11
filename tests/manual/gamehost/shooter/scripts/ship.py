import math


class Ship(Body3D):
    speed = 12.0

    def _ready(self):
        self.tree = self.get_tree()
        self.lives = 4
        self.cool = 0
        self.invuln = 0
        self.last_hit_by = None
        self.bullets = self.get_node("../Bullets")
        self.shot_sound = self.get_node("../ShotSound")

    def _physics_process(self, delta):
        vx = 0.0
        if keyboard_check(KEY_LEFT):
            vx -= self.speed
        if keyboard_check(KEY_RIGHT):
            vx += self.speed
        p = self.position
        self.position = Vec3(math.clamp(p.x + vx * delta, -9.0, 9.0), p.y, p.z)
        if self.invuln > 0:
            self.invuln -= 1

    def _process(self, delta):
        # the enemy bullet that hit us freed itself in the physics step, before this _process
        if self.last_hit_by is not None:
            try:
                z = self.last_hit_by.position.z
                self.tree.count("stale_live", 1)
            except Exception:
                self.tree.count("stale", 1)
            self.last_hit_by = None
        if self.cool > 0:
            self.cool -= 1
        elif keyboard_check(KEY_SPACE):
            self.cool = 3
            self.fire()
        self.tree.set_meta("shipx", self.position.x)

    def fire(self):
        p = self.position
        for i in range(5):
            b = self.tree.instantiate("scenes/bullet.scene")
            b.position = Vec3(p.x + (i - 2) * 0.35, 0.0, p.z - 0.8)
            b.set_linear_velocity(Vec3((i - 2) * 1.5, 0.0, -30.0))
            self.bullets.add_child(b)
        self.shot_sound.play()
        self.tree.count("shots", 5)

    def hit_by(self, bullet):
        self.last_hit_by = bullet
        if self.invuln > 0:
            return
        self.invuln = 90
        self.lives -= 1
        self.tree.count("ship_hits", 1)
        if self.lives <= 0:
            self.tree.change_scene("scenes/gameover.scene")
