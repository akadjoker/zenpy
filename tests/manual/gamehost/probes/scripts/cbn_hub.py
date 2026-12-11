class Hub(Node3D):
    def _ready(self):
        l = self.get_node("L")
        self.connect("hit", l.on_hit)
        self.connect_by_name("hit", l, "on_hit")
        self.connect_by_name("hit", self.get_node("Gone"), "on_hit")

    def _process(self, delta):
        f = self.get_tree().frame()
        if f == 4:
            print("[4] frame 4: reload to v3 (on_hit removed)")
            self.get_tree().reload_script("scripts/cbn_lis.py", "scripts/cbn_lis_v3.py")
        elif f == 5:
            print("[4] frame 5: back to v2")
            self.get_tree().reload_script("scripts/cbn_lis.py", "scripts/cbn_lis_v2.py")
        elif f == 6:
            self.get_node("Gone").free()
        elif f == 8:
            self.get_tree().quit()
        if f >= 1:
            print("[4] frame", f, "emit hit")
            self.emit_with("hit", f)
