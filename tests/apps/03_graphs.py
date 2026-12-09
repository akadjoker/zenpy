# Graph algorithms: binary heap, Dijkstra, BFS, topo sort, union-find, Kruskal, SCC.
class Heap:
    def __init__(self):
        self.a = []
    def push(self, item):
        a = self.a
        a.append(item)
        i = len(a) - 1
        while i > 0:
            p = (i - 1) // 2
            if a[p][0] <= a[i][0]:
                break
            a[p], a[i] = a[i], a[p]
            i = p
    def pop(self):
        a = self.a
        top = a[0]
        last = a.pop()
        if len(a) > 0:
            a[0] = last
            i = 0
            n = len(a)
            while True:
                l = 2 * i + 1
                r = l + 1
                m = i
                if l < n and a[l][0] < a[m][0]:
                    m = l
                if r < n and a[r][0] < a[m][0]:
                    m = r
                if m == i:
                    break
                a[m], a[i] = a[i], a[m]
                i = m
        return top
    def __len__(self):
        return len(self.a)

def make_graph(n, seed):
    s = seed
    edges = []
    for u in range(n):
        for k in range(3):
            s = (s * 214013 + 2531011) % 4294967296
            v = (s >> 16) % n
            w = 1 + (s >> 8) % 20
            if u != v:
                edges.append((u, v, w))
    return edges

def adj_of(n, edges):
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))
    return adj

def dijkstra(adj, src):
    INF = 10 ** 9
    dist = [INF] * len(adj)
    dist[src] = 0
    h = Heap()
    h.push((0, src))
    while len(h) > 0:
        d, u = h.pop()
        if d > dist[u]:
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                h.push((nd, v))
    return dist

def bfs(adj, src):
    seen = {src: 0}
    q = [src]
    head = 0
    while head < len(q):
        u = q[head]
        head += 1
        for v, _ in adj[u]:
            if v not in seen:
                seen[v] = seen[u] + 1
                q.append(v)
    return seen

def topo(n, edges):
    indeg = [0] * n
    out = {}
    for u, v, _ in edges:
        if u < v:
            indeg[v] += 1
            out.setdefault(u, []).append(v)
    ready = [i for i in range(n) if indeg[i] == 0]
    order = []
    while ready:
        ready.sort(reverse=True)
        u = ready.pop()
        order.append(u)
        for v in out.get(u, []):
            indeg[v] -= 1
            if indeg[v] == 0:
                ready.append(v)
    return order

class DSU:
    def __init__(self, n):
        self.p = list(range(n))
        self.size = [1] * n
    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x
    def union(self, a, b):
        a = self.find(a)
        b = self.find(b)
        if a == b:
            return False
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.p[b] = a
        self.size[a] += self.size[b]
        return True

def kruskal(n, edges):
    d = DSU(n)
    total = 0
    used = 0
    for u, v, w in sorted(edges, key=lambda e: (e[2], e[0], e[1])):
        if d.union(u, v):
            total += w
            used += 1
    return total, used

def tarjan(adj):
    n = len(adj)
    index = [0]
    idx = [-1] * n
    low = [0] * n
    onstack = [False] * n
    stack = []
    comps = []
    def strong(v):
        idx[v] = index[0]
        low[v] = index[0]
        index[0] += 1
        stack.append(v)
        onstack[v] = True
        for w, _ in adj[v]:
            if idx[w] == -1:
                strong(w)
                low[v] = min(low[v], low[w])
            elif onstack[w]:
                low[v] = min(low[v], idx[w])
        if low[v] == idx[v]:
            comp = []
            while True:
                w = stack.pop()
                onstack[w] = False
                comp.append(w)
                if w == v:
                    break
            comps.append(sorted(comp))
    for v in range(n):
        if idx[v] == -1:
            strong(v)
    return comps

N = 300
E = make_graph(N, 7)
A = adj_of(N, E)
print("edges", len(E))
d = dijkstra(A, 0)
reach = [x for x in d if x < 10 ** 9]
print("dijkstra reach", len(reach), "max", max(reach), "sum", sum(reach))
print("first20", d[:20])
b = bfs(A, 0)
levels = {}
for k in b:
    levels[b[k]] = levels.get(b[k], 0) + 1
print("bfs levels", sorted(levels.items()))
t = topo(N, E)
print("topo", len(t), t[:15])
print("mst", kruskal(N, [(u, v, w) for u, v, w in E]))
s = tarjan(A)
sizes = sorted([len(c) for c in s], reverse=True)
print("scc count", len(s), "largest", sizes[:3])
