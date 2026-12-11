# a generator suspended inside try/finally; the instance is reloaded and v2 has no field for it
class Fin(Node3D):
    def _ready(self):
        self.g = self.body()
        print("[2d] Fin v1 started the generator:", next(self.g))

    def body(self):
        try:
            yield "inside try"
            yield "second"
        finally:
            print("[2d] the finally of Fin.body ran")
            self.get_tree().count("fin_ran", 1)

    def _process(self, delta):
        if self.get_tree().frame() == 6:
            ok = self.get_tree().reload_script("scripts/rie_fin.py", "scripts/rie_fin_v2.py")
            collect()
            collect()
            print("[2d] Fin reloaded to v2 (no field g), collected twice:", ok)
