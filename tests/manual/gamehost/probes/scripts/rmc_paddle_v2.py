# v2 of the paddle of probes/reload_mid_callback.scene
SPEED = 2


class Paddle(Body3D):
    VERSION = 2
    hits = 0

    def _ready(self):
        self.hits = 0
        self.notes = []

    def other(self):
        return "v2.other"

    def try_native(self, label):
        try:
            p = self.position
            print(label, "self.position ->", p.z)
        except Exception as e:
            print(label, "self.position raises", type(e).__name__, e)

    # 1b: called by Root._process; Notifier.notify reloads this script while this frame is on the stack
    def on_hit(self):
        self.hits += 10
        r = self.get_parent().get_node("Other").notify()
        collect()
        print("[1b] back in v2 on_hit after the reload; notify returned", r, "hits", self.hits, "other()", self.other())
        self.try_native("[1b] v2 (old now)")
        return "v2.on_hit"

    def _process(self, delta):
        pass
