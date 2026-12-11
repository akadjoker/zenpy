class Notifier(Node3D):
    def notify(self):
        ok = self.get_tree().reload_script("scripts/rmc_paddle.py", "scripts/rmc_paddle_v3.py")
        return ok
