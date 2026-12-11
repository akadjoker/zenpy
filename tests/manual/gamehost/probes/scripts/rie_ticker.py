# resumes the walker from inside an emit (a lambda: not a bound method of an instance that a reload leaves behind)
class Ticker(Node3D):
    def _ready(self):
        me = self
        self.connect("tick", lambda: me.get_node("../Walker").resume("emit"))

    def _process(self, delta):
        f = self.get_tree().frame()
        if 5 <= f <= 9:
            self.emit("tick")
