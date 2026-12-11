class Lis(Node3D):
    def on_hit(self, f):
        print("[4]   v1 on_hit", self.get_name() if is_valid(self) else "(old instance)", f)
        if f == 2 and is_valid(self) and self.get_name() == "L":
            self.get_tree().reload_script("scripts/cbn_lis.py", "scripts/cbn_lis_v2.py")
            print("[4]   L reloaded cbn_lis.py to v2 in the middle of the emit")
