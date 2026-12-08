# The window front-end of tests/manual/game. The game modules are the same ones headless.py diffs against
# CPython; this file only reads keys (or asks the bot), steps the game at 60 Hz and draws it.
# Runs in zen only: host.cpp gives tex_load, spr, spr_rot, rect, rect_line, circle, line, text, text_w,
# text_h, key_down, key_pressed, screen_w, screen_h, quit, the KEY_* constants, ART, BOT, SEED and SCALE.
# Art: the topdown-hero, dungeon and icons packs, made with the animator.

import json
import math
from game import Game, load_game, no_input, center
from level import TILE
from bot import Bot

HUD_H = 72
STEP = 1.0 / 60.0
DIRS = ["down", "up", "right"]


def read_json(path):
    f = open(path, "r")
    data = json.loads(f.read())
    f.close()
    return data


class Sheet:
    """A sprite sheet exported by the animator: NAME.png and NAME.json (frames, clips with durations)."""

    def __init__(self, pack, name):
        meta = read_json(ART + "/" + pack + "/out/" + name + ".json")
        self.tex = tex_load(ART + "/" + pack + "/out/" + meta["image"])
        self.fw = meta["frameWidth"]
        self.fh = meta["frameHeight"]
        self.frames = meta["frames"]
        self.clips = {}
        for c in meta["clips"]:
            self.clips[c["name"]] = c

    def length(self, clip):
        c = self.clips[clip]
        total = 0.0
        for i in range(c["first"], c["last"] + 1):
            total += self.frames[i]["duration"]
        return total

    def frame_at(self, clip, t):
        c = self.clips[clip]
        if c["mode"] == "loop":
            t = t % self.length(clip)
        i = c["first"]
        while i < c["last"] and t >= self.frames[i]["duration"]:
            t -= self.frames[i]["duration"]
            i += 1
        return self.frames[i]

    def draw(self, clip, t, x, y, flip, tint):
        fr = self.frame_at(clip, t)
        spr(self.tex, fr["x"], fr["y"], fr["w"], fr["h"], x, y, SCALE, flip, tint)


class Icons:
    """An icon atlas: one frame per clip name."""

    def __init__(self, name):
        self.sheet = Sheet("icons", name)

    def draw(self, name, x, y, scale):
        fr = self.sheet.frames[self.sheet.clips[name]["first"]]
        spr(self.sheet.tex, fr["x"], fr["y"], fr["w"], fr["h"], x, y, scale, 0, 0xFFFFFFFF)


class Tiles:
    """The dungeon pack's 16x16 tiles, wall tops placed by its 47-tile blob rules."""

    def __init__(self, tmap):
        meta = read_json(ART + "/dungeon/out/dungeon_tiles.json")
        self.tex = tex_load(ART + "/dungeon/out/" + meta["image"])
        self.cols = meta["columns"]
        self.wall = meta["autotile"]["wall"]
        bits = meta["autotile"]["bits"]
        self.bits = bits
        names = {}
        for t in meta["tiles"]:
            names[t["name"]] = t["index"]
        self.floors = [names["floor_%d" % i] for i in range(8)]
        self.extra = [names["floor_crack_0"], names["floor_crack_1"], names["floor_moss_0"], names["floor_moss_1"]]
        self.tmap = tmap
        self.cells = []
        for y in range(tmap.h):
            for x in range(tmap.w):
                self.cells.append(self.pick(x, y))

    def is_wall(self, x, y):
        return self.tmap.at(x, y) == "#"

    def pick(self, x, y):
        if self.is_wall(x, y):
            n = self.is_wall(x, y - 1)
            e = self.is_wall(x + 1, y)
            s = self.is_wall(x, y + 1)
            w = self.is_wall(x - 1, y)
            mask = 0
            if n:
                mask |= self.bits["n"]
            if e:
                mask |= self.bits["e"]
            if s:
                mask |= self.bits["s"]
            if w:
                mask |= self.bits["w"]
            if n and e and self.is_wall(x + 1, y - 1):
                mask |= self.bits["ne"]
            if s and e and self.is_wall(x + 1, y + 1):
                mask |= self.bits["se"]
            if s and w and self.is_wall(x - 1, y + 1):
                mask |= self.bits["sw"]
            if n and w and self.is_wall(x - 1, y - 1):
                mask |= self.bits["nw"]
            return self.wall[str(mask)]
        h = (x * 73856093) ^ (y * 19349663)
        h = h & 0xFFFF
        if h % 11 == 0:
            return self.extra[h % 4]
        return self.floors[h % 8]

    def draw_tile(self, index, sx, sy):
        tx = (index % self.cols) * TILE
        ty = (index // self.cols) * TILE
        spr(self.tex, tx, ty, TILE, TILE, sx, sy, SCALE, 0, 0xFFFFFFFF)


class Effect:
    def __init__(self, sheet, clip, x, y, flip, tint, keep):
        self.sheet = sheet
        self.clip = clip
        self.x = x
        self.y = y
        self.flip = flip
        self.tint = tint
        self.t = 0.0
        self.keep = keep
        self.end = sheet.length(clip) + keep


class Front:
    def __init__(self):
        self.hero = Sheet("topdown-hero", "hero")
        self.grunt = Sheet("topdown-hero", "grunt")
        self.archer = Sheet("topdown-hero", "archer")
        self.brute = Sheet("topdown-hero", "brute")
        self.arrow = Sheet("topdown-hero", "arrow")
        self.fx_slash = Sheet("topdown-hero", "fx_slash")
        self.fx_hit = Sheet("topdown-hero", "fx_hit")
        self.fx_spawn = Sheet("topdown-hero", "fx_spawn")
        self.door = Sheet("dungeon", "door")
        self.stairs = Sheet("dungeon", "stairs_down")
        self.misc = Icons("misc_16")
        self.atlas = Icons("atlas_16")
        self.bot_on = BOT
        self.bot = Bot(SEED + 1)
        self.saved = None
        self.message = ""
        self.message_t = 0.0
        self.time = 0.0
        self.new_game(Game(SEED))

    def new_game(self, game):
        self.game = game
        self.tiles = Tiles(game.tmap)
        self.anim = {}
        self.effects = []
        self.corpses = []
        self.doors_seen = dict(game.tmap.open_doors)
        self.door_t = {}
        self.log_seen = len(game.events.log)
        self.won_t = -1.0
        game.events.on("killed", self.on_killed)

    def say(self, msg):
        self.message = msg
        self.message_t = 3.0

    # ------------------------------------------------------------ input

    def read_input(self):
        inp = no_input()
        mx = 0
        my = 0
        if key_down(KEY_LEFT) or key_down(KEY_A):
            mx -= 1
        if key_down(KEY_RIGHT) or key_down(KEY_D):
            mx += 1
        if key_down(KEY_UP) or key_down(KEY_W):
            my -= 1
        if key_down(KEY_DOWN) or key_down(KEY_S):
            my += 1
        inp["mx"] = mx
        inp["my"] = my
        inp["attack"] = key_down(KEY_SPACE) or key_down(KEY_J)
        inp["talk"] = key_pressed(KEY_E)
        if key_pressed(KEY_H):
            inp["use"] = "potion"
        keys = [KEY_ONE, KEY_TWO, KEY_THREE, KEY_FOUR]
        for i in range(len(keys)):
            if key_pressed(keys[i]):
                inp["choice"] = i
        return inp

    def update(self):
        if key_pressed(KEY_ESCAPE):
            quit()
            return
        if key_pressed(KEY_B):
            self.bot_on = not self.bot_on
            self.say("bot " + ("on" if self.bot_on else "off"))
        if key_pressed(KEY_F5):
            self.saved = self.game.save()
            self.say("saved at frame %d (%d bytes)" % (self.game.frame, len(self.saved)))
        if key_pressed(KEY_F9) and self.saved is not None:
            self.new_game(load_game(self.saved))
            self.bot = Bot(SEED + self.game.frame)
            self.say("loaded frame %d" % self.game.frame)
        g = self.game
        if g.won:
            inp = no_input()
        elif self.bot_on:
            inp = self.bot.think(g)
        else:
            inp = self.read_input()
        g.step(inp)
        self.time += STEP
        if self.message_t > 0:
            self.message_t -= STEP
        if g.won and self.won_t < 0:
            self.won_t = 0.0
        if self.won_t >= 0:
            self.won_t += STEP
        self.tick_anims()

    # ------------------------------------------------------------ animation state

    def on_killed(self, data):
        a = self.anim.get(data["id"])
        b = data["body"]
        sheet = self.sheet_of(data["tag"])
        if sheet is None or a is None:
            return
        self.corpses.append(Effect(sheet, "die_" + a["face"], b["x"] + 6, b["y"] + 12, a["flip"],
                                   self.tint_of(data["tag"]), 2.5))

    def sheet_of(self, tag):
        if tag == "slime":
            return self.grunt
        if tag == "guard":
            return self.brute
        if tag == "archer":
            return self.archer
        if tag == "player" or tag == "npc":
            return self.hero
        return None

    def tint_of(self, tag):
        if tag == "slime":
            return 0xFF90F0A0
        if tag == "npc":
            return 0xFFFFC890
        return 0xFFFFFFFF

    def tick_anims(self):
        w = self.game.world
        alive = {}
        for eid in w.query("body"):
            tag = w.tags[eid]
            if self.sheet_of(tag) is None:
                continue
            alive[eid] = True
            b = w.get(eid, "body")
            a = self.anim.get(eid)
            if a is None:
                a = {"face": "down", "flip": 0, "x": b["x"], "y": b["y"], "t": 0.0, "moving": False,
                     "attack": -1.0, "cool": 0}
                self.anim[eid] = a
            dx = b["x"] - a["x"]
            dy = b["y"] - a["y"]
            a["x"] = b["x"]
            a["y"] = b["y"]
            a["moving"] = abs(dx) + abs(dy) > 0.05
            if tag == "player":
                f = w.get(eid, "facing")
                self.face(a, f["x"], f["y"])
            elif a["moving"]:
                self.face(a, dx, dy)
            a["t"] += STEP
            self.track_attack(eid, tag, a, b)
            hp = w.get(eid, "health")
            if hp is not None and hp["hurt_cd"] == 20:
                c = center(b)
                self.effects.append(Effect(self.fx_hit, "fx", c[0] - 12, c[1] - 12, 0, 0xFFFFFFFF, 0.0))
        for eid in list(self.anim.keys()):
            if not alive.get(eid, False):
                self.anim.pop(eid)
        for e in self.effects + self.corpses:
            e.t += STEP
        self.effects = [e for e in self.effects if e.t < e.end]
        self.corpses = [e for e in self.corpses if e.t < e.end]
        for k in self.game.tmap.open_doors:
            if not self.doors_seen.get(k, False):
                self.doors_seen[k] = True
                self.door_t[k] = 0.0
        for k in self.door_t:
            self.door_t[k] += STEP

    def face(self, a, dx, dy):
        if abs(dy) > abs(dx):
            a["face"] = "down" if dy > 0 else "up"
            a["flip"] = 0
        elif dx != 0:
            a["face"] = "right"
            a["flip"] = 1 if dx < 0 else 0

    def track_attack(self, eid, tag, a, b):
        w = self.game.world
        m = w.get(eid, "melee")
        sh = w.get(eid, "shooter")
        cool = 0
        fresh = False
        if m is not None:
            cool = m["cool"]
            fresh = cool == m["cd"]
        elif sh is not None:
            cool = sh["cool"]
            fresh = cool == sh["every"]
        if fresh and cool != a["cool"]:
            a["attack"] = 0.0
            if tag == "player":
                c = center(b)
                fx = c[0] - 24
                fy = c[1] - 24
                if a["face"] == "right":
                    fx += -14 if a["flip"] else 14
                elif a["face"] == "down":
                    fy += 12
                else:
                    fy -= 12
                self.effects.append(Effect(self.fx_slash, "fx", fx, fy, a["flip"], 0xFFFFFFFF, 0.0))
        a["cool"] = cool
        if a["attack"] >= 0:
            a["attack"] += STEP

    def clip_of(self, sheet, a):
        if a["attack"] >= 0:
            clip = "attack_" + a["face"]
            if a["attack"] < sheet.length(clip):
                return [clip, a["attack"]]
            a["attack"] = -1.0
        if a["moving"]:
            return ["walk_" + a["face"], a["t"]]
        return ["idle_" + a["face"], a["t"]]

    # ------------------------------------------------------------ drawing

    def camera(self):
        g = self.game
        b = g.world.get(g.player, "body")
        view_w = screen_w() / SCALE
        view_h = (screen_h() - HUD_H) / SCALE
        map_w = g.tmap.w * TILE
        map_h = g.tmap.h * TILE
        cx = b["x"] + 6 - view_w / 2
        cy = b["y"] + 6 - view_h / 2
        cx = max(0.0, min(cx, map_w - view_w)) if map_w > view_w else (map_w - view_w) / 2
        cy = max(0.0, min(cy, map_h - view_h)) if map_h > view_h else (map_h - view_h) / 2
        return [math.floor(cx), math.floor(cy)]

    def draw(self):
        cam = self.camera()
        self.draw_map(cam)
        self.draw_things(cam)
        self.draw_hud()

    def to_screen(self, cam, x, y):
        return [(x - cam[0]) * SCALE, (y - cam[1]) * SCALE]

    def draw_map(self, cam):
        g = self.game
        tm = g.tmap
        x0 = max(0, int(cam[0] // TILE))
        y0 = max(0, int(cam[1] // TILE))
        x1 = min(tm.w, x0 + int(screen_w() / SCALE / TILE) + 2)
        y1 = min(tm.h, y0 + int((screen_h() - HUD_H) / SCALE / TILE) + 2)
        for y in range(y0, y1):
            for x in range(x0, x1):
                p = self.to_screen(cam, x * TILE, y * TILE)
                ch = tm.at(x, y)
                if ch == "D" or ch == "K":
                    self.tiles.draw_tile(self.tiles.floors[0], p[0], p[1])
                    self.draw_door(x, y, ch, p)
                    continue
                self.tiles.draw_tile(self.tiles.cells[y * tm.w + x], p[0], p[1])
                if ch == "~":
                    self.draw_water(x, y, p)

    def draw_water(self, x, y, p):
        s = TILE * SCALE
        rect(p[0], p[1], s, s, 0xA0205890)
        phase = self.time * 2.0 + x * 0.9 + y * 0.6
        off = (math.sin(phase) + 1.0) * 0.5 * (s - 8)
        line(p[0] + 2, p[1] + 4 + off * 0.5, p[0] + s - 2, p[1] + 4 + off * 0.5, SCALE, 0x6090D0F0)

    def draw_door(self, x, y, ch, p):
        key = "%d,%d" % (x, y)
        tint = 0xFFFFD060 if ch == "K" else 0xFFFFFFFF
        d = self.door
        if self.game.tmap.open_doors.get(key, False):
            t = self.door_t.get(key, 99.0)
            fr = d.frame_at("open", t)
        else:
            fr = d.frames[d.clips["open"]["first"]]
        spr(d.tex, fr["x"], fr["y"], fr["w"], fr["h"], p[0], p[1], SCALE * 0.5, 0, tint)

    def draw_things(self, cam):
        g = self.game
        w = g.world
        for e in self.corpses:
            fade = 1.0
            if e.t > e.end - 1.0:
                fade = max(0.0, e.end - e.t)
            a = int(255 * fade)
            tint = (a << 24) | (e.tint & 0xFFFFFF)
            sheet = e.sheet
            p = self.to_screen(cam, e.x - sheet.fw / 2, e.y - sheet.fh + 2)
            sheet.draw(e.clip, e.t, p[0], p[1], e.flip, tint)
        for eid in w.query("exit", "body"):
            b = w.get(eid, "body")
            p = self.to_screen(cam, b["x"] - 10, b["y"] - 10)
            tint = 0xFFFFFFFF if g.flags.get("rewarded", False) else 0xFF606060
            self.stairs.draw("idle", 0.0, p[0], p[1], 0, tint)
        for eid in w.query("pickup", "body"):
            b = w.get(eid, "body")
            item = w.get(eid, "pickup")["item"]
            bob = math.sin(self.time * 4.0 + eid) * 1.5
            p = self.to_screen(cam, b["x"] - 2, b["y"] - 2 + bob)
            self.draw_item(item, p[0], p[1], SCALE)
        order = []
        for eid in self.anim:
            b = w.get(eid, "body")
            if b is not None:
                order.append([b["y"], eid])
        order.sort()
        for pair in order:
            self.draw_actor(cam, pair[1])
        for eid in w.query("proj", "body"):
            b = w.get(eid, "body")
            pr = w.get(eid, "proj")
            c = center(b)
            p = self.to_screen(cam, c[0], c[1])
            fr = self.arrow.frames[0]
            ang = math.degrees(math.atan2(pr["dy"], pr["dx"]))
            spr_rot(self.arrow.tex, fr["x"], fr["y"], fr["w"], fr["h"], p[0], p[1], 8, 4, SCALE, ang, 0xFFFFFFFF)
        for e in self.effects:
            p = self.to_screen(cam, e.x, e.y)
            e.sheet.draw(e.clip, e.t, p[0], p[1], e.flip, e.tint)
        for eid in w.query("ai", "body"):
            ai = w.get(eid, "ai")
            if ai["state"] == "chase" or ai["state"] == "alert":
                b = w.get(eid, "body")
                p = self.to_screen(cam, b["x"] + 5, b["y"] - 22)
                text(p[0], p[1], "!", 0xFFFF5040)

    def draw_actor(self, cam, eid):
        w = self.game.world
        tag = w.tags[eid]
        sheet = self.sheet_of(tag)
        a = self.anim[eid]
        b = w.get(eid, "body")
        cl = self.clip_of(sheet, a)
        tint = self.tint_of(tag)
        hp = w.get(eid, "health")
        if hp is not None and hp["hurt_cd"] > 0 and (hp["hurt_cd"] // 4) % 2 == 0:
            tint = 0xFFFF6060
        c = center(b)
        p = self.to_screen(cam, c[0] - sheet.fw / 2, b["y"] + b["h"] - sheet.fh + 3)
        sh = self.to_screen(cam, c[0], b["y"] + b["h"])
        circle(sh[0], sh[1], 5 * SCALE, 0x50000000)
        sheet.draw(cl[0], cl[1], p[0], p[1], a["flip"], tint)
        if tag != "player" and tag != "npc" and hp is not None and hp["hp"] < hp["max"]:
            q = self.to_screen(cam, b["x"], b["y"] - 16)
            rect(q[0], q[1], 12 * SCALE, 2 * SCALE, 0xC0200000)
            rect(q[0], q[1], 12 * SCALE * hp["hp"] / hp["max"], 2 * SCALE, 0xFFE04040)

    def draw_item(self, item, x, y, scale):
        if item == "key":
            self.misc.draw("key_gold", x, y, scale)
        elif item == "coin":
            self.misc.draw("coin_gold", x, y, scale)
        elif item == "potion":
            self.atlas.draw("potion_round_red", x, y, scale)
        elif item == "sword":
            self.atlas.draw("sword_steel", x, y, scale)
        elif item == "arrow":
            fr = self.arrow.frames[0]
            spr(self.arrow.tex, fr["x"], fr["y"], fr["w"], fr["h"], x, y + 4 * scale, scale, 0, 0xFFFFFFFF)

    def draw_hud(self):
        g = self.game
        w = g.world
        top = screen_h() - HUD_H
        rect(0, top, screen_w(), HUD_H, 0xF0141018)
        line(0, top, screen_w(), top, 2, 0xFF3A3040)
        hp = w.get(g.player, "health")
        for i in range(hp["max"] // 2):
            left = hp["hp"] - i * 2
            name = "heart_full" if left >= 2 else ("heart_half" if left == 1 else "heart_empty")
            self.misc.draw(name, 12 + i * 36, top + 8, 2)
        x = 12
        for st in g.inv.stacks:
            self.draw_item(st[0], x, top + 40, 1.5)
            text(x + 26, top + 44, "x%d" % st[1], 0xFFE0D8C0)
            x += 70
        info = "frame %d   kills %d   deaths %d   slimes %d/3" % (g.frame, g.stats["kills"], g.deaths,
                                                                  g.flags.get("slimes_killed", 0))
        text(screen_w() - text_w(info) - 12, top + 8, info, 0xFFB0A8C0)
        mode = "BOT (B: take over)" if self.bot_on else "arrows/WASD move, Space attack, E talk, H potion, " \
                                                         "F5/F9 save/load, B bot"
        text(screen_w() - text_w(mode) - 12, top + 40, mode, 0xFF8A8098)
        recent = g.events.log[max(0, len(g.events.log) - 4):]
        if len(recent) > 0:
            lw = max([text_w(entry) for entry in recent]) + 16
            rect(screen_w() - lw - 4, 4, lw, text_h() * len(recent) + 8, 0xB0100C14)
        y = 8
        for entry in recent:
            text(screen_w() - text_w(entry) - 12, y, entry, 0xE0D0C8E0)
            y += text_h()
        if self.message_t > 0:
            text(12, 8, self.message, 0xFFFFE080)
        if g.talking is not None:
            self.draw_dialogue(g.talking)
        if self.won_t >= 0:
            msg = "The north gate is behind you. You win! (frame %d)" % g.frame
            bw = text_w(msg) + 48
            bx = (screen_w() - bw) / 2
            rect(bx, 200, bw, 60, 0xE0201828)
            rect_line(bx, 200, bw, 60, 2, 0xFFFFD060)
            text(bx + 24, 220, msg, 0xFFFFE8A0)

    def draw_dialogue(self, conv):
        opts = conv.options()
        bw = 760
        bh = 48 + text_h() * (len(opts) + 1)
        bx = (screen_w() - bw) / 2
        by = screen_h() - HUD_H - bh - 16
        rect(bx, by, bw, bh, 0xE8181420)
        rect_line(bx, by, bw, bh, 2, 0xFF6A5A80)
        text(bx + 16, by + 14, conv.line(), 0xFFF0E8D0)
        for i in range(len(opts)):
            text(bx + 32, by + 22 + text_h() * (i + 1), "%d. %s" % (i + 1, opts[i][0]), 0xFFC0B8E0)


front = None


def start():
    global front
    front = Front()


def update():
    front.update()


def draw():
    front.draw()


def finish():
    g = front.game
    print(g.state_line())
    print("frame %d won=%s deaths=%d digest %s" % (g.frame, g.won, g.deaths, g.digest()))
