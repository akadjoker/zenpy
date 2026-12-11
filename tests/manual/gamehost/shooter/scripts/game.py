class Game(Node3D):
    def _ready(self):
        self.tree = self.get_tree()
        self.tree.count("games", 1)
        self.tree.set_meta("score", 0)
        self.tree.set_meta("wave", 1)


class GameOver(Node):
    def _ready(self):
        self.t = 0
        self.get_tree().count("gameovers", 1)

    def _process(self, delta):
        self.t += 1
        if self.t == 60:
            self.get_tree().change_scene("scenes/game.scene")
