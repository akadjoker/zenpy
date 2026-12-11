# Uses of a freed node through a script reference: is_valid is False and every native method or property raises a
# RuntimeError (no crash under valgrind). The add_child lines showed bug 173: add_child reports its error with
# runtime_error() and returns, and the label was printed twice because the script ran on after the error.
class Root(Node3D):
    def _ready(self):
        self.kid = self.get_node("Kid")
        self.mesh = self.get_node("Mesh")
        self.frames = 0
        self.kid.queue_free()
        self.mesh.queue_free()

    def attempt(self, label, fn):
        try:
            print(label, "->", fn())
        except Exception as e:
            print(label, "raises", type(e).__name__, e)

    def _process(self, delta):
        self.frames += 1
        if self.frames != 2:
            return
        k = self.kid
        m = self.mesh
        self.attempt("is_valid", lambda: is_valid(k))
        self.attempt("== None", lambda: k == None)
        self.attempt("str", lambda: len(str(k)) > 0)
        self.attempt("read position", lambda: k.position)
        def write_pos():
            k.position = Vec3(1.0, 2.0, 3.0)
            return "written"
        self.attempt("write position", write_pos)
        def aug_x():
            k.position.x += 1.0
            return "aug done"
        self.attempt("position.x += 1", aug_x)
        self.attempt("read size", lambda: k.size)
        self.attempt("velocity", lambda: k.get_linear_velocity())
        self.attempt("color", lambda: m.color)
        def set_color():
            m.color = Color(1, 0, 0, 1)
            return "set"
        self.attempt("set color", set_color)
        self.attempt("name", lambda: k.name)
        self.attempt("is_in_group", lambda: k.is_in_group("x"))
        self.attempt("add_child(stale)", lambda: self.add_child(k))
        self.attempt("connect on stale", lambda: k.connect("s", self.attempt))
        self.attempt("instance field on stale", lambda: setattr(k, "hp", 3) or k.hp)
        self.get_tree().quit()

