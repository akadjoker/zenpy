# Random object graphs through copy and deepcopy, the same in python3 and in zen: the shape of the copy is printed
# with a number for each object, so sharing and cycles show.
#   edge_copy_random.py [first seed] [seeds] [graphs]
import copy
import random
import sys
from collections import deque


def arg(i, default):
    return int(sys.argv[i]) if len(sys.argv) > i else default


trace = []


class Node:
    shared = ["class"]

    def __init__(self, a, b):
        self.a = a
        self.b = b


class Leaf(Node):
    pass


class Hook(Node):
    def __deepcopy__(self, memo):
        trace.append("hook")
        new = Hook(None, None)
        new.b = copy.deepcopy(self.b, memo)
        new.a = copy.deepcopy(self.a, memo)
        return new

    def __copy__(self):
        trace.append("copy")
        return Hook(self.b, self.a)


class Reduced(Node):
    def __reduce__(self):
        trace.append("reduce")
        return (Reduced, (1, 2), {"a": self.a, "b": self.b})


class State(Node):
    def __getstate__(self):
        trace.append("get")
        return {"a": self.a, "b": self.b}

    def __setstate__(self, state):
        trace.append("set")
        self.a = state["a"]
        self.b = state["b"]


KINDS = [Node, Leaf, Hook, Reduced, State]
ATOMS = [0, 1, -5, 2.5, "", "text", None, True]


def make(r, size):
    # objects first, then references to any of them: cycles everywhere, but none through a Hook alone
    pool = []
    for i in range(size):
        kind = r.randrange(10)
        if kind < 3:
            pool.append([])
        elif kind < 5:
            pool.append({})
        elif kind == 5:
            pool.append(set([ATOMS[r.randrange(8)] for k in range(r.randrange(4))]))
        elif kind == 6:
            pool.append(deque([], [None, 3][r.randrange(2)]))
        else:
            pool.append(KINDS[r.randrange(5)](None, None))

    def ref(at):
        if r.randrange(3) == 0:
            return ATOMS[r.randrange(8)]
        to = r.randrange(size)
        # from a hook only forward: an unfinished copy of a hooked object is not in the memo
        return pool[to] if hooks == 0 or to > at else ATOMS[r.randrange(8)]
    hooks = 0
    for x in pool:
        if isinstance(x, (Hook, Reduced)):
            hooks += 1
    for i in range(size):
        x = pool[i]
        if isinstance(x, (list, deque)) and not isinstance(x, tuple):
            for k in range(r.randrange(5)):
                x.append(ref(i))
        elif isinstance(x, dict):
            for k in range(r.randrange(5)):
                x["k" + str(k)] = ref(i)
        elif isinstance(x, Node):
            x.a = ref(i)
            x.b = ref(i)
            if r.randrange(4) == 0:
                x.extra = ref(i)
    return pool


def number(x, seen):
    for i in range(len(seen)):
        if seen[i] is x:
            return i
    seen.append(x)
    return -1


def shape(top):
    seen = []
    out = []
    todo = [top]
    number(top, seen)

    def ref(x):
        if x is None or isinstance(x, (int, float, str)):
            return repr(x)
        n = number(x, seen)
        if n < 0:
            todo.append(x)
            n = len(seen) - 1
        return "#" + str(n)
    while todo:
        x = todo.pop(0)
        if isinstance(x, dict):
            out.append("{" + ",".join([k + ":" + ref(x[k]) for k in x]) + "}")
        elif isinstance(x, set):
            out.append("set" + str(sorted([repr(v) for v in x])))
        elif isinstance(x, deque):
            out.append("deque" + str(x.maxlen) + "(" + ",".join([ref(v) for v in x]) + ")")
        elif isinstance(x, Node):
            out.append(type(x).__name__ + "(" + ref(x.a) + "," + ref(x.b) + "," +
                       (ref(x.extra) if hasattr(x, "extra") else "-") + "," + str(x.shared is Node.shared) + ")")
        else:
            out.append("[" + ",".join([ref(v) for v in x]) + "]")
    return [" ".join(out), seen]


def run(seed, graphs):
    r = random.Random(seed)
    for g in range(graphs):
        pool = make(r, r.randrange(1, 14))
        trace.clear()
        before = shape(pool)
        new = copy.deepcopy(pool)
        after = shape(new)
        apart = True
        for x in after[1]:
            for y in before[1]:
                if x is y:
                    apart = False
        print(after[0], after[0] == before[0], apart, shape(pool)[0] == before[0], len(trace), trace[:6])
        trace.clear()
        top = pool[r.randrange(len(pool))]
        print(shape(copy.copy(top))[0], copy.copy(top) is top, trace)


for seed in range(arg(1, 1), arg(1, 1) + arg(2, 3)):
    run(seed, arg(3, 150))
