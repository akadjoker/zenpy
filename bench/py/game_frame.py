# game_frame: what a game script does per entity per frame (shaped on prisma-fps enemy.py)
import math
try:
    Vec3
except NameError:
    class Vec3:
        def __init__(self, x, y, z):
            self.x = x
            self.y = y
            self.z = z

class Enemy:
    walk_speed = 1.6
    run_speed = 3.8
    turn_speed = 420.0
    gravity = 14.0

    def __init__(self, i):
        self._state = "idle"
        self._time = 0.0
        self._lost = 0.0
        self._alert = 0.0
        self._action = 0.0
        self._think = (i % 7) * 0.02
        self._speed = 0.0
        self._facing = False
        self._dir = Vec3(0.0, 0.0, 0.0)
        self._face = 0.0
        self._yaw = float(i % 360)
        self._vy = 0.0
        self._px = float(i % 50)
        self._pz = float(i % 31)
        self._tx = 25.0
        self._tz = 15.0
        self._last_x = self._px
        self._last_z = self._pz
        self._stride = 0.0
        self._steps = 0
        self._seed = i * 7919 + 13
        self._ground = (i % 3) != 0
        self._ammo = 30
        self._flash = 0.0
        self._hud = 0
        self._health = 100.0
        self._dist = 0.0
        self.velocity = Vec3(0.0, 0.0, 0.0)

    def sense(self):
        self._seed = (self._seed * 1103515245 + 12345) % 2147483648
        r = self._seed % 5
        if r == 0:
            self._state = "idle"
        elif r == 1:
            self._state = "alert"
        elif r == 2:
            self._state = "chase"
        elif r == 3:
            self._state = "attack"
        else:
            self._state = "hurt"
        self._tx = float(self._seed % 50)
        self._tz = float((self._seed // 64) % 31)

    def do_idle(self, delta):
        self._action = max(self._action - delta, 0.0)

    def do_alert(self, delta):
        self._alert = self._alert + delta
        dx = self._tx - self._px
        dz = self._tz - self._pz
        self._face = math.degrees(math.atan2(-dx, -dz))
        self._facing = True

    def do_chase(self, delta):
        dx = self._tx - self._px
        dz = self._tz - self._pz
        d = math.hypot(dx, dz)
        self._dist = d
        if d > 0.5:
            self._dir = Vec3(dx / d, 0.0, dz / d)
            self._speed = self.run_speed
        else:
            self._state = "idle"

    def do_attack(self, delta):
        self._action = self._action + delta
        if self._action > 0.5 and self._ammo > 0:
            self._ammo = self._ammo - 1
            self._flash = 1.0
            self._action = 0.0
        if self._ammo <= 0:
            self._ammo = 30

    def do_hurt(self, delta):
        self._health = max(self._health - delta * 10.0, 0.0)
        if self._health <= 0.0:
            self._health = 100.0

    def move(self, delta):
        moving = self._speed > 0.0 and (self._dir.x != 0.0 or self._dir.z != 0.0)
        if moving and not self._facing:
            self._face = math.degrees(math.atan2(-self._dir.x, -self._dir.z))
            self._facing = True
        if self._facing:
            limit = self.turn_speed * delta
            step = self._face - self._yaw
            if step > limit:
                step = limit
            elif step < -limit:
                step = -limit
            self._yaw = self._yaw + step
        vx = 0.0
        vz = 0.0
        if moving:
            vx = self._dir.x * self._speed
            vz = self._dir.z * self._speed
        if self._ground:
            self._vy = -0.5
        else:
            self._vy = self._vy - self.gravity * delta
        self.velocity = Vec3(vx, self._vy, vz)
        self._px = self._px + vx * delta
        self._pz = self._pz + vz * delta
        self.walk_sounds(delta)

    def walk_sounds(self, delta):
        moved = math.hypot(self._px - self._last_x, self._pz - self._last_z)
        self._last_x = self._px
        self._last_z = self._pz
        if not self._ground or moved < 0.004:
            return
        self._stride = self._stride + moved
        if self._stride >= 1.6:
            self._stride = 0.0
            self._steps = self._steps + 1

    def physics(self, delta):
        if self._state == "dead":
            return
        self._time = self._time + delta
        self._lost = self._lost + delta
        self._alert = max(self._alert - delta, 0.0)
        self._action = max(self._action - delta, 0.0)
        self._think = self._think - delta
        if self._think <= 0.0:
            self._think = 0.12
            self.sense()
        self._dir = Vec3(0.0, 0.0, 0.0)
        self._speed = 0.0
        self._facing = False
        if self._state == "idle":
            self.do_idle(delta)
        elif self._state == "alert":
            self.do_alert(delta)
        elif self._state == "chase":
            self.do_chase(delta)
        elif self._state == "attack":
            self.do_attack(delta)
        elif self._state == "hurt":
            self.do_hurt(delta)
        self.move(delta)
        self._flash = max(self._flash - delta * 16.0, 0.0)
        self._hud = len(str(round(self._px * 7.3 + 0.1)))

def run():
    enemies = []
    for i in range(500):
        enemies.append(Enemy(i))
    for frame in range(2000):
        for e in enemies:
            e.physics(0.016)
    x = 0.0
    z = 0.0
    steps = 0
    hud = 0
    for e in enemies:
        x = x + e._px
        z = z + e._pz
        steps = steps + e._steps
        hud = hud + e._hud
    print(int(x * 100) % 1000003, int(z * 100) % 1000003, steps, hud)

run()
