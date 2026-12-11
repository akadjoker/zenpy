import math


class Game(Node3D):
    win_score = 7

    def _ready(self):
        self.tree = self.get_tree()
        self._left = 0
        self._right = 0
        self._goals = 0
        self._winner = -1
        self._end_timer = 0.0
        self._shake = 0.0
        self._reset_pending = False
        self._oops_done = False
        self._resets = 0
        self.tree.set_meta("left", 0)
        self.tree.set_meta("right", 0)
        self.connect("round_reset", self.on_round_reset)
        self.spawn_ball(1.0)
        # for the script reload (44c): a bound method and a closure over the right paddle's script instance; after
        # a reload of paddle.py they still hold the old instance
        right = self.get_node("PaddleRight")
        self._touches_of = right.read_touches
        self._peek = lambda: right._touches

    def spawn_ball(self, direction):
        ball = self.tree.instantiate("scenes/ball.scene")
        ball.direction = direction
        self.add_child(ball)
        # the ball listens to the game; it is freed at the next goal and the signal comes after
        self.connect("round_reset", ball.on_round_reset)
        self.tree.set_meta("last_ball", ball)
        return ball

    def on_round_reset(self):
        self._resets += 1

    def goal_scored(self, side):
        if self._winner >= 0:
            return
        if side == 0:
            self._left += 1
        else:
            self._right += 1
        self._goals += 1
        self.tree.set_meta("left", self._left)
        self.tree.set_meta("right", self._right)
        old = self.get_node("Ball")
        old.name = "OldBall"
        old.burst(30)
        old.queue_free()
        self.get_node("GoalSound").play()
        self._shake = 1.0
        if self._left >= self.win_score or self._right >= self.win_score:
            self._winner = side
            self.get_node("Confetti").emit_burst(300)
            self.get_node("WinSound").play()
            self.tree.set_meta("winner", side)
            self._end_timer = 0.5
            return
        if side == 0:
            self.spawn_ball(-1.0)
        else:
            self.spawn_ball(1.0)
        self._reset_pending = True

    def _process(self, delta):
        try:
            t = self._touches_of()
            self.tree.count("cb_ok", 1)
        except Exception:
            self.tree.count("cb_stale", 1)
        self.tree.set_meta("peek", self._peek())
        if self._reset_pending:
            self._reset_pending = False
            self.emit("round_reset")
        if self._goals == 3 and not self._oops_done:
            # an error on purpose, once a lap: the engine reports it and the game goes on
            self._oops_done = True
            ratio = self._left / (self._goals - 3)
        if self._shake > 0.0:
            self._shake = math.max(self._shake - delta * 2.5, 0.0)
            a = 0.35 * self._shake * self._shake
            self.get_node("Camera").position = Vec3(math.random(-a, a), 13.0 + math.random(-a, a), 11.0)
        if self._end_timer > 0.0:
            self._end_timer = self._end_timer - delta
            if self._end_timer <= 0.0:
                self.tree.change_scene("scenes/credits.scene")
