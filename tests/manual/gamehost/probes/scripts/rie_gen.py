# a generator of the reloaded class reloads its own script in its body, then yields; v1
class Walker(Node3D):
    VERSION = 1

    def _ready(self):
        self.g = self.walk()

    def walk(self):
        n = 0
        while True:
            n += 1
            if n == 3:
                ok = self.get_tree().reload_script("scripts/rie_gen.py", "scripts/rie_gen_v2.py")
                collect()
                print("[2c] walk (v1) reloaded its own script:", ok)
            try:
                z = self.position.z
                native = "ok"
            except Exception as e:
                native = type(e).__name__
            yield "v1 step " + str(n) + " native " + native

    def resume(self, who):
        print("[2c] v1 resume by", who, "->", next(self.g))

    def _process(self, delta):
        f = self.get_tree().frame()
        if 5 <= f <= 9:
            self.resume("_process")
