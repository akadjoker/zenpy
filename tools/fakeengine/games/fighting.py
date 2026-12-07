# Two-player fighting game with frame data and rollback netcode: every frame is saved, 8 are rewound and resimulated.
import math
import random

STAGE = 14.0
ROLLBACK = 8
BUTTONS = ("left", "right", "up", "down", "punch", "kick", "block", "special")

# name: startup, active, recovery, damage, reach, height, hitstun, blockstun, push
MOVES = {
    "jab": (3, 2, 7, 4, 1.4, "high", 12, 8, 0.3),
    "cross": (6, 3, 12, 8, 1.7, "high", 18, 12, 0.5),
    "sweep": (9, 3, 20, 10, 2.0, "low", 30, 16, 0.9),
    "kick": (7, 4, 14, 9, 2.1, "mid", 20, 14, 0.6),
    "uppercut": (4, 5, 24, 14, 1.3, "mid", 36, 18, 0.4),
    "fireball": (14, 2, 26, 7, 1.0, "mid", 16, 10, 0.5),
}
CANCELS = {"jab": ["jab", "cross", "kick"], "cross": ["sweep", "uppercut"], "kick": ["fireball"]}
MOTIONS = [("fireball", ["down", "right", "punch"]), ("uppercut", ["right", "down", "punch"])]


def blank_input():
    return {name: False for name in BUTTONS}


def pack(inputs):
    return sum(1 << i for i, name in enumerate(BUTTONS) if inputs[name])


def unpack(bits):
    return {name: bool(bits >> i & 1) for i, name in enumerate(BUTTONS)}


class Fighter:
    max_health = 100

    def __init__(self, x, facing):
        self.data = {"x": x, "y": 0.0, "vx": 0.0, "vy": 0.0, "facing": facing, "health": self.max_health,
                     "state": "idle", "frame": 0, "move": None, "stun": 0, "hit": False, "meter": 0,
                     "combo": 0, "history": [], "wins": 0}

    def get(self, key):
        return self.data[key]

    def change(self, state, move=None):
        d = self.data
        d["state"] = state
        d["move"] = move
        d["frame"] = 0
        d["hit"] = False

    def snapshot(self):
        copy = dict(self.data)
        copy["history"] = self.data["history"][:]
        return copy

    def restore(self, saved):
        self.data = dict(saved)
        self.data["history"] = saved["history"][:]

    def remember(self, inputs):
        d = self.data
        pressed = [name for name in BUTTONS if inputs[name]]
        if d["facing"] < 0:
            pressed = [{"left": "right", "right": "left"}.get(name, name) for name in pressed]
        key = "+".join(pressed)
        history = d["history"]
        if not history or history[-1][0] != key:
            history.append((key, 1))
        else:
            history[-1] = (key, history[-1][1] + 1)
        if len(history) > 12:
            history.pop(0)

    def motion(self):
        keys = [k for k, frames in self.data["history"] if frames < 20]
        for name, wanted in MOTIONS:
            index = 0
            for key in keys:
                if wanted[index] in key.split("+"):
                    index += 1
                    if index == len(wanted):
                        return name
        return None

    def wanted_move(self, inputs):
        special = self.motion() if inputs["punch"] else None
        if inputs["special"] and self.data["meter"] >= 25:
            return "uppercut" if inputs["down"] else "fireball"
        if special:
            return special
        if inputs["punch"]:
            return "cross" if inputs["right"] or inputs["left"] else "jab"
        if inputs["kick"]:
            return "sweep" if inputs["down"] else "kick"
        return None

    def step(self, inputs, other):
        d = self.data
        self.remember(inputs)
        d["frame"] += 1
        state = d["state"]
        if state in ("idle", "walk", "block"):
            d["facing"] = 1 if other.data["x"] >= d["x"] else -1
            move = self.wanted_move(inputs)
            if move:
                if move in ("fireball", "uppercut") and inputs["special"]:
                    d["meter"] -= 25
                self.change("attack", move)
            elif inputs["up"]:
                d["vy"] = 0.42
                d["vx"] = 0.12 * (inputs["right"] - inputs["left"])
                self.change("jump")
            elif inputs["block"]:
                d["vx"] = 0.0
                if state != "block":
                    self.change("block")
            else:
                direction = inputs["right"] - inputs["left"]
                d["vx"] = 0.09 * direction
                new = "walk" if direction else "idle"
                if state != new:
                    self.change(new)
        elif state == "attack":
            startup, active, recovery = MOVES[d["move"]][:3]
            d["vx"] *= 0.7
            move = self.wanted_move(inputs)
            if d["hit"] and move in CANCELS.get(d["move"], []) and d["frame"] > startup:
                self.change("attack", move)
            elif d["frame"] >= startup + active + recovery:
                self.change("idle")
        elif state == "jump":
            d["vy"] -= 0.025
            if d["y"] + d["vy"] <= 0.0:
                d["y"], d["vy"], d["vx"] = 0.0, 0.0, 0.0
                self.change("idle")
            elif inputs["kick"] and d["frame"] == 8:
                d["move"] = "kick"
        elif state in ("hitstun", "blockstun"):
            d["stun"] -= 1
            d["vx"] *= 0.85
            if d["stun"] <= 0:
                d["combo"] = 0
                self.change("idle")
        elif state == "down":
            if d["frame"] > 45:
                self.change("idle")
        d["x"] = max(-STAGE, min(STAGE, d["x"] + d["vx"]))
        d["y"] = max(0.0, d["y"] + d["vy"])

    def attacking(self):
        d = self.data
        if d["state"] != "attack" or d["hit"]:
            return None
        startup, active = MOVES[d["move"]][:2]
        return MOVES[d["move"]] if startup <= d["frame"] < startup + active else None

    def receive(self, move, attacker):
        startup, active, recovery, damage, reach, height, hitstun, blockstun, push = move
        d = self.data
        blocking = d["state"] == "block" and height != "low"
        away = attacker.data["facing"]
        if blocking:
            d["health"] -= damage // 6
            d["stun"] = blockstun
            self.change("blockstun")
        else:
            scaled = max(1, damage * max(3, 10 - d["combo"]) // 10)
            d["health"] -= scaled
            d["combo"] += 1
            d["stun"] = hitstun
            self.change("down" if height == "low" else "hitstun")
        d["vx"] = away * push * 0.25
        attacker.data["hit"] = True
        attacker.data["meter"] = min(100, attacker.data["meter"] + damage)


class Match:
    def __init__(self):
        self.fighters = [Fighter(-4.0, 1), Fighter(4.0, -1)]
        self.shots = []
        self.frame = 0
        self.timer = 99 * 60
        self.rounds = 0
        self.feed = []

    def snapshot(self):
        return {"fighters": [f.snapshot() for f in self.fighters], "shots": [dict(s) for s in self.shots],
                "frame": self.frame, "timer": self.timer, "rounds": self.rounds, "feed": list(self.feed)}

    def restore(self, saved):
        for fighter, data in zip(self.fighters, saved["fighters"]):
            fighter.restore(data)
        self.shots = [dict(s) for s in saved["shots"]]
        self.frame = saved["frame"]
        self.timer = saved["timer"]
        self.rounds = saved["rounds"]
        self.feed = saved["feed"][:]

    def advance(self, inputs):
        self.frame += 1
        self.timer -= 1
        a, b = self.fighters
        a.step(inputs[0], b)
        b.step(inputs[1], a)
        for me, other, owner in ((a, b, 0), (b, a, 1)):
            if me.data["state"] == "attack" and me.data["move"] == "fireball" and me.data["frame"] == 14:
                self.shots.append({"x": me.data["x"], "dir": me.data["facing"], "owner": owner, "life": 90})
            move = me.attacking()
            if move and me.data["move"] != "fireball":
                reach = move[4]
                if abs(me.data["x"] - other.data["x"]) <= reach and abs(me.data["y"] - other.data["y"]) < 1.5:
                    if other.data["state"] != "down":
                        other.receive(move, me)
                        self.feed.append(f"{self.frame}:{owner + 1}{me.data['move'] or 'hit'}")
        for shot in self.shots:
            shot["x"] += shot["dir"] * 0.22
            shot["life"] -= 1
            target = self.fighters[1 - shot["owner"]]
            if abs(target.data["x"] - shot["x"]) < 0.6 and target.data["y"] < 1.0 and target.data["state"] != "down":
                target.receive(MOVES["fireball"], self.fighters[shot["owner"]])
                shot["life"] = 0
        self.shots = [s for s in self.shots if s["life"] > 0 and abs(s["x"]) <= STAGE]
        gap = a.data["x"] - b.data["x"]
        if abs(gap) < 0.8:
            push = (0.8 - abs(gap)) / 2 * (1 if gap >= 0 else -1)
            a.data["x"] += push
            b.data["x"] -= push
        self.feed = self.feed[-8:]
        if min(a.data["health"], b.data["health"]) <= 0 or self.timer <= 0:
            self.next_round()

    def next_round(self):
        a, b = self.fighters
        winner = 0 if a.data["health"] >= b.data["health"] else 1
        wins = [a.data["wins"], b.data["wins"]]
        wins[winner] += 1
        self.rounds += 1
        self.timer = 99 * 60
        self.shots = []
        self.fighters = [Fighter(-4.0, 1), Fighter(4.0, -1)]
        for fighter, count in zip(self.fighters, wins):
            fighter.data["wins"] = count
        self.feed.append("round %d to P%d" % (self.rounds, winner + 1))

    def checksum(self):
        total = self.frame * 31 + self.timer
        for f in self.fighters:
            d = f.data
            for key in sorted(d):
                value = d[key]
                if isinstance(value, float):
                    value = int(value * 1000)
                elif isinstance(value, str):
                    value = sum(map(ord, value))
                elif isinstance(value, list):
                    value = len(value)
                elif value is None:
                    value = -1
                total = (total * 33 + int(value)) % 1000000007
        for shot in self.shots:
            total = (total * 33 + int(shot["x"] * 1000)) % 1000000007
        return total


class Game(Node):
    def _ready(self):
        self.rng = random.Random(5)
        self.bout = Match()
        self.states = {}
        self.inputs = {}
        self.confirmed = 0
        self.mispredictions = 0
        self.resimulated = 0
        self.desyncs = 0
        self.truth = Match()
        self.scratch = Match()
        self.remote_held = 0

    def local_input(self):
        inputs = blank_input()
        keys = {"left": KEY_A, "right": KEY_D, "up": KEY_W, "down": KEY_S, "punch": KEY_J, "kick": KEY_K,
                "block": KEY_L, "special": KEY_E}
        for name, key in keys.items():
            inputs[name] = keyboard_check(key)
        phase = (frame_count() // 20) % 6
        if phase in (1, 2):
            inputs["right"] = True
        if phase == 3 and frame_count() % 7 == 0:
            inputs["punch"] = True
        if phase == 5 and frame_count() % 9 == 0:
            inputs["kick"] = True
        return inputs

    def remote_input(self):
        if self.rng.random() < 0.12:
            weights = [("left", 5), ("right", 2), ("up", 1), ("down", 2), ("punch", 4), ("kick", 3), ("block", 2),
                       ("special", 1)]
            bag = [name for name, w in weights for _ in range(w)]
            chosen = set(self.rng.sample(bag, self.rng.randint(0, 2)))
            self.remote_held = pack({name: name in chosen for name in BUTTONS})
        return self.remote_held

    def _process(self, delta):
        bout = self.bout
        now = bout.frame
        local = pack(self.local_input())
        remote = self.remote_input()
        predicted = self.inputs[now - 1][1] if now - 1 in self.inputs else 0
        self.inputs[now] = [local, predicted, remote]
        self.states[now] = bout.snapshot()
        bout.advance([unpack(local), unpack(predicted)])

        # the remote input of ROLLBACK frames ago arrives now: rewind and play forward again
        target = now - ROLLBACK
        if target >= 0:
            used, actual = self.inputs[target][1], self.inputs[target][2]
            if used != actual:
                self.mispredictions += 1
                self.inputs[target][1] = actual
                for later in range(target + 1, now + 1):
                    self.inputs[later][1] = actual
            bout.restore(self.states[target])
            for frame in range(target, now + 1):
                self.states[frame] = bout.snapshot()
                mine, theirs = self.inputs[frame][0], self.inputs[frame][1]
                bout.advance([unpack(mine), unpack(theirs)])
                self.resimulated += 1
            self.truth.advance([unpack(self.inputs[target][0]), unpack(self.inputs[target][2])])
            self.confirmed = self.truth.checksum()
            if target + 1 in self.states:
                # the replayed state after `target` must be the one of a match that never rewound
                self.scratch.restore(self.states[target + 1])
                if self.scratch.checksum() != self.confirmed:
                    self.desyncs += 1
            del self.states[target]
            if target - 1 in self.inputs:
                del self.inputs[target - 1]
        a, b = bout.fighters
        bar = lambda f: ("#" * max(0, f.data["health"] // 5)).ljust(20, ".")
        hud_text(20, 20, f"P1 [{bar(a)}] {a.data['wins']}  {bout.timer // 60:02d}  {b.data['wins']} [{bar(b)}] P2")
        hud_text(20, 40, " | ".join(bout.feed[-3:]))
        hud_text(20, 60, f"{a.data['state']:<10}{a.data['move'] or '-':<10}{b.data['state']:<10}{b.data['move'] or '-'}")
