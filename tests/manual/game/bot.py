# The bot that plays the game: picks goals and walks there along A* paths. Used by headless.py and by the
# window front-end (tests/manual/game_gl) for its autoplay mode.

from core import Rng
from level import TILE, tile_of
from game import no_input, center, dist


class Bot:
    """Chooses goals (heal, fight, keys, talk, slimes, doors, exit) and walks there along A* paths."""

    def __init__(self, seed):
        self.rng = Rng(seed)
        self.path = []
        self.goal = None
        self.goal_name = ""
        self.replan = 0
        self.stuck = 0
        self.last = [0.0, 0.0]
        self.goals_log = []
        self.talk_script = [0, 0, 1, 0]   # who, back, quest, deal
        self.talk_step = 0
        self.blocked = {}   # "x,y" of a goal tile -> frame until which it is skipped

    def set_goal(self, name, tile, game):
        if self.goal_name != name or self.goal != tile:
            self.goals_log.append("%d:%s" % (game.frame, name))
        self.goal_name = name
        self.goal = tile

    def think(self, game):
        w = game.world
        inp = no_input()
        if game.talking is not None:
            opts = game.talking.options()
            want = 0
            if game.talking.node == "start":
                labels = [o[0] for o in opts]
                if "I killed your slimes." in labels:
                    want = labels.index("I killed your slimes.")
                elif "The slimes are everywhere." in labels and self.talk_step >= 1:
                    want = labels.index("The slimes are everywhere.")
                elif self.talk_step == 0:
                    want = 0
                else:
                    want = len(opts) - 1
            self.talk_step += 1
            inp["choice"] = want
            return inp
        pb = w.get(game.player, "body")
        pc = center(pb)
        hp = w.get(game.player, "health")
        if hp["hp"] <= 4 and game.inv.count("potion") > 0:
            inp["use"] = "potion"
        enemies = []
        for eid in w.query("health", "body"):
            if eid != game.player and w.tags[eid] in ["slime", "guard", "archer"]:
                enemies.append([dist(pc, center(w.get(eid, "body"))), eid])
        enemies.sort()
        if len(enemies) > 0 and enemies[0][0] < 20.0:
            ec = center(w.get(enemies[0][1], "body"))
            inp["attack"] = True
            inp["mx"] = 1 if ec[0] > pc[0] + 2 else (-1 if ec[0] < pc[0] - 2 else 0)
            inp["my"] = 1 if ec[1] > pc[1] + 2 else (-1 if ec[1] < pc[1] - 2 else 0)
            if enemies[0][0] < 10.0:
                inp["mx"] = -inp["mx"]
                inp["my"] = -inp["my"]
            return inp
        self.choose_goal(game, pc, enemies)
        if self.goal is None:
            return inp
        here = tile_of(pc[0], pc[1])
        self.replan -= 1
        if self.replan <= 0 or len(self.path) == 0:
            p = game.tmap.find_path(here[0], here[1], self.goal[0], self.goal[1], 2000,
                                    through_doors=game.inv.count("key") > 0)
            if p is None:
                self.blocked["%d,%d" % (self.goal[0], self.goal[1])] = game.frame + 600
                self.goals_log.append("%d:unreachable" % game.frame)
                self.goal = None
                self.goal_name = ""
                self.path = []
                return inp
            self.path = p
            self.replan = 45
        if dist(pc, self.last) < 0.05:
            self.stuck += 1
        else:
            self.stuck = 0
        self.last = list(pc)
        if self.stuck > 30:
            inp["mx"] = self.rng.pick([-1, 0, 1])
            inp["my"] = self.rng.pick([-1, 0, 1])
            self.stuck = 0
            self.path = []
            return inp
        while len(self.path) > 0 and self.path[0][0] == here[0] and self.path[0][1] == here[1]:
            self.path.pop(0)
        if len(self.path) > 0:
            nxt = self.path[0]
            gx = nxt[0] * TILE + TILE / 2.0
            gy = nxt[1] * TILE + TILE / 2.0
            inp["mx"] = 1 if gx > pc[0] + 1 else (-1 if gx < pc[0] - 1 else 0)
            inp["my"] = 1 if gy > pc[1] + 1 else (-1 if gy < pc[1] - 1 else 0)
        else:
            gt = self.goal
            gx = gt[0] * TILE + TILE / 2.0
            gy = gt[1] * TILE + TILE / 2.0
            inp["mx"] = 1 if gx > pc[0] + 1 else (-1 if gx < pc[0] - 1 else 0)
            inp["my"] = 1 if gy > pc[1] + 1 else (-1 if gy < pc[1] - 1 else 0)
        if self.goal_name == "npc" and dist(pc, [self.goal[0] * TILE + 8.0, self.goal[1] * TILE + 8.0]) < 26.0:
            inp["talk"] = True
        return inp

    def nearest(self, game, pc, tag, comp, cond):
        w = game.world
        best = None
        for eid in w.query(comp, "body"):
            if w.tags[eid] != tag or not cond(eid):
                continue
            d = dist(pc, center(w.get(eid, "body")))
            if best is None or d < best[0]:
                best = [d, eid]
        if best is None:
            return None
        c = center(w.get(best[1], "body"))
        return tile_of(c[0], c[1])

    def open_goal(self, game, tile):
        if tile is None:
            return None
        until = self.blocked.get("%d,%d" % (tile[0], tile[1]), 0)
        return tile if until <= game.frame else None

    def choose_goal(self, game, pc, enemies):
        w = game.world
        flags = game.flags
        reachable = lambda eid: True
        key = self.open_goal(game, self.nearest(game, pc, "pickup", "pickup",
                                                lambda eid: w.get(eid, "pickup")["item"] in ["key", "potion"]))
        if key is not None and dist(pc, [key[0] * TILE + 8.0, key[1] * TILE + 8.0]) < 10 * TILE:
            self.set_goal("item", key, game)
            return
        npc = self.nearest(game, pc, "npc", "npc", reachable)
        talked = w.get(w.query("npc")[0], "npc")["talks"] if len(w.query("npc")) > 0 else 0
        if npc is not None and (talked == 0 or (flags.get("quest_done", False) and not flags.get("rewarded", False))):
            self.set_goal("npc", npc, game)
            return
        if flags.get("quest_given", False) and not flags.get("quest_done", False):
            slime = self.open_goal(game, self.nearest(game, pc, "slime", "ai", reachable))
            if slime is not None:
                self.set_goal("slime", slime, game)
                return
        if flags.get("rewarded", False):
            ex = self.nearest(game, pc, "exit", "exit", reachable)
            if ex is not None:
                self.set_goal("exit", ex, game)
                return
        coin = self.open_goal(game, self.nearest(game, pc, "pickup", "pickup", reachable))
        if coin is not None:
            self.set_goal("loot", coin, game)
            return
        if len(enemies) > 0:
            c = center(w.get(enemies[0][1], "body"))
            self.set_goal("hunt", tile_of(c[0], c[1]), game)
            return
        self.goal = None
