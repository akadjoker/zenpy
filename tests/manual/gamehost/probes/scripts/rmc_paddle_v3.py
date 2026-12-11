# v3 of the paddle of probes/reload_mid_callback.scene
SPEED = 3


class Paddle(Body3D):
    VERSION = 3
    hits = 0

    def _ready(self):
        self.hits = 0
        self.notes = []

    def other(self):
        return "v3.other"

    def on_hit(self):
        return "v3.on_hit"

    def _process(self, delta):
        pass
