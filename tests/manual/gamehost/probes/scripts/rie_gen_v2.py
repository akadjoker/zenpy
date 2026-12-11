# v2: the field g (the old generator) is copied to the new instance and resumed by the new code
class Walker(Node3D):
    VERSION = 2
    g = None

    def resume(self, who):
        try:
            print("[2c] v2 resume by", who, "->", next(self.g))
        except StopIteration:
            print("[2c] v2 resume by", who, ": StopIteration")

    def _process(self, delta):
        f = self.get_tree().frame()
        if 5 <= f <= 9:
            self.resume("_process")
