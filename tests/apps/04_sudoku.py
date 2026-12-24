# Backtracking sudoku + N-queens + permutations via recursion and sets.
def solve(board):
    rows = [set() for _ in range(9)]
    cols = [set() for _ in range(9)]
    boxes = [set() for _ in range(9)]
    empty = []
    for r in range(9):
        for c in range(9):
            v = board[r][c]
            if v == 0:
                empty.append((r, c))
            else:
                rows[r].add(v)
                cols[c].add(v)
                boxes[(r // 3) * 3 + c // 3].add(v)
    steps = [0]
    def bt(i):
        if i == len(empty):
            return True
        best = i
        bestn = 10
        for j in range(i, len(empty)):
            r, c = empty[j]
            b = (r // 3) * 3 + c // 3
            n = 9 - len(rows[r] | cols[c] | boxes[b])
            if n < bestn:
                bestn = n
                best = j
        empty[i], empty[best] = empty[best], empty[i]
        r, c = empty[i]
        b = (r // 3) * 3 + c // 3
        for v in range(1, 10):
            if v in rows[r] or v in cols[c] or v in boxes[b]:
                continue
            steps[0] += 1
            board[r][c] = v
            rows[r].add(v)
            cols[c].add(v)
            boxes[b].add(v)
            if bt(i + 1):
                return True
            rows[r].discard(v)
            cols[c].discard(v)
            boxes[b].discard(v)
            board[r][c] = 0
        empty[i], empty[best] = empty[best], empty[i]
        return False
    ok = bt(0)
    return ok, steps[0]

puzzle = [
    "530070000", "600195000", "098000060",
    "800060003", "400803001", "700020006",
    "060000280", "000419005", "000080079",
]
hard = [
    "000000010", "400000000", "020000000",
    "000050407", "008000300", "001090000",
    "300400200", "050100000", "000806000",
]
for p in (puzzle, hard):
    board = [[int(ch) for ch in row] for row in p]
    ok, steps = solve(board)
    print("solved", ok, "steps>0", steps > 0)
    for row in board:
        print("".join([str(v) for v in row]))
    for r in range(9):
        assert sorted(board[r]) == list(range(1, 10))
        assert sorted([board[x][r] for x in range(9)]) == list(range(1, 10))

def queens(n):
    count = 0
    sols = []
    cols = set()
    d1 = set()
    d2 = set()
    placed = []
    def place(r):
        nonlocal count
        if r == n:
            count += 1
            if len(sols) < 2:
                sols.append(list(placed))
            return
        for c in range(n):
            if c in cols or (r - c) in d1 or (r + c) in d2:
                continue
            cols.add(c); d1.add(r - c); d2.add(r + c); placed.append(c)
            place(r + 1)
            cols.remove(c); d1.remove(r - c); d2.remove(r + c); placed.pop()
    place(0)
    return count, sols

for n in range(4, 9):
    print("queens", n, queens(n))

def perms(xs):
    if len(xs) <= 1:
        return [xs[:]]
    out = []
    for i in range(len(xs)):
        rest = xs[:i] + xs[i + 1:]
        for p in perms(rest):
            out.append([xs[i]] + p)
    return out
ps = perms([1, 2, 3, 4, 5])
print(len(ps), ps[0], ps[-1], ps[57])
