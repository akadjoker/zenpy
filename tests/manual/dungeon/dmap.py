"""Map generation: rooms joined by corridors."""

WALL = "#"
FLOOR = "."
DOOR = "+"
STAIRS = ">"

DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


class Room:
    def __init__(self, x, y, w, h):
        self.x = x
        self.y = y
        self.w = w
        self.h = h

    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)

    def intersects(self, other, margin=1):
        return not (self.x + self.w + margin <= other.x
                    or other.x + other.w + margin <= self.x
                    or self.y + self.h + margin <= other.y
                    or other.y + other.h + margin <= self.y)

    def cells(self):
        for dy in range(self.h):
            for dx in range(self.w):
                yield (self.x + dx, self.y + dy)

    def __contains__(self, pos):
        px, py = pos
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def __len__(self):
        return self.w * self.h

    def __repr__(self):
        return f"Room({self.x}, {self.y}, {self.w}x{self.h})"


class DungeonMap:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.tiles = [[WALL] * width for _ in range(height)]
        self.rooms = []

    def __getitem__(self, pos):
        x, y = pos
        return self.tiles[y][x]

    def __setitem__(self, pos, value):
        x, y = pos
        self.tiles[y][x] = value

    def in_bounds(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def walkable(self, x, y):
        return self.in_bounds(x, y) and self.tiles[y][x] != WALL

    def neighbours(self, pos):
        x, y = pos
        for dx, dy in DIRS:
            nx, ny = x + dx, y + dy
            if self.walkable(nx, ny):
                yield (nx, ny)

    def carve_room(self, room):
        for cell in room.cells():
            self[cell] = FLOOR
        self.rooms.append(room)

    def carve_corridor(self, start, end, horizontal_first):
        x1, y1 = start
        x2, y2 = end
        corner = (x2, y1) if horizontal_first else (x1, y2)
        for a, b in ((start, corner), (corner, end)):
            ax, ay = a
            bx, by = b
            for y in range(min(ay, by), max(ay, by) + 1):
                for x in range(min(ax, bx), max(ax, bx) + 1):
                    if self[x, y] == WALL:
                        self[x, y] = FLOOR

    def place_doors(self):
        doors = []
        for y in range(1, self.height - 1):
            for x in range(1, self.width - 1):
                if self[x, y] != FLOOR or any((x, y) in room for room in self.rooms):
                    continue
                horizontal = self[x - 1, y] == WALL and self[x + 1, y] == WALL
                vertical = self[x, y - 1] == WALL and self[x, y + 1] == WALL
                near_room = any((x + dx, y + dy) in room for dx, dy in DIRS for room in self.rooms)
                if near_room and (horizontal or vertical):
                    self[x, y] = DOOR
                    doors.append((x, y))
        return doors

    def floor_count(self):
        return sum(row.count(FLOOR) for row in self.tiles)

    def render(self, markers=None):
        markers = markers or {}
        lines = []
        for y, row in enumerate(self.tiles):
            line = "".join(markers.get((x, y), tile) for x, tile in enumerate(row))
            lines.append(line)
        return "\n".join(lines)


def generate(rng, width=48, height=20, max_rooms=9):
    dungeon = DungeonMap(width, height)
    attempts = 0
    while len(dungeon.rooms) < max_rooms and attempts < 200:
        attempts += 1
        w, h = rng.randint(4, 9), rng.randint(3, 5)
        room = Room(rng.randint(1, width - w - 2), rng.randint(1, height - h - 2), w, h)
        if any(room.intersects(other) for other in dungeon.rooms):
            continue
        dungeon.carve_room(room)
    dungeon.rooms.sort(key=lambda r: (r.center()[0], r.center()[1]))
    for previous, current in zip(dungeon.rooms, dungeon.rooms[1:]):
        dungeon.carve_corridor(previous.center(), current.center(), rng.chance(50))
    dungeon.place_doors()
    dungeon[dungeon.rooms[-1].center()] = STAIRS
    return dungeon, attempts
