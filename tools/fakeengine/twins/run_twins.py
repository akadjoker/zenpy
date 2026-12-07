#!/usr/bin/env python3
# The two slowest games of section 2 against a Lua twin: the game logic alone, without the fake engine and without
# input, the same generator written in script on both sides. Both print a checksum of the end state; it must match.
#   usage: run_twins.py [--zen build_release/bin/zen] [--lua lua] [--frames 2000]
import argparse, os, resource, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GAMES = os.path.join(HERE, "..", "games")

HEAD = '''import math

class Random:
    def __init__(self, seed):
        self.s = seed % 2147483647 or 1

    def random(self):
        self.s = (self.s * 48271) % 2147483647
        return (self.s - 1) / 2147483646

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def randint(self, a, b):
        return a + int(self.random() * (b - a + 1))

    def choice(self, xs):
        return xs[int(self.random() * len(xs))]

class Node:
    pass

class Clock:
    frame = 0

def frame_count():
    return Clock.frame

def hud_text(x, y, text):
    pass

def mouse_check_button_pressed(button):
    return False

def keyboard_check(key):
    return False

def keyboard_check_pressed(key):
    return False

MOUSE_LEFT = 0
KEY_A, KEY_D, KEY_W, KEY_S, KEY_B, KEY_R, KEY_H, KEY_C, KEY_P = 1, 2, 3, 4, 5, 6, 7, 8, 9
'''

TAIL = '''
game = Game()
game._ready()
for frame in range(1, %d):
    Clock.frame = frame
    game._process(1.0 / 60.0)
%s
'''

CHECKS = {
    "strategy": '''total = 0.0
for u in game.units:
    total = total + u.x + u.y * 3 + u.hp * 7 + u.id * 11 + u.kills
print("check %.6f %d %d %d %d" % (total, len(game.units), game.losses[0], game.losses[1], game.next_id))''',
    "city": '''total = 0
index = 0
for b in game.city.grid.values():
    index += 1
    total += index * (b.x * 37 + b.y + b.people * 3 + b.level * 5 + b.fire)
c = game.city
print("check %d %d %d %d %d %d %d" % (total, c.month, c.population, c.money, c.tax_rate, game.founded, len(c.grid)))''',
}

# what has to change for the two sides to compute the same numbers
EDITS = {
    "strategy": [("d = math.hypot(dx, dy)", "d = math.sqrt(dx * dx + dy * dy)")],
    "city": [("SAVE_EVERY = 500", "SAVE_EVERY = 1000000000"), ("import json\n", "")],
}


def python_source(name, frames):
    src = open(os.path.join(GAMES, name + ".py"), encoding="utf-8").read()
    for old, new in EDITS[name]:
        assert old in src, (name, old)
        src = src.replace(old, new)
    src = src.replace("import math\n", "").replace("import random\n", "").replace("random.Random(", "Random(")
    return HEAD + src + TAIL % (frames + 1, CHECKS[name])


def measure(cmd):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    out = subprocess.run(cmd, capture_output=True, text=True)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    if out.returncode != 0:
        sys.exit("%s failed: %s" % (cmd, (out.stderr or out.stdout)[-1500:]))
    return after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, out.stdout.strip().splitlines()[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zen", default=os.path.join(HERE, "..", "..", "..", "build_release", "bin", "zen"))
    ap.add_argument("--lua", default="lua")
    ap.add_argument("--frames", type=int, default=2000)
    ap.add_argument("--games", default="strategy,city")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="twins_") as work:
        for name in args.games.split(","):
            main_py = os.path.join(work, name + "_twin.py")
            with open(main_py, "w", encoding="utf-8") as f:
                f.write(python_source(name, args.frames))
            zen_s, zen_check = measure([os.path.abspath(args.zen), main_py])
            lua_s, lua_check = measure([args.lua, os.path.join(HERE, name + ".lua"), str(args.frames)])
            py_s, py_check = measure([sys.executable, main_py])
            print("%-9s zen %6.2f s  lua %6.2f s  cpython %6.2f s  zen/lua %.2f  %s" % (
                name, zen_s, lua_s, py_s, zen_s / lua_s,
                "same end state" if zen_check == lua_check == py_check else
                "DIFFERENT\n  zen     %s\n  lua     %s\n  cpython %s" % (zen_check, lua_check, py_check)))


if __name__ == "__main__":
    main()
