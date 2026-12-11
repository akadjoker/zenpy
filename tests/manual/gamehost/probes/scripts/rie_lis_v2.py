# three listeners of Hub.ping; v2 (the instances made by the reload are not connected: _ready does not run)
class Lis(Node3D):
    VERSION = 2

    def on_ping(self):
        print("[2a]  ", self.get_name(), "v2 on_ping")
