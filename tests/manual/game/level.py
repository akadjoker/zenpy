# The tile map, collision against tiles, line of sight and A* pathfinding.

from core import Heap

TILE = 16

LEVEL = [
    "########################################",
    "#P....#.........#..........~~~~.......c#",
    "#.....#..s......#..........~~~~........#",
    "#.....D.........#....g.....~~~~...s....#",
    "#.....#.........#..........~~~~........#",
    "###.###.........######K######..........#",
    "#.....#..k......#..........#...........#",
    "#..N..#.........#..........#....a......#",
    "#.....######.####..........#...........#",
    "#.................................####.#",
    "#..h.......s.........g.......#...#..#.#",
    "#.................................#..#.#",
    "#######..#############.####..#...####..#",
    "#.....#..#...........#.#..#..#.........#",
    "#..c..D..#.....a.....#.#..#..#....h....#",
    "#.....#..#...........#.#..#..#.........#",
    "#######..#####.#######.#..#..######D####",
    "#.............................#........#",
    "#...s.....~~~~~~..............#...k....#",
    "#.........~~~~~~.......a......#........#",
    "#.....g...~~~~~~..............#....c...#",
    "#.............................D......X..#",
    "########################################",
]

WALL = "#"
WATER = "~"
DOOR = "D"
KEY_DOOR = "K"


class TileMap:
    def __init__(self, rows):
        self.w = max([len(r) for r in rows])
        self.h = len(rows)
        self.cells = []
        self.spawns = []
        for y in range(self.h):
            row = rows[y].ljust(self.w, "#")
            line = []
            for x in range(self.w):
                ch = row[x]
                if ch in "PsgaNkhcX":
                    self.spawns.append([ch, x, y])
                    ch = "."
                line.append(ch)
            self.cells.append(line)
        self.open_doors = {}

    def at(self, x, y):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return WALL
        return self.cells[y][x]

    def solid(self, x, y):
        ch = self.at(x, y)
        if ch == WALL:
            return True
        if ch == DOOR or ch == KEY_DOOR:
            return not self.open_doors.get("%d,%d" % (x, y), False)
        return False

    def slows(self, x, y):
        return self.at(x, y) == WATER

    def open_door(self, x, y):
        self.open_doors["%d,%d" % (x, y)] = True

    def cost(self, x, y, through_doors=False):
        if through_doors and self.at(x, y) == DOOR:
            return 2
        if self.solid(x, y):
            return -1
        return 3 if self.slows(x, y) else 1

    def line_of_sight(self, x0, y0, x1, y1):
        """Bresenham over tiles; True when no solid tile lies strictly between the ends."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x = x0
        y = y0
        steps = 0
        while not (x == x1 and y == y1):
            if steps > 0 and self.solid(x, y):
                return False
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy
            steps += 1
        return True

    def find_path(self, sx, sy, gx, gy, limit, through_doors=False):
        """A* on 4 neighbours with water cost; returns tiles from the one after start to the goal, or None."""
        if self.cost(gx, gy, through_doors) < 0:
            return None
        start = sx * 1000 + sy
        goal = gx * 1000 + gy
        heap = Heap()
        heap.push(0, start)
        came = {start: -1}
        cost = {start: 0}
        expanded = 0
        while len(heap) > 0:
            cur = heap.pop()
            if cur == goal:
                break
            expanded += 1
            if expanded > limit:
                return None
            cx = cur // 1000
            cy = cur % 1000
            for d in [[1, 0], [-1, 0], [0, 1], [0, -1]]:
                nx = cx + d[0]
                ny = cy + d[1]
                step = self.cost(nx, ny, through_doors)
                if step < 0:
                    continue
                nk = nx * 1000 + ny
                nc = cost[cur] + step
                if nk not in cost or nc < cost[nk]:
                    cost[nk] = nc
                    came[nk] = cur
                    heap.push(nc + abs(nx - gx) + abs(ny - gy), nk)
        if goal not in came:
            return None
        path = []
        k = goal
        while k != start:
            path.append([k // 1000, k % 1000])
            k = came[k]
        path.reverse()
        return path


def tile_of(px, py):
    return [int(px // TILE), int(py // TILE)]


def move_and_collide(tmap, box, dx, dy):
    """Moves an axis-aligned box (x, y, w, h in pixels) by dx then dy; stops at solid tiles.
    Returns [hit_x, hit_y]."""
    hit_x = False
    hit_y = False
    if dx != 0:
        box["x"] += dx
        if overlaps_solid(tmap, box):
            hit_x = True
            if dx > 0:
                right = box["x"] + box["w"]
                box["x"] = (int(right // TILE)) * TILE - box["w"] - 0.001
            else:
                box["x"] = (int(box["x"] // TILE) + 1) * TILE + 0.001
    if dy != 0:
        box["y"] += dy
        if overlaps_solid(tmap, box):
            hit_y = True
            if dy > 0:
                bottom = box["y"] + box["h"]
                box["y"] = (int(bottom // TILE)) * TILE - box["h"] - 0.001
            else:
                box["y"] = (int(box["y"] // TILE) + 1) * TILE + 0.001
    return [hit_x, hit_y]


def overlaps_solid(tmap, box):
    x0 = int(box["x"] // TILE)
    y0 = int(box["y"] // TILE)
    x1 = int((box["x"] + box["w"]) // TILE)
    y1 = int((box["y"] + box["h"]) // TILE)
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            if tmap.solid(tx, ty):
                return True
    return False
