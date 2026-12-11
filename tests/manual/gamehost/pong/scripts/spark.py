class Spark(Node3D):
    life = 20

    def _ready(self):
        self._age = 0
        self.get_node("Burst").emit_burst(8)
        # listens to the game, and is freed long before the next signal
        self.get_parent().connect("round_reset", self.on_reset)

    def on_reset(self):
        self._age = 0

    def _process(self, delta):
        self._age += 1
        if self._age >= self.life:
            self.queue_free()
