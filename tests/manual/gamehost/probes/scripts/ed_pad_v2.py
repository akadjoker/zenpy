VERSION = 2


# the top level runs in the game VM while the editor VM is inside its game_reload native: a dict with instance keys
# here too (the thread's running VM is the game's now)
class Key:
    def __init__(self, v):
        self.v = v

    def __hash__(self):
        return hash(self.v)

    def __eq__(self, o):
        return isinstance(o, Key) and self.v == o.v


_d = {Key(1): "g1", Key(2): "g2"}
assert _d[Key(2)] == "g2"


class Pad(Body3D):
    VERSION = 2

    def version(self):
        return "pad v2"
