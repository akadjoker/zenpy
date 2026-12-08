# Spatial side of a 2D engine: BVH (recursive build, ray casts), A* on a tile grid with a
# hand-written binary heap, DDA grid ray casting, region queries, an object pool.
# Ordinary Python; runs under CPython and zen, the printed trace must match.
import math


class Rng:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) % 2147483648
        return self.s

    def uniform(self, a, b):
        return a + (b - a) * (self.next() / 2147483648.0)

    def randint(self, a, b):
        return a + self.next() % (b - a + 1)


# ---------------------------------------------------------------- AABB / BVH

class AABB:
    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1

    def union(self, o):
        return AABB(min(self.x0, o.x0), min(self.y0, o.y0), max(self.x1, o.x1), max(self.y1, o.y1))

    def area(self):
        return (self.x1 - self.x0) * (self.y1 - self.y0)

    def center(self):
        return ((self.x0 + self.x1) * 0.5, (self.y0 + self.y1) * 0.5)

    def overlaps(self, o):
        return self.x0 <= o.x1 and o.x0 <= self.x1 and self.y0 <= o.y1 and o.y0 <= self.y1

    def ray(self, ox, oy, dx, dy, tmax):
        tmin = 0.0
        for o, d, lo, hi in ((ox, dx, self.x0, self.x1), (oy, dy, self.y0, self.y1)):
            if abs(d) < 1e-12:
                if o < lo or o > hi:
                    return None
                continue
            inv = 1.0 / d
            t1 = (lo - o) * inv
            t2 = (hi - o) * inv
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return None
        return tmin


class BVHNode:
    __slots__ = ("box", "left", "right", "items", "depth")

    def __init__(self, box, depth):
        self.box = box
        self.left = None
        self.right = None
        self.items = None
        self.depth = depth


def build_bvh(items, depth=0, leaf=4):
    box = items[0][1]
    for _, b in items[1:]:
        box = box.union(b)
    node = BVHNode(box, depth)
    if len(items) <= leaf or depth > 24:
        node.items = items
        return node
    axis = 0 if (box.x1 - box.x0) >= (box.y1 - box.y0) else 1
    items = sorted(items, key=lambda it: (it[1].center()[axis], it[0]))
    # surface-area heuristic over a few split candidates
    best = None
    n = len(items)
    for k in range(1, n):
        if k % max(1, n // 8) and k != n // 2:
            continue
        lb = items[0][1]
        for _, b in items[1:k]:
            lb = lb.union(b)
        rb = items[k][1]
        for _, b in items[k + 1:]:
            rb = rb.union(b)
        cost = lb.area() * k + rb.area() * (n - k)
        if best is None or cost < best[0]:
            best = (cost, k)
    k = best[1]
    node.left = build_bvh(items[:k], depth + 1, leaf)
    node.right = build_bvh(items[k:], depth + 1, leaf)
    return node


def bvh_stats(node):
    if node.items is not None:
        return 1, node.depth, len(node.items)
    l1, d1, c1 = bvh_stats(node.left)
    l2, d2, c2 = bvh_stats(node.right)
    return l1 + l2, max(d1, d2), c1 + c2


def bvh_raycast(root, ox, oy, dx, dy, tmax):
    best = (tmax, -1)
    stack = [root]
    visited = 0
    while stack:
        node = stack.pop()
        visited += 1
        t = node.box.ray(ox, oy, dx, dy, best[0])
        if t is None:
            continue
        if node.items is not None:
            for ident, box in node.items:
                th = box.ray(ox, oy, dx, dy, best[0])
                if th is not None and (th < best[0] or (th == best[0] and ident < best[1])):
                    best = (th, ident)
        else:
            stack.append(node.right)
            stack.append(node.left)
    return best, visited


def bvh_query(node, box, out):
    if not node.box.overlaps(box):
        return out
    if node.items is not None:
        out.extend(i for i, b in node.items if b.overlaps(box))
        return out
    bvh_query(node.left, box, out)
    bvh_query(node.right, box, out)
    return out


# ---------------------------------------------------------------- grid / A*

class Heap:
    def __init__(self):
        self.a = []

    def __len__(self):
        return len(self.a)

    def push(self, item):
        a = self.a
        a.append(item)
        i = len(a) - 1
        while i > 0:
            p = (i - 1) // 2
            if a[i] < a[p]:
                a[i], a[p] = a[p], a[i]
                i = p
            else:
                break

    def pop(self):
        a = self.a
        top = a[0]
        last = a.pop()
        if a:
            a[0] = last
            i = 0
            n = len(a)
            while True:
                l = 2 * i + 1
                r = l + 1
                m = i
                if l < n and a[l] < a[m]:
                    m = l
                if r < n and a[r] < a[m]:
                    m = r
                if m == i:
                    break
                a[i], a[m] = a[m], a[i]
                i = m
        return top


def make_grid(w, h, rng):
    grid = [[0 for _ in range(w)] for _ in range(h)]
    for k in range(w * h // 4):
        x, y = rng.randint(0, w - 1), rng.randint(0, h - 1)
        grid[y][x] = 1
    # a few long walls with gaps
    for y in range(4, h - 4, 7):
        gap = rng.randint(1, w - 2)
        for x in range(w):
            if abs(x - gap) > 1:
                grid[y][x] = 1
    grid[0][0] = 0
    grid[h - 1][w - 1] = 0
    return grid


NEIGHBOURS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
              (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (-1, -1, math.sqrt(2))]


def astar(grid, start, goal):
    h = len(grid)
    w = len(grid[0])

    def heuristic(p):
        dx = abs(p[0] - goal[0])
        dy = abs(p[1] - goal[1])
        return (dx + dy) + (math.sqrt(2) - 2) * min(dx, dy)

    open_heap = Heap()
    g = {start: 0.0}
    came = {}
    closed = set()
    counter = 0
    open_heap.push((heuristic(start), 0, counter, start))
    expanded = 0
    while len(open_heap):
        f, _, _, cur = open_heap.pop()
        if cur in closed:
            continue
        if cur == goal:
            path = [cur]
            while cur in came:
                cur = came[cur]
                path.append(cur)
            path.reverse()
            return path, g[goal], expanded
        closed.add(cur)
        expanded += 1
        cx, cy = cur
        for dx, dy, cost in NEIGHBOURS:
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < w and 0 <= ny < h) or grid[ny][nx]:
                continue
            if dx and dy and (grid[cy][nx] or grid[ny][cx]):
                continue  # no corner cutting
            nxt = (nx, ny)
            ng = g[cur] + cost
            if ng < g.get(nxt, math.inf):
                g[nxt] = ng
                came[nxt] = cur
                counter += 1
                open_heap.push((ng + heuristic(nxt), -ng, counter, nxt))
    return None, math.inf, expanded


def grid_raycast(grid, ox, oy, angle, max_dist=64.0):
    # DDA through unit cells; returns the distance and the cell hit
    dx, dy = math.cos(angle), math.sin(angle)
    x, y = int(math.floor(ox)), int(math.floor(oy))
    step_x = 1 if dx > 0 else -1
    step_y = 1 if dy > 0 else -1
    t_dx = abs(1.0 / dx) if dx != 0 else math.inf
    t_dy = abs(1.0 / dy) if dy != 0 else math.inf
    t_x = ((x + 1 - ox) if dx > 0 else (ox - x)) * t_dx
    t_y = ((y + 1 - oy) if dy > 0 else (oy - y)) * t_dy
    t = 0.0
    h, w = len(grid), len(grid[0])
    while t < max_dist:
        if t_x < t_y:
            t = t_x
            t_x += t_dx
            x += step_x
        else:
            t = t_y
            t_y += t_dy
            y += step_y
        if not (0 <= x < w and 0 <= y < h):
            return t, None
        if grid[y][x]:
            return t, (x, y)
    return max_dist, None


# ---------------------------------------------------------------- pool

class Pool:
    def __init__(self, factory, size):
        self.factory = factory
        self.free = [factory(i) for i in range(size)]
        self.used = {}
        self.created = size
        self.peak = 0

    def take(self):
        if self.free:
            obj = self.free.pop()
        else:
            obj = self.factory(self.created)
            self.created += 1
        self.used[obj["id"]] = obj
        self.peak = max(self.peak, len(self.used))
        return obj

    def give(self, obj):
        del self.used[obj["id"]]
        obj["life"] = 0
        self.free.append(obj)


# ---------------------------------------------------------------- main

def main():
    rng = Rng(2024)
    items = []
    for i in range(600):
        x, y = rng.uniform(0, 500), rng.uniform(0, 500)
        w, h = rng.uniform(1, 12), rng.uniform(1, 12)
        items.append((i, AABB(x, y, x + w, y + h)))
    root = build_bvh(items)
    leaves, depth, count = bvh_stats(root)
    print("bvh leaves", leaves, "depth", depth, "items", count)

    hits = []
    total_visit = 0
    for k in range(200):
        ang = k * 0.0314159 * 2
        ox, oy = 250.0 + 10 * math.cos(k), 250.0 + 10 * math.sin(k)
        (t, ident), visited = bvh_raycast(root, ox, oy, math.cos(ang), math.sin(ang), 1000.0)
        total_visit += visited
        hits.append(ident)
        if k % 25 == 0:
            print(f"ray {k:3d} hit={ident:4d} t={t:9.4f} visited={visited}")
    print("ray hits distinct", len(set(hits)), "misses", hits.count(-1), "visits", total_visit)

    # brute-force check of the BVH queries
    mismatches = 0
    sizes = []
    for k in range(100):
        x, y = rng.uniform(0, 480), rng.uniform(0, 480)
        q = AABB(x, y, x + rng.uniform(5, 60), y + rng.uniform(5, 60))
        fast = sorted(bvh_query(root, q, []))
        slow = [i for i, b in items if b.overlaps(q)]
        if fast != slow:
            mismatches += 1
        sizes.append(len(fast))
    print("queries", len(sizes), "mismatches", mismatches, "sum", sum(sizes), "max", max(sizes))

    grid = make_grid(48, 40, rng)
    walls = sum(row.count(1) for row in grid)
    print("grid walls", walls)
    path, cost, expanded = astar(grid, (0, 0), (47, 39))
    if path:
        print(f"astar len={len(path)} cost={cost:.4f} expanded={expanded} mid={path[len(path) // 2]}")
        turns = sum(1 for a, b, c in zip(path, path[1:], path[2:])
                    if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]))
        print("turns", turns, "first", path[:4], "last", path[-3:])
    else:
        print("astar no path, expanded", expanded)
    for sx, sy, gx, gy in [(5, 1, 40, 30), (47, 0, 0, 39), (20, 20, 21, 21)]:
        if grid[sy][sx] or grid[gy][gx]:
            print("blocked", (sx, sy), (gx, gy))
            continue
        p, c, e = astar(grid, (sx, sy), (gx, gy))
        print("route", (sx, sy), "->", (gx, gy), len(p) if p else None, round(c, 4) if p else c, e)

    hist = {}
    for k in range(90):
        d, cell = grid_raycast(grid, 24.5, 20.5, k * math.tau / 90)
        bucket = int(d // 2) * 2
        hist[bucket] = hist.get(bucket, 0) + 1
        if k % 15 == 0:
            print(f"cast {k:2d} d={d:.5f} cell={cell}")
    print("cast hist", sorted(hist.items()))

    pool = Pool(lambda i: {"id": i, "life": 0, "x": 0.0}, 16)
    live = []
    for frame in range(300):
        for _ in range(rng.randint(0, 3)):
            p = pool.take()
            p["life"] = rng.randint(5, 40)
            p["x"] = rng.uniform(-1, 1)
            live.append(p)
        for p in live:
            p["life"] -= 1
            p["x"] *= 1.01
        dead = [p for p in live if p["life"] <= 0]
        live = [p for p in live if p["life"] > 0]
        for p in dead:
            pool.give(p)
    print("pool created", pool.created, "peak", pool.peak, "live", len(live), "free", len(pool.free),
          "xsum", round(sum(p["x"] for p in live), 6))


main()
