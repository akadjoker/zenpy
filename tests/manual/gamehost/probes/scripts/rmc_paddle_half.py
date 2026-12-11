# the top level fails half way: the class and SPEED are already defined when the division runs
SPEED = 99


class Paddle(Body3D):
    VERSION = 99

    def on_hit(self):
        return "half.on_hit"


EXTRA = "only in half"
boom = 1 // 0
AFTER = "never"
