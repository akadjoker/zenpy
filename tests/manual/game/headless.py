# Plays the game without a window: a bot decides the input of every frame.
# Prints the state every 120 frames, the events, then checks save/load and replay give the same game.
# The same file runs in CPython and in zen; the output must match line by line.

from core import Rng
from level import TILE, tile_of
from game import Game, load_game, no_input, center, dist

FRAMES = 3600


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


def run(game, bot, frames, taken, out):
    for i in range(frames):
        if game.won:
            break
        inp = bot.think(game)
        taken.append(inp)
        game.step(inp)
        if game.frame % 120 == 0 and out:
            print(game.state_line())


def replay(game, inputs):
    for inp in inputs:
        if game.won:
            break
        game.step(inp)


def main():
    seed = 20261208
    game = Game(seed)
    bot = Bot(seed + 1)
    print("map %dx%d spawns %d entities %d" % (game.tmap.w, game.tmap.h, len(game.tmap.spawns), len(game.world.alive)))
    print(game.state_line())
    inputs = []
    run(game, bot, 1500, inputs, True)
    saved = game.save()
    saved_at = game.frame
    print("saved at frame %d: %d chars, digest %s" % (saved_at, len(saved), game.digest()))
    after_save = []
    run(game, bot, FRAMES - 1500, after_save, True)
    inputs = inputs + after_save
    final = game.digest()
    print("end frame %d won=%s deaths=%d digest %s" % (game.frame, game.won, game.deaths, final))
    print("stats", ", ".join(["%s=%d" % (k, game.stats[k]) for k in sorted(game.stats)]))
    print("flags", ", ".join(["%s=%s" % (k, game.flags[k]) for k in sorted(game.flags)]))
    print("inventory", game.inv.summary())
    print("doors", sorted(game.tmap.open_doors))
    print("goals", " ".join(bot.goals_log[:40]))
    print("events %d delivered %d" % (len(game.events.log), game.events.delivered))
    kinds = {}
    for line in game.events.log:
        name = line.split(" ")[1]
        kinds[name] = kinds.get(name, 0) + 1
    print("event kinds", ", ".join(["%s=%d" % (k, kinds[k]) for k in sorted(kinds)]))
    for line in game.events.log[:25]:
        print("  ev " + line)
    for line in game.events.log[-10:]:
        print("  ev " + line)

    loaded = load_game(saved)
    print("loaded frame %d digest %s" % (loaded.frame, loaded.digest()))
    replay(loaded, after_save)
    print("save/load then replay: frame %d digest %s same=%s" % (loaded.frame, loaded.digest(),
                                                               loaded.digest() == final))

    fresh = Game(seed)
    replay(fresh, inputs)
    print("full replay: frame %d digest %s same=%s" % (fresh.frame, fresh.digest(), fresh.digest() == final))

    other = Game(seed + 99)
    replay(other, inputs[:600])
    print("other seed after 600 frames:", other.state_line())

    try:
        load_game(saved.replace('"version": 3', '"version": 2'))
    except ValueError as e:
        print("old save refused:", e)


main()
