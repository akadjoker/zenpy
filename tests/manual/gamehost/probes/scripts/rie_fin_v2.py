class Fin(Node3D):
    def _process(self, delta):
        if self.get_tree().frame() == 8:
            collect()
            print("[2d] Fin v2 frame 8, collected again")
