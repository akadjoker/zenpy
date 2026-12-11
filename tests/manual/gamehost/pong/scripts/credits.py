class Credits(Node3D):
    def _ready(self):
        tree = self.get_tree()
        self._t = 0.0
        tree.set_meta("laps", tree.get_meta("laps", 0) + 1)
        # a node of the game scene, freed with it: using it must raise, not crash
        ball = tree.get_meta("last_ball", None)
        try:
            ball.get_name()
        except Exception:
            tree.set_meta("stale", tree.get_meta("stale", 0) + 1)
        self.get_node("Fanfare").play()
        self.get_node("Confetti").emit_burst(50 + 10 * tree.get_meta("winner", 0))

    def _process(self, delta):
        self._t = self._t + delta
        if self._t > 0.5:
            self.get_tree().change_scene("scenes/menu.scene")
