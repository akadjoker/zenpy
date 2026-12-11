class Other(Node3D):
    def on_ping(self):
        print("[2a]  ", self.get_name(), "Other.on_ping")

    def on_pong(self):
        print("[2b]  ", self.get_name(), "Other.on_pong")
        if self.get_name() == "O1" and self.get_tree().frame() == 3:
            ok = self.get_tree().reload_script("scripts/rie_hub.py", "scripts/rie_hub_v2.py")
            print("[2b]   O1 reloaded the emitter's script:", ok)
