# the emitter; v2
class Hub(Node3D):
    VERSION = 2

    def after_pong(self):
        print("[2b] Hub.after_pong v2")

    def _process(self, delta):
        f = self.get_tree().frame()
        if f == 4:
            print("[2b] frame 4: Hub v2 _process; emit pong")
            self.emit("pong")
        elif f == 12:
            self.get_tree().quit()
