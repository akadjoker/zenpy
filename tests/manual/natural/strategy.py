#!/usr/bin/env python3
"""Small turn-based strategy game.

Two factions fight on a grid map. Each turn every unit either moves along an
A* path, attacks an adjacent enemy, or holds. The AI ranks candidate actions
with a priority queue. All moves are recorded, the game is saved to JSON in
the middle, loaded back, and at the end the recorded moves are replayed on a
fresh copy of the starting state to check we reach exactly the same result.
"""

import heapq
import json
import math
import os
import random


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------

PLAINS = "."
FOREST = "f"
HILL = "h"
WATER = "~"
MOUNTAIN = "^"

TERRAIN_COST = {
    PLAINS: 1,
    FOREST: 2,
    HILL: 3,
    WATER: None,      # impassable
    MOUNTAIN: None,   # impassable
}

TERRAIN_DEFENSE = {
    PLAINS: 0,
    FOREST: 2,
    HILL: 3,
    WATER: 0,
    MOUNTAIN: 0,
}

DIRECTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


class GameMap:
    def __init__(self, width, height, tiles=None):
        self.width = width
        self.height = height
        if tiles is None:
            tiles = [[PLAINS] * width for _ in range(height)]
        self.tiles = tiles

    @classmethod
    def generate(cls, width, height, seed):
        rng = random.Random(seed)
        m = cls(width, height)
        # scatter some blobs of terrain
        for kind, blobs, size in ((FOREST, 7, 5), (HILL, 4, 3), (WATER, 3, 4), (MOUNTAIN, 2, 3)):
            for _ in range(blobs):
                cx = rng.randrange(width)
                cy = rng.randrange(height)
                for _ in range(size * 3):
                    x = cx + rng.randint(-size // 2, size // 2)
                    y = cy + rng.randint(-size // 2, size // 2)
                    if m.in_bounds(x, y):
                        m.tiles[y][x] = kind
        # keep the deployment columns clear
        for y in range(height):
            for x in (0, 1, width - 2, width - 1):
                m.tiles[y][x] = PLAINS
        return m

    def in_bounds(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def terrain(self, x, y):
        return self.tiles[y][x]

    def cost(self, x, y):
        return TERRAIN_COST[self.tiles[y][x]]

    def passable(self, x, y):
        return self.in_bounds(x, y) and self.cost(x, y) is not None

    def neighbors(self, pos):
        x, y = pos
        for dx, dy in DIRECTIONS:
            nx, ny = x + dx, y + dy
            if self.passable(nx, ny):
                yield (nx, ny)

    def render(self, units=()):
        grid = [row[:] for row in self.tiles]
        for u in units:
            if u.alive():
                grid[u.y][u.x] = u.symbol
        return "\n".join("".join(row) for row in grid)

    def to_dict(self):
        return {"width": self.width, "height": self.height,
                "rows": ["".join(r) for r in self.tiles]}

    @classmethod
    def from_dict(cls, d):
        tiles = [list(row) for row in d["rows"]]
        return cls(d["width"], d["height"], tiles)

    def checksum(self):
        h = 0
        for y, row in enumerate(self.tiles):
            for x, t in enumerate(row):
                h = (h * 31 + ord(t) * (x + 1) + y) % 1000000007
        return h


# ---------------------------------------------------------------------------
# Pathfinding
# ---------------------------------------------------------------------------

def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar(game_map, start, goal, blocked=None):  # zen: no frozenset (J47)
    """Return list of positions from start (exclusive) to goal (inclusive),
    or None if there is no path. `blocked` cells cannot be entered, except the
    goal itself (so we can path to an enemy's square)."""
    if blocked is None:
        blocked = set()
    if start == goal:
        return []
    open_heap = [(manhattan(start, goal), 0, start)]
    came_from = {start: None}
    g_score = {start: 0}
    counter = 0
    found = False  # zen: no while/else (J47): a flag set at the break
    while open_heap:
        _, _, current = heapq.heappop(open_heap)
        if current == goal:
            found = True
            break
        for nb in game_map.neighbors(current):
            if nb in blocked and nb != goal:
                continue
            new_g = g_score[current] + game_map.cost(*nb)
            if nb not in g_score or new_g < g_score[nb]:
                g_score[nb] = new_g
                came_from[nb] = current
                counter += 1
                heapq.heappush(open_heap, (new_g + manhattan(nb, goal), counter, nb))
    if not found:
        return None
    if goal not in came_from:
        return None
    path = []
    node = goal
    while node != start:
        path.append(node)
        node = came_from[node]
    path.reverse()
    return path


def path_cost(game_map, path):
    return sum(game_map.cost(x, y) for x, y in path)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

class EventBus:
    def __init__(self):
        self._handlers = {}
        self.fired = {}

    def on(self, name, callback):
        self._handlers.setdefault(name, []).append(callback)
        return callback

    def off(self, name, callback):
        handlers = self._handlers.get(name, [])
        if callback in handlers:
            handlers.remove(callback)

    def emit(self, name, **payload):
        self.fired[name] = self.fired.get(name, 0) + 1
        for cb in list(self._handlers.get(name, [])):
            cb(**payload)


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------

# zen: a class variable cannot be written through its class (J47): the id counter is a module variable
_next_unit_id = 1


class Unit:
    kind = "unit"
    symbol = "?"
    max_hp = 10
    base_attack = 3
    base_defense = 1
    move_points = 4
    attack_range = 1

    def __init__(self, team, x, y, uid=None):
        global _next_unit_id
        if uid is None:
            uid = _next_unit_id
            _next_unit_id += 1
        else:
            _next_unit_id = max(_next_unit_id, uid + 1)
        self.uid = uid
        self.team = team
        self.x = x
        self.y = y
        self._hp = self.max_hp
        self.kills = 0
        self.xp = 0
        self.moved_total = 0

    def __repr__(self):
        return f"{self.__class__.__name__}(#{self.uid} t{self.team} @{self.x},{self.y} hp={self.hp()})"

    # zen: no @property in a class (J47): plain getter/setter methods, every `u.hp` is `u.hp()`
    def hp(self):
        return self._hp

    def set_hp(self, value):
        self._hp = max(0, min(self.max_hp, value))

    def alive(self):
        return self._hp > 0

    def pos(self):
        return (self.x, self.y)

    def set_pos(self, value):
        self.x, self.y = value

    def level(self):
        return 1 + self.xp // 10

    def attack(self):
        return self.base_attack + (self.level() - 1)

    def defense_on(self, game_map):
        return self.base_defense + TERRAIN_DEFENSE[game_map.terrain(self.x, self.y)]

    def can_attack(self, other):
        return other.alive() and other.team != self.team and \
            manhattan(self.pos(), other.pos()) <= self.attack_range

    @staticmethod
    def damage_formula(attack, defense, roll):
        dmg = attack + roll - defense
        return dmg if dmg > 1 else 1

    def bonus_against(self, other):
        return 0

    def to_dict(self):
        return {"kind": self.kind, "uid": self.uid, "team": self.team,
                "x": self.x, "y": self.y, "hp": self.hp(), "kills": self.kills,
                "xp": self.xp, "moved": self.moved_total}

    @classmethod
    def from_dict(cls, d):
        unit_cls = UNIT_TYPES[d["kind"]]
        u = unit_cls(d["team"], d["x"], d["y"], uid=d["uid"])
        u.set_hp(d["hp"])
        u.kills = d["kills"]
        u.xp = d["xp"]
        u.moved_total = d["moved"]
        return u


class Infantry(Unit):
    kind = "infantry"
    symbol = "i"
    max_hp = 12
    base_attack = 4
    base_defense = 2
    move_points = 4

    def __init__(self, team, x, y, uid=None):
        super().__init__(team, x, y, uid)
        self.dug_in = False


class Archer(Unit):
    kind = "archer"
    symbol = "a"
    max_hp = 8
    base_attack = 4
    base_defense = 0
    move_points = 4
    attack_range = 3

    def __init__(self, team, x, y, uid=None):
        super().__init__(team, x, y, uid)
        self.arrows = 20

    def can_attack(self, other):
        return self.arrows > 0 and super().can_attack(other)

    def to_dict(self):
        d = super().to_dict()
        d["arrows"] = self.arrows
        return d

    @classmethod
    def from_dict(cls, d):
        u = super().from_dict(d)
        u.arrows = d.get("arrows", 20)
        return u


class Cavalry(Unit):
    kind = "cavalry"
    symbol = "c"
    max_hp = 14
    base_attack = 5
    base_defense = 1
    move_points = 7

    def bonus_against(self, other):
        # cavalry charges archers
        return 3 if isinstance(other, Archer) else 0


class Knight(Cavalry):
    kind = "knight"
    symbol = "k"
    max_hp = 18
    base_attack = 6
    base_defense = 3
    move_points = 5

    def __init__(self, team, x, y, uid=None):
        super().__init__(team, x, y, uid)
        self.banner = f"House{team}"

    def bonus_against(self, other):
        return super().bonus_against(other) + (1 if isinstance(other, Infantry) else 0)


UNIT_TYPES = {cls.kind: cls for cls in (Unit, Infantry, Archer, Cavalry, Knight)}


# ---------------------------------------------------------------------------
# Game state
# ---------------------------------------------------------------------------

class Game:
    MAX_TURNS = 60

    def __init__(self, game_map, units, seed, teams=(0, 1)):
        self.map = game_map
        self.units = units
        self.teams = list(teams)
        self.turn = 0
        self.seed = seed
        self.rng = random.Random(seed)
        self.events = EventBus()
        self.log = []
        self.moves = []          # recorded actions for replay
        self.winner = None
        self.damage_dealt = {t: 0 for t in self.teams}
        self._install_handlers()

    # -- event wiring -------------------------------------------------------

    def _install_handlers(self):
        def on_kill(attacker, victim):
            attacker.kills += 1
            attacker.xp += 5
            self.log.append(f"T{self.turn}: #{attacker.uid} killed #{victim.uid}")

        def on_damage(attacker, victim, amount):
            self.damage_dealt[attacker.team] += amount
            attacker.xp += 1

        def on_level_check(unit, old_level):
            if unit.level() > old_level:
                self.log.append(f"T{self.turn}: #{unit.uid} reached level {unit.level()}")

        self.events.on("kill", on_kill)
        self.events.on("damage", on_damage)
        self.events.on("xp", on_level_check)

    # -- queries ------------------------------------------------------------

    def living(self, team=None):
        return [u for u in self.units if u.alive() and (team is None or u.team == team)]

    def unit_at(self, pos):
        for u in self.units:
            if u.alive() and u.pos() == pos:
                return u
        return None

    def occupied(self, exclude=None):
        return set(u.pos() for u in self.units if u.alive() and u is not exclude)  # zen: no frozenset (J47)

    def unit_by_id(self, uid):
        for u in self.units:
            if u.uid == uid:
                return u
        raise KeyError(uid)

    # -- actions ------------------------------------------------------------

    def reachable_prefix(self, unit, path):
        """Cut a path down to what the unit can walk this turn."""
        budget = unit.move_points
        taken = []
        occ = self.occupied(exclude=unit)
        for step in path:
            c = self.map.cost(*step)
            if c > budget or step in occ:
                break
            budget -= c
            taken.append(step)
        return taken

    def do_move(self, unit, dest):
        unit.moved_total += manhattan(unit.pos(), dest)
        unit.set_pos(dest)
        self.events.emit("move", unit=unit, dest=dest)

    def do_attack(self, attacker, defender, roll):
        old_level = attacker.level()
        defense = defender.defense_on(self.map)
        atk = attacker.attack() + attacker.bonus_against(defender)
        dmg = Unit.damage_formula(atk, defense, roll)
        if isinstance(attacker, Archer):
            attacker.arrows -= 1
        defender.set_hp(defender.hp() - (dmg))
        self.events.emit("damage", attacker=attacker, victim=defender, amount=dmg)
        if not defender.alive():
            self.events.emit("kill", attacker=attacker, victim=defender)
        elif manhattan(attacker.pos(), defender.pos()) == 1 and defender.can_attack(attacker):
            # melee counterattack at half strength
            counter = Unit.damage_formula(defender.attack() // 2, attacker.defense_on(self.map), 0)
            attacker.set_hp(attacker.hp() - (counter))
            self.events.emit("damage", attacker=defender, victim=attacker, amount=counter)
            if not attacker.alive():
                self.events.emit("kill", attacker=defender, victim=attacker)
        self.events.emit("xp", unit=attacker, old_level=old_level)
        return dmg

    def apply(self, action):
        """Apply a recorded action dict. Used both live and for replay."""
        kind = action["type"]
        unit = self.unit_by_id(action["uid"])
        if kind == "move":
            self.do_move(unit, tuple(action["to"]))
        elif kind == "attack":
            target = self.unit_by_id(action["target"])
            self.do_attack(unit, target, action["roll"])
        elif kind == "hold":
            if isinstance(unit, Infantry):
                unit.dug_in = True
            unit.set_hp(unit.hp() + (1))
        else:
            raise ValueError(f"unknown action {kind}")
        self.moves.append(action)

    # -- turn loop ----------------------------------------------------------

    def check_winner(self):
        alive_teams = {u.team for u in self.units if u.alive()}
        if len(alive_teams) == 1:
            self.winner = next(iter(alive_teams))  # zen: no set.pop() (J47)
        elif not alive_teams:
            self.winner = -1
        return self.winner

    def score(self, team):
        return sum(u.hp() + u.kills * 5 for u in self.living(team))

    def play_turn(self, ai_by_team):
        self.turn += 1
        for team in self.teams:
            ai = ai_by_team[team]
            for unit in sorted(self.living(team), key=lambda u: u.uid):
                if not unit.alive():
                    continue
                for action in ai.decide(self, unit):
                    self.apply(action)
                if self.check_winner() is not None:
                    return

    def run(self, ai_by_team, max_turns=None, stop_at=None):
        limit = max_turns or self.MAX_TURNS
        while self.winner is None and self.turn < limit:
            if stop_at is not None and self.turn >= stop_at:
                break
            self.play_turn(ai_by_team)
        if self.winner is None and self.turn >= limit:
            a, b = self.score(self.teams[0]), self.score(self.teams[1])
            self.winner = self.teams[0] if a > b else self.teams[1] if b > a else -1

    # -- persistence --------------------------------------------------------

    def to_dict(self):
        return {
            "seed": self.seed,
            "turn": self.turn,
            "teams": self.teams,
            "map": self.map.to_dict(),
            "units": [u.to_dict() for u in self.units],
            "rng": _rng_state_to_json(self.rng.getstate()),
            "moves": self.moves,
            "log": self.log,
            "damage": {str(k): v for k, v in self.damage_dealt.items()},
            "winner": self.winner,
        }

    @classmethod
    def from_dict(cls, d):
        m = GameMap.from_dict(d["map"])
        units = [Unit.from_dict(ud) for ud in d["units"]]
        g = cls(m, units, d["seed"], teams=d["teams"])
        g.turn = d["turn"]
        g.rng.setstate(_rng_state_from_json(d["rng"]))
        g.moves = [dict(mv) for mv in d["moves"]]
        g.log = list(d["log"])
        g.damage_dealt = {int(k): v for k, v in d["damage"].items()}
        g.winner = d["winner"]
        return g

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=1, sort_keys=True)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls.from_dict(json.load(f))

    def state_signature(self):
        parts = []
        for u in sorted(self.units, key=lambda u: u.uid):
            parts.append(f"{u.uid}:{u.kind}:{u.team}:{u.x},{u.y}:{u.hp()}:{u.kills}:{u.xp}")
        return "|".join(parts)

    def checksum(self):
        h = 17
        for ch in self.state_signature():
            h = (h * 131 + ord(ch)) & 0xFFFFFFFF
        return h


def _rng_state_to_json(state):
    version, internal, gauss = state
    return [version, list(internal), gauss]


def _rng_state_from_json(data):
    version, internal, gauss = data
    return (version, tuple(internal), gauss)


# ---------------------------------------------------------------------------
# AI
# ---------------------------------------------------------------------------

class AI:
    name = "base"

    def __init__(self, team):
        self.team = team
        self.decisions = 0

    def decide(self, game, unit):
        self.decisions += 1
        return [{"type": "hold", "uid": unit.uid}]


class GreedyAI(AI):
    """Ranks every possible action with a heap and picks the best one."""
    name = "greedy"

    def __init__(self, team, aggression=1.0):
        super().__init__(team)
        self.aggression = aggression
        self.paths_computed = 0

    def target_value(self, game, unit, enemy):
        expected = Unit.damage_formula(unit.attack() + unit.bonus_against(enemy),
                                       enemy.defense_on(game.map), 2)
        finisher = 10 if expected >= enemy.hp() else 0
        return expected * 2 + finisher + enemy.kills - enemy.hp() * 0.25

    def attack_options(self, game, unit, heap):
        for enemy in game.living():
            if unit.can_attack(enemy):
                value = self.target_value(game, unit, enemy) * self.aggression
                heapq.heappush(heap, (-value, enemy.uid, "attack", enemy))

    def decide(self, game, unit):
        self.decisions += 1
        heap = []
        self.attack_options(game, unit, heap)
        if heap:
            _, _, _, enemy = heapq.heappop(heap)
            roll = game.rng.randint(0, 3)
            return [{"type": "attack", "uid": unit.uid, "target": enemy.uid, "roll": roll}]

        # nothing in range: walk towards the most attractive enemy
        enemies = game.living(1 - self.team)
        if not enemies:
            return [{"type": "hold", "uid": unit.uid}]
        blocked = game.occupied(exclude=unit)
        candidates = []
        for enemy in enemies:
            dist = manhattan(unit.pos(), enemy.pos())
            heapq.heappush(candidates, (dist - self.target_value(game, unit, enemy) * 0.1,
                                        enemy.uid, enemy))
        chosen_path = None
        for _ in range(min(3, len(candidates))):
            _, _, enemy = heapq.heappop(candidates)
            path = astar(game.map, unit.pos(), enemy.pos(), blocked)
            self.paths_computed += 1
            if path:
                chosen_path = path[:-1]  # stop before the enemy square
                break
        if not chosen_path:
            return [{"type": "hold", "uid": unit.uid}]
        steps = game.reachable_prefix(unit, chosen_path)
        if not steps:
            return [{"type": "hold", "uid": unit.uid}]
        actions = [{"type": "move", "uid": unit.uid, "to": list(steps[-1])}]
        # after moving, try a quick attack check from the new square
        old = unit.pos()
        unit.set_pos(steps[-1])
        heap = []
        self.attack_options(game, unit, heap)
        unit.set_pos(old)
        if heap:
            _, _, _, enemy = heap[0]
            roll = game.rng.randint(0, 3)
            actions.append({"type": "attack", "uid": unit.uid, "target": enemy.uid, "roll": roll})
        return actions


class CautiousAI(GreedyAI):
    """Like greedy but pulls back badly hurt units to heal."""
    name = "cautious"

    def decide(self, game, unit):
        if unit.hp() <= unit.max_hp // 3:
            threats = [e for e in game.living(1 - self.team) if manhattan(e.pos(), unit.pos()) <= 4]
            if threats:
                self.decisions += 1
                best = unit.pos()
                best_score = -math.inf
                occ = game.occupied(exclude=unit)
                for nb in game.map.neighbors(unit.pos()):
                    if nb in occ:
                        continue
                    score = sum(manhattan(nb, t.pos()) for t in threats) + \
                        TERRAIN_DEFENSE[game.map.terrain(*nb)]
                    if score > best_score:
                        best, best_score = nb, score
                if best != unit.pos():
                    return [{"type": "move", "uid": unit.uid, "to": list(best)}]
                return [{"type": "hold", "uid": unit.uid}]
        return super().decide(game, unit)


# ---------------------------------------------------------------------------
# Setup helpers
# ---------------------------------------------------------------------------

ARMY_LAYOUT = ["infantry", "infantry", "archer", "cavalry", "infantry",
               "knight", "archer", "infantry", "cavalry", "archer"]


def build_army(team, game_map):
    units = []
    col = 0 if team == 0 else game_map.width - 1
    step = max(1, game_map.height // len(ARMY_LAYOUT))
    for i, kind in enumerate(ARMY_LAYOUT):
        y = (i * step) % game_map.height
        x = col if i % 2 == 0 else (col + 1 if team == 0 else col - 1)
        units.append(UNIT_TYPES[kind](team, x, y))
    return units


def new_game(seed, width=24, height=14):
    global _next_unit_id
    _next_unit_id = 1
    m = GameMap.generate(width, height, seed)
    units = build_army(0, m) + build_army(1, m)
    return Game(m, units, seed)


def pathfinding_selftest(game_map):
    rng = random.Random(1234)
    found = 0
    total_len = 0
    total_cost = 0
    cells = [(x, y) for y in range(game_map.height) for x in range(game_map.width)
             if game_map.passable(x, y)]
    for _ in range(60):
        a = rng.choice(cells)
        b = rng.choice(cells)
        p = astar(game_map, a, b)
        if p is not None:
            found += 1
            total_len += len(p)
            total_cost += path_cost(game_map, p)
            # a path must be at least as long as the manhattan distance
            assert len(p) >= manhattan(a, b)
            # every step is adjacent to the previous one
            prev = a
            for step in p:
                assert manhattan(prev, step) == 1
                prev = step
    return found, total_len, total_cost


def team_summary(game, team):
    alive = game.living(team)
    by_kind = {}
    for u in alive:
        by_kind[u.kind] = by_kind.get(u.kind, 0) + 1
    kinds = ", ".join(f"{k}={v}" for k, v in sorted(by_kind.items()))
    return (f"team {team}: alive={len(alive)} hp={sum(u.hp() for u in alive)} "
            f"kills={sum(u.kills for u in game.units if u.team == team)} [{kinds}]")


def replay(initial_dict, moves):
    """Rebuild from the initial snapshot and apply recorded moves blindly."""
    g = Game.from_dict(initial_dict)
    for mv in moves:
        g.apply(mv)
        if g.check_winner() is not None:
            pass
    return g


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def play_match(seed, tmpdir, verbose=False):
    game = new_game(seed)
    initial = json.loads(json.dumps(game.to_dict()))
    ais = {0: GreedyAI(0, aggression=1.1), 1: CautiousAI(1)}

    moves_seen = []
    game.events.on("move", lambda unit, dest: moves_seen.append((unit.uid, dest)))

    # play half, save, load, continue with the loaded game
    game.run(ais, stop_at=8)
    save_path = os.path.join(tmpdir, f"strategy_save_{seed}.json")
    game.save(save_path)
    mid_sig = game.state_signature()
    loaded = Game.load(save_path)
    assert loaded.state_signature() == mid_sig, "load mismatch"
    assert loaded.turn == game.turn
    loaded.run(ais)
    os.remove(save_path)

    # the original keeps going too; both must agree because RNG state was saved
    game.run(ais)
    assert game.checksum() == loaded.checksum(), "save/load diverged"
    assert game.winner == loaded.winner

    replayed = replay(initial, loaded.moves)
    same = replayed.state_signature() == loaded.state_signature()

    if verbose:
        print(f"-- match seed={seed} --")
        print(game.map.render(game.units))
    return {
        "seed": seed,
        "game": loaded,
        "turns": loaded.turn,
        "winner": loaded.winner,
        "moves": len(loaded.moves),
        "move_events": len(moves_seen),
        "checksum": loaded.checksum(),
        "replay_checksum": replayed.checksum(),
        "replay_same": same,
        "mid_signature_len": len(mid_sig),
        "ais": ais,
    }


def main():
    tmpdir = os.getenv("TMPDIR") or "/tmp"  # zen: no os.environ (J47)
    random.seed(42)

    m = GameMap.generate(24, 14, 7)
    print("map checksum:", m.checksum())
    counts = {}
    for row in m.tiles:
        for t in row:
            counts[t] = counts.get(t, 0) + 1
    print("terrain:", " ".join(f"{k}:{counts[k]}" for k in sorted(counts)))
    found, plen, pcost = pathfinding_selftest(m)
    print(f"astar selftest: found={found}/60 total_len={plen} total_cost={pcost}")

    # class/static method checks
    assert Unit.damage_formula(5, 10, 0) == 1
    assert Unit.damage_formula(7, 2, 3) == 8
    k = Knight(0, 0, 0, uid=999)
    a = Archer(1, 1, 0, uid=998)
    print("knight vs archer bonus:", k.bonus_against(a), "| knight mro:",
          " > ".join(c.__name__ for c in [Knight, Cavalry, Unit]) + " > object")  # zen: no __mro__ (J47)
    k.set_hp(1000)
    print("hp clamp:", k.hp(), "max:", Knight.max_hp)
    k.set_hp(k.hp() - (50))
    print("dead knight alive?", k.alive())

    results = []
    for seed in (3, 11, 29, 101):
        res = play_match(seed, tmpdir, verbose=(seed == 3))
        results.append(res)
        g = res["game"]
        print(f"seed {seed:>3}: turns={res['turns']:>2} winner={res['winner']:>2} "
              f"moves={res['moves']:>4} checksum={res['checksum']:>10} "
              f"replay={'same' if res['replay_same'] else 'DIFF'}")
        print("   ", team_summary(g, 0))
        print("   ", team_summary(g, 1))
        print(f"    damage: {g.damage_dealt[0]} vs {g.damage_dealt[1]}  "
              f"events: {sorted(g.events.fired.items())}")
        top = sorted(g.units, key=lambda u: (-u.kills, -u.xp, u.uid))[:3]
        print("    top:", ", ".join(f"#{u.uid}{u.symbol}(k{u.kills},L{u.level()})" for u in top))
        for line in g.log[:3]:
            print("    log:", line)

    all_same = all(r["replay_same"] for r in results)
    for r in results:
        assert r["checksum"] == r["replay_checksum"], f"replay mismatch seed {r['seed']}"

    wins = {}
    for r in results:
        wins[r["winner"]] = wins.get(r["winner"], 0) + 1
    total_moves = sum(r["moves"] for r in results)
    combined = 0
    for r in results:
        combined = (combined * 1000003 + r["checksum"]) % 1000000007  # zen: ints are 64 bits (J47): a modulus that keeps the product small
    decisions = sum(ai.decisions for r in results for ai in r["ais"].values())
    paths = sum(getattr(ai, "paths_computed", 0) for r in results for ai in r["ais"].values())

    print("=== summary ===")
    print("matches:", len(results))
    print("wins:", {k: wins[k] for k in sorted(wins)})
    print("total moves:", total_moves)
    print("ai decisions:", decisions, "paths:", paths)
    print("replay identical:", all_same)
    print("combined checksum:", combined)
    leftovers = [f for f in os.listdir(tmpdir) if f.startswith("strategy_save_")]
    print("temp files left:", len(leftovers))
    print("ok")


if __name__ == "__main__":
    main()
