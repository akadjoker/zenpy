# Plays the game without a window: a bot decides the input of every frame.
# Prints the state every 120 frames, the events, then checks save/load and replay give the same game.
# The same file runs in CPython and in zen; the output must match line by line.

from bot import Bot
from game import Game, load_game, no_input

FRAMES = 3600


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
