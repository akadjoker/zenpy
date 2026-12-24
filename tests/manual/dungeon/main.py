"""Plays a few deterministic games and prints a report."""
import json
import os

from arena import recursion_report, tournament
from entities import Entity, Goblin, Hero, Monster, Rat, Snake, Troll
from chronicle import analyse
from game import Game
from workshop import run_workshop

SAVE_FILE = "dungeon_save.json"


def bar(value, maximum, width=20):
    filled = max(0, min(width, value * width // maximum))
    return "[" + "=" * filled + " " * (width - filled) + "]"


def print_header(title):
    print()
    print(title.center(60, "="))


def report_hero(hero):
    print(f"{hero.name:<8} level {hero.level:>2}  xp {hero.xp:>4}/{hero.threshold():<4} gold {hero.gold:>5,}")
    print(f"hp {bar(hero.hp, hero.max_hp)} {hero.hp:>3}/{hero.max_hp}  {hero.hp / hero.max_hp:.1%}")
    print(f"attack {hero.attack_value()} defense {hero.defense_value()}")
    print("bag:", hero.inventory.summary() or "(empty)")
    print(f"weight {hero.inventory.total_weight():.1f} value {hero.inventory.total_value()}")
    if hero.effects:
        print("effects:", hero.effects)


def kill_table(kills):
    table = {}
    for name in kills:
        table[name] = table.get(name, 0) + 1
    ranking = sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))
    for place, (name, count) in enumerate(ranking, start=1):
        print(f"  {place}. {name:.<12}{count:03d}")


def play(seed, turns, floors, verbose=False):
    game = Game(seed)
    print_header(f" seed {seed} ")
    print(f"map: {len(game.dungeon.rooms)} rooms after {game.attempts} attempts, "
          f"{game.dungeon.floor_count()} floor tiles")
    print(game.dungeon.render(game.markers()))
    print("first room:", game.dungeon.rooms[0], "cells", len(game.dungeon.rooms[0]))
    low_water = game.hero.hp
    for turn in game.run(turns, floors):
        low_water = min(low_water, game.hero.hp)
        if turn % 50 == 0:
            alive = [m for m in game.monsters if m.alive()]
            print(f"turn {turn:4d} floor {game.floor} hp {game.hero.hp:3d} "
                  f"monsters {len(alive):2d} loot {len(game.loot):2d} at ({game.hero.pos[0]}, {game.hero.pos[1]})")
    outcome = "survived" if game.hero.alive() else "died"
    print(f"{outcome} after {game.turn} turns on floor {game.floor}; lowest hp {low_water}")
    report_hero(game.hero)
    kill_table(game.hero.kills)
    print("events:", dict(sorted(game.counts.items())))
    for turn, kind, text in game.events[-8:]:
        print(f"  {turn:>4} {kind:^8} {text}")
    interesting = [e for e in game.events if e[1] in ("level", "full", "drink", "poison")]
    for turn, kind, text in interesting[:10]:
        print(f"  * {turn:>4} {text}")
    print("pathfinder:", game.finder.stats())
    return game


def check_save(game):
    print_header(" save / load ")
    game.save(SAVE_FILE)
    loaded = Game.load(SAVE_FILE)
    first = game.snapshot()
    second = loaded.snapshot()
    differences = [key for key in first if first[key] != second[key]]
    print("differences after load:", differences)
    print(json.dumps(first["hero"], sort_keys=True))
    print("monsters:", json.dumps(first["monsters"][:3]))
    print("loot keys:", sorted(first["loot"]))
    for _ in range(40):
        if game.hero.alive():
            game.play_turn()
        if loaded.hero.alive():
            loaded.play_turn()
    print("replay matches:", game.snapshot() == loaded.snapshot())
    print(f"rng {game.rng.state} {loaded.rng.state}")
    with open(SAVE_FILE) as handle:
        text = handle.read()
    print("save lines:", len(text.splitlines()))
    print("\n".join(text.splitlines()[:12]))
    os.remove(SAVE_FILE)


def main():
    print(", ".join(cls.describe_class() for cls in (Hero, Rat, Goblin, Snake, Troll)))
    results = []
    last = None
    for seed in [7, 42, 1234, 2026, 99991]:
        last = play(seed, turns=400, floors=4)
        hero = last.hero
        if seed in (7, 2026):
            analyse(last)
        results.append((seed, last.floor, hero.level, hero.gold + hero.inventory.total_value(), hero.alive()))
    print_header(" ranking ")
    results.sort(key=lambda r: (r[4], r[1], r[2], r[3]), reverse=True)
    for seed, floor, level, wealth, alive in results:
        print(f"seed={seed!r:>6} floor={floor} level={level} wealth={wealth:6d} {'ok' if alive else 'RIP'}")
    totals = [sum(column) for column in zip(*[r[1:4] for r in results])]
    print("totals:", totals)
    print(f"survivors: {sum(1 for r in results if r[-1])}/{len(results)}")
    final = play(31337, turns=150, floors=6)
    run_workshop(final.dungeon, final.hero.pos)
    tournament()
    recursion_report()
    check_save(final)


if __name__ == "__main__":
    main()
