# The game: systems over the ECS, enemy AI, combat, items, doors, dialogue, save and load.
# One call to step(inp) is one frame at 60 Hz. inp is a dict: mx, my (-1, 0, 1), attack (bool),
# use (item name or None), talk (bool), choice (int, -1 for none).

import json
import math
from core import Rng, World, Events, describe
from level import TileMap, LEVEL, TILE, tile_of, move_and_collide
from content import Inventory, InventoryFull, Conversation, ITEMS

PLAYER_SPEED = 1.5
SAVE_VERSION = 3


def no_input():
    return {"mx": 0, "my": 0, "attack": False, "use": None, "talk": False, "choice": -1}


def center(body):
    return [body["x"] + body["w"] / 2.0, body["y"] + body["h"] / 2.0]


def dist(a, b):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return math.sqrt(dx * dx + dy * dy)


def fnv(text):
    h = 2166136261
    for c in text:
        h = ((h ^ (ord(c) & 255)) * 16777619) & 0xFFFFFFFF
    return h


class Game:
    def __init__(self, seed):
        self.seed = seed
        self.rng = Rng(seed)
        self.tmap = TileMap(LEVEL)
        self.world = World()
        self.events = Events()
        self.flags = {"slimes_killed": 0}
        self.inv = Inventory(6, 30)
        self.frame = 0
        self.talking = None
        self.won = False
        self.deaths = 0
        self.player = 0
        self.start = [0, 0]
        self.stats = {"hits": 0, "kills": 0, "shots": 0, "pickups": 0, "doors": 0, "paths": 0, "blocked": 0}
        self.wire_events()
        self.populate()

    # ------------------------------------------------------------ setup

    def wire_events(self):
        ev = self.events
        ev.on("killed", self.on_killed)
        ev.on("picked", self.on_picked)
        ev.on("player_down", self.on_player_down)
        ev.on("flag", self.on_flag)

    def populate(self):
        for sp in self.tmap.spawns:
            ch = sp[0]
            px = sp[1] * TILE + 2.0
            py = sp[2] * TILE + 2.0
            body = {"x": px, "y": py, "w": 12.0, "h": 12.0}
            if ch == "P":
                self.start = [px, py]
                self.player = self.world.spawn("player", {
                    "body": body, "health": {"hp": 10, "max": 10, "hurt_cd": 0},
                    "melee": {"dmg": 2, "range": 22.0, "cd": 18, "cool": 0}, "facing": {"x": 1, "y": 0}})
            elif ch == "s":
                self.world.spawn("slime", {
                    "body": body, "health": {"hp": 3, "max": 3, "hurt_cd": 0},
                    "ai": {"kind": "slime", "state": "wander", "timer": 0, "dir": [0, 0]},
                    "touch": {"dmg": 1}})
            elif ch == "g":
                tx = sp[1]
                ty = sp[2]
                self.world.spawn("guard", {
                    "body": body, "health": {"hp": 6, "max": 6, "hurt_cd": 0},
                    "ai": {"kind": "guard", "state": "patrol", "timer": 0, "path": [], "leg": 0,
                           "patrol": [[tx - 3, ty], [tx + 3, ty]], "home": [tx, ty], "lost": 0},
                    "melee": {"dmg": 2, "range": 18.0, "cd": 40, "cool": 0}})
            elif ch == "a":
                self.world.spawn("archer", {
                    "body": body, "health": {"hp": 4, "max": 4, "hurt_cd": 0},
                    "ai": {"kind": "archer", "state": "idle", "timer": 0, "path": []},
                    "shooter": {"cool": 30, "every": 75}})
            elif ch == "N":
                self.world.spawn("npc", {"body": body, "npc": {"name": "Nell", "talks": 0}})
            elif ch == "k":
                self.world.spawn("pickup", {"body": body, "pickup": {"item": "key", "n": 1}})
            elif ch == "h":
                self.world.spawn("pickup", {"body": body, "pickup": {"item": "potion", "n": 2}})
            elif ch == "c":
                self.world.spawn("pickup", {"body": body, "pickup": {"item": "coin", "n": 5 + self.rng.below(11)}})
            elif ch == "X":
                self.world.spawn("exit", {"body": body, "exit": {"open": False}})

    # ------------------------------------------------------------ event listeners

    def on_killed(self, data):
        self.stats["kills"] += 1
        if data["tag"] == "slime" and self.flags.get("quest_given", False):
            self.flags["slimes_killed"] += 1
            if self.flags["slimes_killed"] >= 3 and not self.flags.get("quest_done", False):
                self.events.emit("flag", {"name": "quest_done"})
        if self.rng.chance(40):
            body = data["body"]
            item = "coin" if self.rng.chance(70) else "arrow"
            self.world.spawn("pickup", {"body": {"x": body["x"], "y": body["y"], "w": 12.0, "h": 12.0},
                                        "pickup": {"item": item, "n": 1 + self.rng.below(3)}})

    def on_picked(self, data):
        self.stats["pickups"] += 1

    def on_flag(self, data):
        self.flags[data["name"]] = True
        if data["name"] == "rewarded":
            for y in range(self.tmap.h):
                for x in range(self.tmap.w):
                    if self.tmap.at(x, y) == "K":
                        self.tmap.open_door(x, y)
                        self.stats["doors"] += 1
            try:
                self.inv.add("sword", 1)
                self.world.get(self.player, "melee")["dmg"] += ITEMS["sword"].power
            except InventoryFull as e:
                self.events.emit("dropped", {"item": e.name, "why": e.why})

    def on_player_down(self, data):
        self.deaths += 1
        body = self.world.get(self.player, "body")
        body["x"] = self.start[0]
        body["y"] = self.start[1]
        hp = self.world.get(self.player, "health")
        hp["hp"] = hp["max"]
        hp["hurt_cd"] = 120
        coins = self.inv.count("coin")
        self.inv.take("coin", coins // 2)

    # ------------------------------------------------------------ frame

    def step(self, inp):
        self.frame += 1
        if self.talking is not None:
            self.converse(inp)
        else:
            self.player_system(inp)
        self.ai_system()
        self.melee_system()
        self.projectile_system()
        self.touch_system()
        self.pickup_system()
        self.health_system()
        self.events.drain(self.frame)
        for eid in self.world.flush():
            pass
        self.exit_system()

    def converse(self, inp):
        conv = self.talking
        if inp["choice"] < 0:
            return
        before = dict(self.flags)
        going = conv.choose(inp["choice"])
        for k in conv.flags:
            if conv.flags[k] and not before.get(k, False) and k != "slimes_killed":
                self.flags[k] = False
                self.events.emit("flag", {"name": k})
        if not going:
            self.talking = None

    def player_system(self, inp):
        w = self.world
        body = w.get(self.player, "body")
        if inp["use"] is not None:
            self.use_item(inp["use"])
        mx = inp["mx"]
        my = inp["my"]
        if mx != 0 or my != 0:
            w.get(self.player, "facing")["x"] = mx
            w.get(self.player, "facing")["y"] = my
            speed = PLAYER_SPEED
            t = tile_of(*center(body))
            if self.tmap.slows(t[0], t[1]):
                speed = speed * 0.5
            if mx != 0 and my != 0:
                speed = speed * 0.7071
            hit = move_and_collide(self.tmap, body, mx * speed, my * speed)
            if hit[0] or hit[1]:
                self.stats["blocked"] += 1
                self.try_door(body, mx if hit[0] else 0, my if hit[1] else 0)
        if inp["attack"]:
            m = w.get(self.player, "melee")
            if m["cool"] == 0:
                m["cool"] = m["cd"]
                self.swing(self.player)
        if inp["talk"]:
            me = center(body)
            for eid in w.query("npc", "body"):
                if dist(me, center(w.get(eid, "body"))) < 28.0:
                    w.get(eid, "npc")["talks"] += 1
                    self.talking = Conversation(dict(self.flags))
                    self.talking.transcript.append(self.talking.line())
                    self.events.emit("talk", {"npc": w.get(eid, "npc")["name"]})
                    break

    def try_door(self, body, dx, dy):
        c = center(body)
        tx = int((c[0] + dx * 10) // TILE)
        ty = int((c[1] + dy * 10) // TILE)
        ch = self.tmap.at(tx, ty)
        if ch == "D" and self.tmap.solid(tx, ty):
            if self.inv.take("key", 1):
                self.tmap.open_door(tx, ty)
                self.stats["doors"] += 1
                self.events.emit("door", {"x": tx, "y": ty, "keys_left": self.inv.count("key")})

    def use_item(self, name):
        if self.inv.count(name) == 0:
            return
        d = ITEMS[name]
        if d.kind == "heal":
            hp = self.world.get(self.player, "health")
            if hp["hp"] < hp["max"]:
                self.inv.take(name, 1)
                hp["hp"] = min(hp["max"], hp["hp"] + d.power)
                self.events.emit("healed", {"hp": hp["hp"]})

    def swing(self, attacker):
        w = self.world
        m = w.get(attacker, "melee")
        me = center(w.get(attacker, "body"))
        targets = []
        for eid in w.query("health", "body"):
            if eid == attacker or w.tags[eid] == "npc":
                continue
            if (attacker == self.player) == (eid == self.player):
                continue
            d = dist(me, center(w.get(eid, "body")))
            if d <= m["range"]:
                targets.append([d, eid])
        targets.sort()
        if len(targets) > 0:
            self.damage(targets[0][1], m["dmg"], attacker)

    def damage(self, eid, amount, source):
        hp = self.world.get(eid, "health")
        if hp is None or hp["hurt_cd"] > 0:
            return
        hp["hp"] -= amount
        hp["hurt_cd"] = 20
        self.stats["hits"] += 1
        if hp["hp"] <= 0:
            if eid == self.player:
                self.events.emit("player_down", {"by": self.world.tags.get(source, "?")})
            else:
                self.events.emit("killed", {"tag": self.world.tags[eid], "id": eid,
                                            "body": dict(self.world.get(eid, "body"))})
                self.world.kill(eid)

    # ------------------------------------------------------------ enemies

    def ai_system(self):
        w = self.world
        pbody = w.get(self.player, "body")
        pc = center(pbody)
        pt = tile_of(pc[0], pc[1])
        for eid in w.query("ai", "body"):
            ai = w.get(eid, "ai")
            body = w.get(eid, "body")
            ai["timer"] += 1
            kind = ai["kind"]
            if kind == "slime":
                self.slime(ai, body, pc)
            elif kind == "guard":
                self.guard(eid, ai, body, pc, pt)
            elif kind == "archer":
                self.archer(eid, ai, body, pc, pt)

    def slime(self, ai, body, pc):
        c = center(body)
        if dist(c, pc) < 5 * TILE:
            ai["state"] = "chase"
            dx = pc[0] - c[0]
            dy = pc[1] - c[1]
            n = math.sqrt(dx * dx + dy * dy)
            if n > 0.5:
                move_and_collide(self.tmap, body, dx / n * 0.6, dy / n * 0.6)
            return
        ai["state"] = "wander"
        if ai["timer"] % 40 == 1:
            ai["dir"] = self.rng.pick([[1, 0], [-1, 0], [0, 1], [0, -1], [0, 0]])
        hit = move_and_collide(self.tmap, body, ai["dir"][0] * 0.4, ai["dir"][1] * 0.4)
        if hit[0] or hit[1]:
            ai["dir"] = [-ai["dir"][0], -ai["dir"][1]]

    def follow_path(self, ai, body, speed):
        if len(ai["path"]) == 0:
            return True
        nxt = ai["path"][0]
        goal = [nxt[0] * TILE + TILE / 2.0, nxt[1] * TILE + TILE / 2.0]
        c = center(body)
        dx = goal[0] - c[0]
        dy = goal[1] - c[1]
        n = math.sqrt(dx * dx + dy * dy)
        if n <= speed:
            body["x"] += dx
            body["y"] += dy
            ai["path"].pop(0)
            return len(ai["path"]) == 0
        move_and_collide(self.tmap, body, dx / n * speed, dy / n * speed)
        return False

    def plan(self, ai, body, gx, gy):
        t = tile_of(*center(body))
        path = self.tmap.find_path(t[0], t[1], gx, gy, 600)
        self.stats["paths"] += 1
        ai["path"] = path if path is not None else []
        return path is not None

    def guard(self, eid, ai, body, pc, pt):
        c = center(body)
        t = tile_of(c[0], c[1])
        sees = dist(c, pc) < 8 * TILE and self.tmap.line_of_sight(t[0], t[1], pt[0], pt[1])
        st = ai["state"]
        if sees and st != "chase":
            ai["state"] = "chase"
            ai["timer"] = 0
            self.events.emit("alert", {"id": eid})
            st = "chase"
        if st == "patrol":
            if self.follow_path(ai, body, 0.8):
                ai["leg"] = 1 - ai["leg"]
                target = ai["patrol"][ai["leg"]]
                if not self.plan(ai, body, target[0], target[1]):
                    ai["patrol"][ai["leg"]] = list(ai["home"])
        elif st == "chase":
            if sees:
                ai["lost"] = 0
            else:
                ai["lost"] += 1
            if ai["lost"] > 90:
                ai["state"] = "return"
                self.plan(ai, body, ai["home"][0], ai["home"][1])
                return
            if ai["timer"] % 30 == 1 or len(ai["path"]) == 0:
                self.plan(ai, body, pt[0], pt[1])
            if dist(c, pc) > 14:
                self.follow_path(ai, body, 1.1)
            m = self.world.get(eid, "melee")
            if dist(c, pc) <= m["range"] and m["cool"] == 0:
                m["cool"] = m["cd"]
                self.swing(eid)
        elif st == "return":
            if self.follow_path(ai, body, 0.9):
                ai["state"] = "patrol"
                ai["path"] = []

    def archer(self, eid, ai, body, pc, pt):
        c = center(body)
        t = tile_of(c[0], c[1])
        d = dist(c, pc)
        sh = self.world.get(eid, "shooter")
        if sh["cool"] > 0:
            sh["cool"] -= 1
        if d > 9 * TILE:
            ai["state"] = "idle"
            return
        visible = self.tmap.line_of_sight(t[0], t[1], pt[0], pt[1])
        if d < 3 * TILE:
            ai["state"] = "flee"
            dx = c[0] - pc[0]
            dy = c[1] - pc[1]
            n = math.sqrt(dx * dx + dy * dy) + 0.0001
            move_and_collide(self.tmap, body, dx / n * 0.9, dy / n * 0.9)
        elif visible:
            ai["state"] = "aim"
            if sh["cool"] == 0:
                sh["cool"] = sh["every"]
                ang = math.atan2(pc[1] - c[1], pc[0] - c[0]) + (self.rng.unit() - 0.5) * 0.2
                self.stats["shots"] += 1
                self.world.spawn("arrow", {
                    "body": {"x": c[0] - 2, "y": c[1] - 2, "w": 4.0, "h": 4.0},
                    "proj": {"dx": math.cos(ang) * 3.0, "dy": math.sin(ang) * 3.0, "dmg": 1, "life": 120,
                             "owner": eid}})
        else:
            ai["state"] = "seek"
            if ai["timer"] % 45 == 1:
                self.plan(ai, body, pt[0], pt[1])
                ai["path"] = ai["path"][:3]
            self.follow_path(ai, body, 0.7)

    # ------------------------------------------------------------ other systems

    def melee_system(self):
        for eid in self.world.query("melee"):
            m = self.world.get(eid, "melee")
            if m["cool"] > 0:
                m["cool"] -= 1

    def projectile_system(self):
        w = self.world
        pc = center(w.get(self.player, "body"))
        for eid in w.query("proj", "body"):
            p = w.get(eid, "proj")
            body = w.get(eid, "body")
            p["life"] -= 1
            hit = move_and_collide(self.tmap, body, p["dx"], p["dy"])
            if hit[0] or hit[1] or p["life"] <= 0:
                w.kill(eid)
                continue
            if dist(center(body), pc) < 8.0:
                self.damage(self.player, p["dmg"], p["owner"])
                w.kill(eid)

    def touch_system(self):
        w = self.world
        pc = center(w.get(self.player, "body"))
        for eid in w.query("touch", "body"):
            if dist(center(w.get(eid, "body")), pc) < 12.0:
                self.damage(self.player, w.get(eid, "touch")["dmg"], eid)

    def pickup_system(self):
        w = self.world
        pc = center(w.get(self.player, "body"))
        for eid in w.query("pickup", "body"):
            if dist(center(w.get(eid, "body")), pc) < 12.0:
                pk = w.get(eid, "pickup")
                try:
                    got = self.inv.add(pk["item"], pk["n"])
                except InventoryFull as e:
                    continue
                if got < pk["n"]:
                    pk["n"] -= got
                else:
                    w.kill(eid)
                self.events.emit("picked", {"item": pk["item"], "n": got})

    def health_system(self):
        for eid in self.world.query("health"):
            hp = self.world.get(eid, "health")
            if hp["hurt_cd"] > 0:
                hp["hurt_cd"] -= 1

    def exit_system(self):
        w = self.world
        pc = center(w.get(self.player, "body"))
        for eid in w.query("exit", "body"):
            if dist(center(w.get(eid, "body")), pc) < 12.0 and self.flags.get("rewarded", False) and not self.won:
                self.won = True
                self.events.emit("won", {"frame": self.frame})
                self.events.drain(self.frame)

    # ------------------------------------------------------------ snapshots, save and load

    def state_line(self):
        w = self.world
        b = w.get(self.player, "body")
        hp = w.get(self.player, "health")["hp"]
        counts = " ".join(["%s=%d" % (t, w.count(t)) for t in ["slime", "guard", "archer", "arrow", "pickup"]])
        states = ",".join([w.get(e, "ai")["state"][0] for e in w.query("ai")])
        return "f%04d p(%.2f,%.2f) hp=%d %s ai=%s | %s" % (self.frame, b["x"], b["y"], hp, counts, states,
                                                         self.inv.summary())

    def digest(self):
        parts = [describe(self.world.to_data()), describe(self.flags), self.inv.summary(),
                 ",".join(sorted(self.tmap.open_doors)), str(self.rng.state), str(self.frame)]
        return "%08x" % fnv("|".join(parts))

    def save(self):
        data = {"version": SAVE_VERSION, "seed": self.seed, "rng": self.rng.state, "frame": self.frame,
                "world": self.world.to_data(), "flags": self.flags, "inv": self.inv.to_data(),
                "doors": sorted(self.tmap.open_doors), "deaths": self.deaths, "won": self.won,
                "player": self.player, "start": self.start, "stats": self.stats,
                "talking": None if self.talking is None else
                {"node": self.talking.node, "flags": self.talking.flags, "transcript": self.talking.transcript}}
        return json.dumps(data)


def load_game(text):
    data = json.loads(text)
    if data["version"] != SAVE_VERSION:
        raise ValueError("save version %d, expected %d" % (data["version"], SAVE_VERSION))
    g = Game(data["seed"])
    g.rng.state = data["rng"]
    g.frame = data["frame"]
    g.world.load_data(data["world"])
    g.flags = data["flags"]
    g.inv.load_data(data["inv"])
    g.tmap.open_doors = {}
    for k in data["doors"]:
        g.tmap.open_doors[k] = True
    g.deaths = data["deaths"]
    g.won = data["won"]
    g.player = data["player"]
    g.start = data["start"]
    g.stats = data["stats"]
    if data["talking"] is not None:
        conv = Conversation(data["talking"]["flags"])
        conv.node = data["talking"]["node"]
        conv.transcript = data["talking"]["transcript"]
        g.talking = conv
    g.events = Events()
    g.wire_events()
    return g
