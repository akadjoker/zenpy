# broad.py: arvore dinamica de AABBs (como a do Box2D/Bullet), com caixas gordas e consultas de pares.
from vmath import Vec3


def aabb_overlap(alo, ahi, blo, bhi):
    return (alo.x <= bhi.x and ahi.x >= blo.x and alo.y <= bhi.y and ahi.y >= blo.y
            and alo.z <= bhi.z and ahi.z >= blo.z)


def aabb_contains(olo, ohi, ilo, ihi):
    return (olo.x <= ilo.x and olo.y <= ilo.y and olo.z <= ilo.z
            and ohi.x >= ihi.x and ohi.y >= ihi.y and ohi.z >= ihi.z)


def aabb_area(lo, hi):
    dx = hi.x - lo.x
    dy = hi.y - lo.y
    dz = hi.z - lo.z
    return 2.0 * (dx * dy + dy * dz + dz * dx)


class TreeNode:
    def __init__(self, lo, hi, item):
        self.lo = lo
        self.hi = hi
        self.item = item
        self.parent = None
        self.left = None
        self.right = None
        self.height = 0

    def is_leaf(self):
        return self.left is None


class AABBTree:
    def __init__(self, margin=0.1):
        self.root = None
        self.margin = margin
        self.leaf_count = 0
        self.reinserts = 0

    def create_proxy(self, lo, hi, item):
        m = Vec3(self.margin, self.margin, self.margin)
        leaf = TreeNode(lo - m, hi + m, item)
        self.insert_leaf(leaf)
        self.leaf_count += 1
        return leaf

    def create_proxy_fat(self, lo, hi, item):
        # para o carregamento: a caixa gorda que estava gravada
        leaf = TreeNode(lo, hi, item)
        self.insert_leaf(leaf)
        self.leaf_count += 1
        return leaf

    def destroy_proxy(self, leaf):
        self.remove_leaf(leaf)
        self.leaf_count -= 1

    def move_proxy(self, leaf, lo, hi, disp):
        if aabb_contains(leaf.lo, leaf.hi, lo, hi):
            return False
        self.remove_leaf(leaf)
        m = self.margin
        flo = Vec3(lo.x - m, lo.y - m, lo.z - m)
        fhi = Vec3(hi.x + m, hi.y + m, hi.z + m)
        # estica na direcao do movimento
        if disp.x < 0.0:
            flo.x += disp.x * 2.0
        else:
            fhi.x += disp.x * 2.0
        if disp.y < 0.0:
            flo.y += disp.y * 2.0
        else:
            fhi.y += disp.y * 2.0
        if disp.z < 0.0:
            flo.z += disp.z * 2.0
        else:
            fhi.z += disp.z * 2.0
        leaf.lo = flo
        leaf.hi = fhi
        self.insert_leaf(leaf)
        self.reinserts += 1
        return True

    def insert_leaf(self, leaf):
        if self.root is None:
            self.root = leaf
            leaf.parent = None
            return
        # desce escolhendo o filho que menos aumenta a area
        node = self.root
        while not node.is_leaf():
            area = aabb_area(node.lo, node.hi)
            clo = node.lo.min_with(leaf.lo)
            chi = node.hi.max_with(leaf.hi)
            carea = aabb_area(clo, chi)
            cost = 2.0 * carea
            inherit = 2.0 * (carea - area)
            c1 = self.child_cost(node.left, leaf) + inherit
            c2 = self.child_cost(node.right, leaf) + inherit
            if cost < c1 and cost < c2:
                break
            node = node.left if c1 < c2 else node.right
        sibling = node
        old_parent = sibling.parent
        parent = TreeNode(sibling.lo.min_with(leaf.lo), sibling.hi.max_with(leaf.hi), None)
        parent.parent = old_parent
        parent.height = sibling.height + 1
        if old_parent is None:
            self.root = parent
        elif old_parent.left is sibling:
            old_parent.left = parent
        else:
            old_parent.right = parent
        parent.left = sibling
        parent.right = leaf
        sibling.parent = parent
        leaf.parent = parent
        self.refit(parent.parent)

    def child_cost(self, child, leaf):
        lo = child.lo.min_with(leaf.lo)
        hi = child.hi.max_with(leaf.hi)
        if child.is_leaf():
            return aabb_area(lo, hi)
        return aabb_area(lo, hi) - aabb_area(child.lo, child.hi)

    def refit(self, node):
        while node is not None:
            node = self.balance(node)
            node.lo = node.left.lo.min_with(node.right.lo)
            node.hi = node.left.hi.max_with(node.right.hi)
            node.height = 1 + max(node.left.height, node.right.height)
            node = node.parent

    def balance(self, a):
        # rotacao simples quando um lado fica dois niveis mais alto
        if a.is_leaf() or a.height < 2:
            return a
        b = a.left
        c = a.right
        diff = c.height - b.height
        if diff > 1:
            return self.rotate(a, c, b)
        if diff < -1:
            return self.rotate(a, b, c)
        return a

    def rotate(self, a, up, other):
        # "up" sobe para o lugar de "a"; o neto mais alto fica com ele
        f = up.left
        g = up.right
        up.left = a
        up.parent = a.parent
        a.parent = up
        if up.parent is None:
            self.root = up
        elif up.parent.left is a:
            up.parent.left = up
        else:
            up.parent.right = up
        if f.height > g.height:
            up.right = f
            keep = g
        else:
            up.right = g
            keep = f
        if a.left is up:
            a.left = keep
        else:
            a.right = keep
        keep.parent = a
        a.lo = a.left.lo.min_with(a.right.lo)
        a.hi = a.left.hi.max_with(a.right.hi)
        a.height = 1 + max(a.left.height, a.right.height)
        up.lo = up.left.lo.min_with(up.right.lo)
        up.hi = up.left.hi.max_with(up.right.hi)
        up.height = 1 + max(up.left.height, up.right.height)
        return up

    def remove_leaf(self, leaf):
        if leaf is self.root:
            self.root = None
            return
        parent = leaf.parent
        grand = parent.parent
        sibling = parent.right if parent.left is leaf else parent.left
        if grand is None:
            self.root = sibling
            sibling.parent = None
        else:
            if grand.left is parent:
                grand.left = sibling
            else:
                grand.right = sibling
            sibling.parent = grand
            self.refit(grand)
        leaf.parent = None

    def query(self, lo, hi):
        out = []
        if self.root is None:
            return out
        stack = [self.root]
        while stack:
            n = stack.pop()
            if not aabb_overlap(n.lo, n.hi, lo, hi):
                continue
            if n.is_leaf():
                out.append(n.item)
            else:
                stack.append(n.left)
                stack.append(n.right)
        return out

    def leaves(self):
        # gerador das folhas, em profundidade
        if self.root is None:
            return
        stack = [self.root]
        while stack:
            n = stack.pop()
            if n.is_leaf():
                yield n
            else:
                stack.append(n.right)
                stack.append(n.left)

    def query_pairs(self, active):
        # pares (a, b) com a < b em que pelo menos um esta em "active"; ordenados
        pairs = set()
        for leaf in self.leaves():
            if leaf.item not in active:
                continue
            for other in self.query(leaf.lo, leaf.hi):
                if other == leaf.item:
                    continue
                if other < leaf.item:
                    pairs.add((other, leaf.item))
                else:
                    pairs.add((leaf.item, other))
        return sorted(pairs)

    def brute_pairs(self, active):
        ls = list(self.leaves())
        pairs = set()
        for i in range(len(ls)):
            for j in range(i + 1, len(ls)):
                a = ls[i]
                b = ls[j]
                if a.item not in active and b.item not in active:
                    continue
                if aabb_overlap(a.lo, a.hi, b.lo, b.hi):
                    if a.item < b.item:
                        pairs.add((a.item, b.item))
                    else:
                        pairs.add((b.item, a.item))
        return sorted(pairs)

    def raycast(self, o, d, maxt):
        out = []
        if self.root is None:
            return out
        inv = Vec3(1.0 / d.x if abs(d.x) > 1e-12 else 1e12, 1.0 / d.y if abs(d.y) > 1e-12 else 1e12,
                   1.0 / d.z if abs(d.z) > 1e-12 else 1e12)
        stack = [self.root]
        while stack:
            n = stack.pop()
            if not ray_hits_box(o, inv, maxt, n.lo, n.hi):
                continue
            if n.is_leaf():
                out.append(n.item)
            else:
                stack.append(n.left)
                stack.append(n.right)
        out.sort()
        return out

    def depth(self):
        if self.root is None:
            return 0
        return self.root.height

    def validate(self):
        # cada pai contem os filhos e as alturas batem certo
        bad = 0
        for n in self.all_nodes():
            if n.is_leaf():
                continue
            if not aabb_contains(n.lo, n.hi, n.left.lo, n.left.hi) or not aabb_contains(n.lo, n.hi, n.right.lo,
                                                                                       n.right.hi):
                bad += 1
            if n.left.parent is not n or n.right.parent is not n:
                bad += 1
        return bad

    def all_nodes(self):
        if self.root is None:
            return
        stack = [self.root]
        while stack:
            n = stack.pop()
            yield n
            if not n.is_leaf():
                stack.append(n.left)
                stack.append(n.right)


def ray_hits_box(o, inv, maxt, lo, hi):
    tmin = -1e30
    tmax = 1e30
    for i in range(3):
        t1 = (lo[i] - o[i]) * inv[i]
        t2 = (hi[i] - o[i]) * inv[i]
        tmin = max(tmin, min(t1, t2))
        tmax = min(tmax, max(t1, t2))
    return tmax >= max(tmin, 0.0) and tmin <= maxt
