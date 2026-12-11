class Game(Node3D):
    def _process(self, delta):
        f = self.get_tree().frame()
        if f == 4:
            self.get_tree().change_scene("editor_reload2.scene")
        elif f == 9:
            self.get_tree().quit()
