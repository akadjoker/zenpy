import math


class Menu(Node3D):
    def _ready(self):
        self._time = 0.0
        self._frames = 0
        self._starting = -1.0
        # a node the script makes: its wrapper owns it until add_child gives it to the tree
        marker = Node3D()
        marker.name = "Marker"
        self.add_child(marker)
        self._marker = marker
        # one that never enters the tree: the collector frees it with its wrapper
        orphan = Node3D()
        orphan.name = "Orphan"

    def _process(self, delta):
        self._time = self._time + delta
        self._frames += 1
        ball = self.get_node("Ball")
        if ball != None:
            x = math.sin(self._time * 1.5) * 3.0
            y = 1.2 + abs(math.sin(self._time * 4.0)) * 0.8
            ball.position = Vec3(x, y, 0.0)
        if self._frames == 10:
            self._marker.queue_free()
        if self._frames == 12:
            # the marker was freed: the reference the script kept must raise, not crash
            tree = self.get_tree()
            try:
                self._marker.get_name()
            except Exception:
                tree.set_meta("stale", tree.get_meta("stale", 0) + 1)
        if self._starting >= 0.0:
            self._starting = self._starting - delta
            if self._starting < 0.0:
                self.get_tree().change_scene("scenes/game.scene")
        elif keyboard_check_pressed(KEY_ENTER) or self._frames >= 40:
            self.get_node("StartSound").play()
            self._starting = 0.2
