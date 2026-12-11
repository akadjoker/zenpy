import math


class Enemy(Body3D):
    kind = 0
    faulty = 0
    points = 25

    def _ready(self):
        self.tree = self.get_tree()
        self.hp = 1 + self.kind % 3
        self.dead = False
        self.fin = 0
        self.gen = self.brain()
        # pulses resume the brain from inside a signal callback
        self.get_node("../../Spawner").connect("pulse", self.on_pulse)

    # ---- the brain: a generator, one step per frame (and one more per pulse) ----
    # zen has no `yield from`: a sub-behaviour is run with `for _s in sub(): yield _s` (docs/zenpy_python_compat.md)
    def wait(self, n):
        for _ in range(n):
            yield None

    def move(self, vx, vz, n):
        self.set_linear_velocity(Vec3(vx, 0.0, vz))
        for _s in self.wait(n):
            yield _s
        self.set_linear_velocity(Vec3(0.0, 0.0, 0.0))

    def strafe(self, n):
        d = 1.0
        if self.kind % 2 == 1:
            d = -1.0
        for _s in self.move(4.0 * d, 0.6, n // 2):
            yield _s
        for _s in self.move(-4.0 * d, 0.6, n // 2):
            yield _s

    def brain(self):
        try:
            for _s in self.move(0.0, 6.0, 25):
                yield _s
            for loop in range(3):
                for _s in self.strafe(30):
                    yield _s
                if self.faulty and loop == 1:
                    oops = self.hp // (self.hp - self.hp)  # on purpose, one enemy a wave
                self.fire()
                for _s in self.wait(10 + self.kind % 7):
                    yield _s
            for _s in self.move(0.0, -10.0, 40):
                yield _s
        finally:
            self.fin += 1

    def step(self):
        if self.gen is None:
            return
        try:
            next(self.gen)
        except StopIteration:
            self.gen = None
            if self.faulty:
                self.tree.count("gerr", 1)  # the next() after the error ends it cleanly
            else:
                self.tree.count("gdone", 1)
            self.queue_free()  # done: leaves the scene

    def _process(self, delta):
        self.step()

    def on_pulse(self):
        self.step()

    def fire(self):
        ship = self.get_node("../../Ship")
        p = self.position
        b = self.tree.instantiate("scenes/ebullet.scene")
        b.position = Vec3(p.x, 0.0, p.z + 0.7)
        sp = ship.position
        dx = sp.x - p.x
        dz = sp.z - p.z
        length = math.max(math.hypot(dx, dz), 0.01)
        b.set_linear_velocity(Vec3(dx / length * 14.0, 0.0, dz / length * 14.0))
        self.get_node("../../EBullets").add_child(b)

    # ---- dying ----
    def hit(self, d):
        if self.dead:
            return
        self.hp -= d
        if self.hp > 0:
            return
        self.dead = True
        self.tree.count("kills", 1)
        p = self.position
        fx = self.get_node("../../Fx")
        for i in range(3):
            s = self.tree.instantiate("scenes/spark.scene")
            s.position = p
            s.life_mode = i % 2
            fx.add_child(s)
        self.get_node("../../BoomSound").play()
        # parent and child queued in the same frame, in both orders
        if self.kind % 2 == 0:
            self.get_node("Shield").queue_free()
            self.queue_free()
        else:
            self.queue_free()
            self.get_node("Shield").queue_free()
        try:
            self.emit_with("died", self)
        except Exception:
            self.tree.count("die_caught", 1)  # never: a listener's error is not the emitter's


class Spawner(Node3D):
    def _ready(self):
        self.tree = self.get_tree()
        self.wave = 1
        self.timer = 0
        self.queue = []  # instantiated in _physics_process, enter the tree in _process
        self.held = []  # brains of dead enemies, resumed once later
        self.serial = 0
        self.faulty_due = True
        self.enemies = self.get_node("../Enemies")
        self.score = self.get_node("../Score")
        self.tracker = self.get_node("../Tracker")
        self.get_node("../Hud").connect("wave_up", self.on_wave_up)

    def on_wave_up(self, n):
        self.wave += 1
        self.faulty_due = True
        self.tree.set_meta("wave", self.wave)
        self.tree.count("waves", 1)

    def _physics_process(self, delta):
        self.timer -= 1
        if self.timer > 0:
            return
        w = min(self.wave, 8)
        self.timer = 34 - w * 3
        for i in range(3 + w):
            self.serial += 1
            e = self.tree.instantiate("scenes/enemy.scene")
            e.kind = self.serial
            e.points = 25 * w
            if self.faulty_due:
                e.faulty = 1
                self.faulty_due = False
            e.position = Vec3(-8.0 + (i * 16.0) / (2 + w), 0.0, -13.0)
            self.queue.append(e)
            if self.serial % 11 == 0:
                e.free()  # freed while it waits in the queue
            elif self.serial % 13 == 0:
                e.queue_free()  # queued before it enters the tree

    def _process(self, delta):
        for e in self.queue:
            if not is_valid(e):
                self.tree.count("cancel", 1)
                continue
            e.connect("died", self.score.add_kill)
            e.connect("died", self.on_died)
            e.connect("died", self.tracker.died_tail)
            self.enemies.add_child(e)
        self.queue = []
        if self.tree.frame() % 5 == 0 and len(self.held) > 0:
            for g in self.held:
                try:
                    next(g)
                    self.tree.count("held_ran", 1)
                except StopIteration:
                    self.tree.count("held_end", 1)
                except Exception:
                    self.tree.count("held_err", 1)
            self.held = []
        if self.tree.frame() % 4 == 0:
            self.tree.count("sig", 1)
            try:
                self.emit("pulse")
            except Exception:
                self.tree.count("pulse_caught", 1)  # never: the brain's error is the listener's

    def on_died(self, enemy):
        if enemy.gen is not None:
            if enemy.kind % 4 == 1:
                self.held.append(enemy.gen)  # suspended inside a sub-generator, the node about to go
                self.tree.count("held", 1)
            else:
                self.tree.count("aband", 1)  # never resumed again (a try/finally left open)
        if enemy.kind % 3 == 0:
            enemy.free()  # the emitter, freed at once inside its own emit
            self.tree.count("freed_in_emit", 1)
        else:
            enemy.queue_free()
