# three listeners of Hub.ping; v1
class Lis(Node3D):
    VERSION = 1

    def on_ping(self):
        try:
            z = self.position.z
            native = "ok"
        except Exception as e:
            native = type(e).__name__
        print("[2a]  ", self.get_name() if is_valid(self) else "(old)", "v1 on_ping, valid", is_valid(self), "native", native)
        if is_valid(self) and self.get_name() == "L2" and self.get_tree().frame() == 1:
            ok = self.get_tree().reload_script("scripts/rie_lis.py", "scripts/rie_lis_v2.py")
            print("[2a]   L2 reloaded rie_lis.py:", ok)
