# The chain: Enemy.died -> Score.add_kill -> score_changed -> Hud.on_score -> (every 1000 points) wave_up ->
# Spawner.on_wave_up and Tracker.on_wave (which rewires the listeners of the score_changed being emitted).


class Score(Node):
    def _ready(self):
        self.tree = self.get_tree()
        self.total = 0

    def add_kill(self, enemy):
        self.total += enemy.points
        self.tree.set_meta("score", self.total)
        self.tree.count("sig", 1)
        self.emit_with("score_changed", self.total)


class Hud(Node):
    def _ready(self):
        self.tree = self.get_tree()
        self.marks = 0
        self.blink = self.blinker()
        self.get_node("../Score").connect("score_changed", self.on_score)

    def blinker(self):
        n = 0
        while True:
            n += 1
            self.tree.count("blink", 1)
            yield n

    def on_score(self, total):
        # a generator resumed inside a signal callback, under the native emit
        v = next(self.blink)
        if total // 1000 > self.marks:
            self.marks = total // 1000
            self.tree.count("sig", 1)
            self.emit_with("wave_up", self.marks)


class Tracker(Node):
    def _ready(self):
        self.tree = self.get_tree()
        self.score = self.get_node("../Score")
        self.calls = 0
        self.added = False
        self.wire()
        self.get_node("../Hud").connect("wave_up", self.on_wave)

    def wire(self):
        s = self.score
        for f in [self.once, self.cutter, self.victim, self.adder, self.failing, self.late]:
            s.disconnect("score_changed", f)
        s.connect("score_changed", self.once)
        s.connect("score_changed", self.cutter)
        s.connect("score_changed", self.victim)
        s.connect("score_changed", self.adder)
        s.connect("score_changed", self.failing)
        self.added = False

    def on_wave(self, n):
        # runs inside the score_changed emit: its listeners change under it
        self.wire()

    def once(self, total):
        self.tree.count("once", 1)
        self.score.disconnect("score_changed", self.once)

    def cutter(self, total):
        # the next listener is cut in the same emit, before it runs
        self.score.disconnect("score_changed", self.victim)

    def victim(self, total):
        self.tree.count("victim", 1)

    def adder(self, total):
        if not self.added:
            self.added = True
            # connected during the emit: runs from the next emit on
            self.score.connect("score_changed", self.late)
            self.tree.count("late_wired", 1)

    def late(self, total):
        self.tree.count("late", 1)

    def failing(self, total):
        self.calls += 1
        self.tree.count("failing", 1)
        if self.calls % 9 == 0:
            # on purpose: the emit sits in a try (bug 172), the message must show. Not self.not_there (bug 134 reads
            # None) nor a missing dict key (None outside strict mode)
            missing = [1, 2][self.calls]

    def died_tail(self, enemy):
        # the third listener of died: does not run when the second freed the emitter
        self.tree.count("tail", 1)
