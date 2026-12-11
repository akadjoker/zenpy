# v1 of the paddle of probes/reload_mid_callback.scene
SPEED = 1


class Paddle(Body3D):
    VERSION = 1
    hits = 0

    def _ready(self):
        self.hits = 0
        self.notes = []

    def other(self):
        return "v1.other"

    def helper(self):
        ok = self.get_tree().reload_script("scripts/rmc_paddle.py", "scripts/rmc_paddle_v2.py")
        collect()  # the old class is held only by these frames and the old instance now
        self.notes.append("helper after reload")
        return ok

    def try_native(self, label):
        try:
            p = self.position
            print(label, "self.position ->", p)
        except Exception as e:
            print(label, "self.position raises", type(e).__name__, e)

    def on_hit(self):
        return "v1.on_hit"

    def _process(self, delta):
        if self.get_tree().frame() != 1:
            return
        print("[1a] v1 _process, Paddle.VERSION", Paddle.VERSION)
        ok = self.helper()
        print("[1a] back in the old _process; reload returned", ok)
        self.hits += 1
        print("[1a] old self: hits", self.hits, "notes", self.notes, "type VERSION", type(self).VERSION)
        print("[1a] old self.other():", self.other())
        print("[1a] global Paddle.VERSION now", Paddle.VERSION, "SPEED", SPEED)
        self.try_native("[1a] old")
        try:
            self.get_parent()
        except Exception as e:
            print("[1a] old self.get_parent() raises", type(e).__name__, e)
