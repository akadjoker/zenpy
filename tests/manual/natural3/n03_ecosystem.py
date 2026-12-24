"""Rabbits, foxes and grass on a grid: many small objects, seeded and repeatable."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict, replace
from typing import ClassVar, Iterator, Optional


class Lcg:
    """A small generator, so the run is the same everywhere."""

    def __init__(self, seed: int = 1):
        self.state = seed

    def random(self) -> float:
        self.state = (self.state * 48271) % 2147483647
        return self.state / 2147483647

    def randint(self, low: int, high: int) -> int:
        return low + int(self.random() * (high - low + 1))

    def choice(self, items):
        return items[self.randint(0, len(items) - 1)]


@dataclass(frozen=True, order=True)
class Cell:
    x: int
    y: int

    def __add__(self, other: Cell) -> Cell:
        return Cell(self.x + other.x, self.y + other.y)

    def distance(self, other: Cell) -> int:
        return abs(self.x - other.x) + abs(self.y - other.y)


STEPS = (Cell(1, 0), Cell(-1, 0), Cell(0, 1), Cell(0, -1))


@dataclass
class Animal:
    where: Cell
    energy: float
    age: int = 0
    children: list[int] = field(default_factory=list, repr=False)
    ident: int = field(default=0, compare=False)

    count: ClassVar[int] = 0
    hunger: ClassVar[float] = 1.0
    birth_at: ClassVar[float] = 12.0
    symbol: ClassVar[str] = "?"

    def __post_init__(self):
        Animal.count += 1
        self.ident = Animal.count

    @property
    def alive(self) -> bool:
        return self.energy > 0

    def live(self, world: World) -> Optional[Animal]:
        self.age += 1
        self.energy -= self.hunger
        self.move(world)
        self.eat(world)
        if self.energy >= self.birth_at:
            self.energy /= 2
            child = type(self)(self.where, self.energy)
            self.children.append(child.ident)
            return child
        return None

    def move(self, world: World) -> None:
        options = [c for c in (self.where + s for s in STEPS) if c in world]
        self.where = world.rng.choice(options)

    def eat(self, world: World) -> None:
        raise NotImplementedError


@dataclass
class Rabbit(Animal):
    symbol: ClassVar[str] = "r"
    birth_at: ClassVar[float] = 9.0

    def eat(self, world):
        self.energy += world.graze(self.where, 3)


@dataclass
class Fox(Animal):
    symbol: ClassVar[str] = "F"
    hunger: ClassVar[float] = 1.5
    kills: int = 0

    def move(self, world):
        prey = min(
            (a for a in world.animals if isinstance(a, Rabbit) and a.alive),
            key=lambda a: (a.where.distance(self.where), a.ident),
            default=None,
        )
        if prey is None:
            super().move(world)
            return
        best = min((self.where + s for s in STEPS if self.where + s in world), key=prey.where.distance)
        self.where = best

    def eat(self, world):
        for other in world.at(self.where):
            if isinstance(other, Rabbit) and other.alive:
                self.energy += other.energy
                other.energy = 0
                self.kills += 1
                break


class World:
    def __init__(self, width: int, height: int, seed: int):
        self.width, self.height = width, height
        self.rng = Lcg(seed)
        self.grass = {Cell(x, y): 5.0 for y in range(height) for x in range(width)}
        self.animals: list[Animal] = []

    def __contains__(self, cell: Cell) -> bool:
        return 0 <= cell.x < self.width and 0 <= cell.y < self.height

    def __iter__(self) -> Iterator[Animal]:
        return iter(self.animals)

    def __len__(self):
        return len(self.animals)

    def at(self, cell):
        return (a for a in self.animals if a.where == cell)

    def graze(self, cell, most):
        taken = min(most, self.grass[cell])
        self.grass[cell] -= taken
        return taken

    def populate(self, kind, count, energy):
        for _ in range(count):
            cell = Cell(self.rng.randint(0, self.width - 1), self.rng.randint(0, self.height - 1))
            self.animals.append(kind(cell, energy))

    def step(self):
        born = [child for animal in self.animals if animal.alive and (child := animal.live(self))]
        self.animals = [a for a in self.animals + born if a.alive]
        for cell in self.grass:
            self.grass[cell] = min(8.0, self.grass[cell] + 0.6)

    def tally(self):
        return {kind.__name__: sum(isinstance(a, kind) for a in self) for kind in (Rabbit, Fox)}

    def __str__(self):
        board = {a.where: a.symbol for a in sorted(self.animals, key=lambda a: a.symbol, reverse=True)}
        return "\n".join("".join(board.get(Cell(x, y), ".") for x in range(self.width)) for y in range(self.height))


def main():
    world = World(16, 8, seed=2026)
    world.populate(Rabbit, 18, 6.0)
    world.populate(Fox, 3, 14.0)
    print(world.animals[0], len(world))
    for day in range(1, 31):
        world.step()
        if day % 6 == 0:
            t = world.tally()
            print(f"day {day:2}: {t['Rabbit']:3} rabbits {t['Fox']:2} foxes, grass {sum(world.grass.values()):.1f}")
    print(world)
    oldest = max(world, key=lambda a: (a.age, -a.ident), default=None)
    if oldest is not None:
        print(type(oldest).__name__, oldest.age, len(oldest.children), f"{oldest.energy:.3f}")
    cell = Cell(1, 2)
    print(cell, replace(cell, y=9), asdict(cell), cell == Cell(1, 2), Cell(0, 5) < cell, len({cell, Cell(1, 2)}))
    try:
        cell.x = 5
    except AttributeError as err:
        print(type(err).__name__, err)
    print("born in all:", Animal.count)


if __name__ == "__main__":
    main()
