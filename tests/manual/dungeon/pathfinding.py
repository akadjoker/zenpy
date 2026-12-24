"""A* search over the dungeon."""
import heapq


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathFinder:
    def __init__(self, dungeon):
        self.dungeon = dungeon
        self.cache = {}
        self.searches = 0
        self.expanded = 0

    def find(self, start, goal, blocked=None):
        blocked = blocked or set()
        key = (start, goal, tuple(sorted(blocked)))
        if key in self.cache:
            return self.cache[key]
        self.searches += 1
        frontier = [(manhattan(start, goal), 0, start)]
        came_from = {start: None}
        cost = {start: 0}
        while frontier:
            _, spent, current = heapq.heappop(frontier)
            if current == goal:
                break
            if spent > cost[current]:
                continue
            self.expanded += 1
            for nxt in self.dungeon.neighbours(current):
                if nxt in blocked and nxt != goal:
                    continue
                new_cost = spent + 1
                if nxt not in cost or new_cost < cost[nxt]:
                    cost[nxt] = new_cost
                    came_from[nxt] = current
                    heapq.heappush(frontier, (new_cost + manhattan(nxt, goal), new_cost, nxt))
        path = self._rebuild(came_from, start, goal)
        self.cache[key] = path
        return path

    @staticmethod
    def _rebuild(came_from, start, goal):
        if goal not in came_from:
            return []
        path = []
        node = goal
        while node != start:
            path.append(node)
            node = came_from[node]
        path.reverse()
        return path

    def stats(self):
        ratio = self.expanded / self.searches if self.searches else 0.0
        return {"searches": self.searches, "expanded": self.expanded, "per_search": round(ratio, 2)}
