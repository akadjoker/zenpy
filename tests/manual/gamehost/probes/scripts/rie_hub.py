# the emitter; v1
class Hub(Node3D):
    VERSION = 1

    def _ready(self):
        for n in ["L1", "L2", "O1", "L3", "O2"]:
            self.connect("ping", self.get_node(n).on_ping)
        self.connect("pong", self.get_node("O1").on_pong)
        self.connect("pong", self.get_node("O2").on_pong)
        self.connect("pong", self.after_pong)

    def after_pong(self):
        print("[2b] Hub.after_pong (v1 code), VERSION", type(self).VERSION, "valid", is_valid(self))

    def _process(self, delta):
        f = self.get_tree().frame()
        if f == 1 or f == 2:
            print("[2a] frame", f, "emit ping")
            self.emit("ping")
            print("[2a] after the emit, the Lis nodes: ", [type(self.get_node(n)).VERSION for n in ["L1", "L2", "L3"]])
        elif f == 3:
            print("[2b] frame 3 emit pong (Hub v1)")
            self.emit("pong")
            try:
                print("[2b] back in Hub v1 _process: get_node ->", self.get_node("O1") is not None)
            except Exception as e:
                print("[2b] back in Hub v1 _process: get_node raises", type(e).__name__, e)
        elif f == 12:
            self.get_tree().quit()
