# A chess engine: FEN, legal move generation (castling, en passant, promotion, pins, check), make/unmake with an
# undo stack, perft and divide, zobrist hashing from a 31-bit LCG, alpha-beta with a transposition table, SAN/UCI
# and a few self-play moves as PGN. The same file runs in CPython and in zen; the output must match line by line.
#
# CHESS_LEVEL=small lowers the perft depths and the search depth (for the slow GC-stress binary).

import os

LEVEL = os.getenv("CHESS_LEVEL")
if LEVEL is None:
    LEVEL = "full"
SMALL = LEVEL == "small"

EMPTY = 0
OFF = 99
WHITE = 0
BLACK = 1
PAWN = 1
KNIGHT = 2
BISHOP = 3
ROOK = 4
QUEEN = 5
KING = 6

F_CAP = 1
F_DOUBLE = 2
F_EP = 4
F_CASTLE = 8
F_PROMO = 16

KNIGHT_D = [-21, -19, -12, -8, 8, 12, 19, 21]
KING_D = [-11, -10, -9, -1, 1, 9, 10, 11]
BISHOP_D = [-11, -9, 9, 11]
ROOK_D = [-10, -1, 1, 10]

FILES = "abcdefgh"
PIECE_CHARS = ".PNBRQK..pnbrqk"
CHAR_PIECE = {}
for ci in range(len(PIECE_CHARS)):
    if PIECE_CHARS[ci] != ".":
        CHAR_PIECE[PIECE_CHARS[ci]] = ci

SQ120 = []
SQ64 = [-1] * 120
for i in range(64):
    s120 = 21 + (i % 8) + (i // 8) * 10
    SQ120.append(s120)
    SQ64[s120] = i

CMASK = [15] * 120
CMASK[21] = 13
CMASK[28] = 14
CMASK[25] = 12
CMASK[91] = 7
CMASK[98] = 11
CMASK[95] = 3


def sq_name(s):
    return FILES[s % 10 - 1] + str(s // 10 - 1)


def parse_sq(t):
    return 21 + FILES.index(t[0]) + (int(t[1]) - 1) * 10


def mk(frm, to, promo, fl):
    return frm | (to << 7) | (promo << 14) | (fl << 18)


def m_from(m):
    return m & 127


def m_to(m):
    return (m >> 7) & 127


def m_promo(m):
    return (m >> 14) & 7


def m_flags(m):
    return m >> 18


def uci(m):
    s = sq_name(m_from(m)) + sq_name(m_to(m))
    p = m_promo(m)
    if p:
        s += "nbrq"[p - 2]
    return s


# ---------------------------------------------------------------- random keys

class Lcg:
    def __init__(self, seed):
        self.state = seed & 0x7FFFFFFF

    def next(self):
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.state

    def key(self):
        a = self.next()
        b = self.next()
        return ((a >> 4) ^ (b << 11) ^ (b >> 17)) & 0x7FFFFFFF


RNG = Lcg(20261208)
ZP = []
for pz in range(16):
    row = []
    for sz in range(120):
        row.append(RNG.key())
    ZP.append(row)
ZC = [RNG.key() for k in range(16)]
ZEP = [RNG.key() for k in range(10)]
ZSIDE = RNG.key()


# ---------------------------------------------------------------- board

class Board:
    def __init__(self):
        self.sq = [OFF] * 120
        for s in SQ120:
            self.sq[s] = EMPTY
        self.side = WHITE
        self.castle = 0
        self.ep = 0
        self.half = 0
        self.full = 1
        self.ksq = [0, 0]
        self.hash = 0
        self.undo = []

    def set_fen(self, fen):
        parts = fen.split()
        for s in SQ120:
            self.sq[s] = EMPTY
        rows = parts[0].split("/")
        for ri in range(8):
            rank = 7 - ri
            f = 0
            for ch in rows[ri]:
                if ch.isdigit():
                    f += int(ch)
                else:
                    s = 21 + f + rank * 10
                    p = CHAR_PIECE[ch]
                    self.sq[s] = p
                    if (p & 7) == KING:
                        self.ksq[p >> 3] = s
                    f += 1
        self.side = WHITE if parts[1] == "w" else BLACK
        self.castle = 0
        if len(parts) > 2:
            for ch in parts[2]:
                if ch == "K":
                    self.castle |= 1
                elif ch == "Q":
                    self.castle |= 2
                elif ch == "k":
                    self.castle |= 4
                elif ch == "q":
                    self.castle |= 8
        self.ep = 0
        if len(parts) > 3 and parts[3] != "-":
            self.ep = parse_sq(parts[3])
        self.half = int(parts[4]) if len(parts) > 4 else 0
        self.full = int(parts[5]) if len(parts) > 5 else 1
        self.undo = []
        self.hash = self.compute_hash()

    def to_fen(self):
        rows = []
        for rank in range(7, -1, -1):
            row = ""
            gap = 0
            for f in range(8):
                p = self.sq[21 + f + rank * 10]
                if p == EMPTY:
                    gap += 1
                else:
                    if gap:
                        row += str(gap)
                        gap = 0
                    row += PIECE_CHARS[p]
            if gap:
                row += str(gap)
            rows.append(row)
        cs = ""
        for bit_char in [[1, "K"], [2, "Q"], [4, "k"], [8, "q"]]:
            if self.castle & bit_char[0]:
                cs += bit_char[1]
        if cs == "":
            cs = "-"
        ep = sq_name(self.ep) if self.ep else "-"
        return "/".join(rows) + " " + "wb"[self.side] + " " + cs + " " + ep + " " + str(self.half) + " " + str(self.full)

    def compute_hash(self):
        h = 0
        for s in SQ120:
            p = self.sq[s]
            if p != EMPTY:
                h ^= ZP[p][s]
        h ^= ZC[self.castle]
        if self.ep:
            h ^= ZEP[self.ep % 10]
        if self.side == BLACK:
            h ^= ZSIDE
        return h

    def show(self):
        lines = []
        for rank in range(7, -1, -1):
            row = str(rank + 1) + " "
            for f in range(8):
                row += " " + PIECE_CHARS[self.sq[21 + f + rank * 10]]
            lines.append(row)
        lines.append("   a b c d e f g h")
        return lines

    def attacked(self, s, by):
        b = self.sq
        if by == WHITE:
            if b[s - 9] == PAWN or b[s - 11] == PAWN:
                return True
        else:
            if b[s + 9] == PAWN + 8 or b[s + 11] == PAWN + 8:
                return True
        base = by << 3
        kn = base + KNIGHT
        for d in KNIGHT_D:
            if b[s + d] == kn:
                return True
        kg = base + KING
        for d in KING_D:
            if b[s + d] == kg:
                return True
        bb = base + BISHOP
        qq = base + QUEEN
        rr = base + ROOK
        for d in BISHOP_D:
            t = s + d
            while b[t] == EMPTY:
                t += d
            if b[t] == bb or b[t] == qq:
                return True
        for d in ROOK_D:
            t = s + d
            while b[t] == EMPTY:
                t += d
            if b[t] == rr or b[t] == qq:
                return True
        return False

    def in_check(self, side):
        return self.attacked(self.ksq[side], side ^ 1)

    def gen_pawn(self, s, moves, caps_only):
        b = self.sq
        side = self.side
        if side == WHITE:
            fwd = 10
            start_lo = 31
            promo_lo = 91
        else:
            fwd = -10
            start_lo = 81
            promo_lo = 21
        u = s + fwd
        promo_rank = promo_lo <= u <= promo_lo + 7
        if b[u] == EMPTY:
            if promo_rank:
                for pr in [QUEEN, ROOK, BISHOP, KNIGHT]:
                    moves.append(mk(s, u, pr, F_PROMO))
            elif not caps_only:
                moves.append(mk(s, u, 0, 0))
                if start_lo <= s <= start_lo + 7 and b[u + fwd] == EMPTY:
                    moves.append(mk(s, u + fwd, 0, F_DOUBLE))
        for side_d in [-1, 1]:
            c = u + side_d
            q = b[c]
            if q != EMPTY and q != OFF and (q >> 3) != side:
                if promo_rank:
                    for pr in [QUEEN, ROOK, BISHOP, KNIGHT]:
                        moves.append(mk(s, c, pr, F_PROMO | F_CAP))
                else:
                    moves.append(mk(s, c, 0, F_CAP))
            elif q == EMPTY and c == self.ep and self.ep != 0:
                moves.append(mk(s, c, 0, F_CAP | F_EP))

    def gen_pseudo(self, caps_only):
        moves = []
        b = self.sq
        side = self.side
        for s in SQ120:
            p = b[s]
            if p == EMPTY or (p >> 3) != side:
                continue
            t = p & 7
            if t == PAWN:
                self.gen_pawn(s, moves, caps_only)
            elif t == KNIGHT or t == KING:
                dirs = KNIGHT_D if t == KNIGHT else KING_D
                for d in dirs:
                    u = s + d
                    q = b[u]
                    if q == EMPTY:
                        if not caps_only:
                            moves.append(mk(s, u, 0, 0))
                    elif q != OFF and (q >> 3) != side:
                        moves.append(mk(s, u, 0, F_CAP))
            else:
                if t == BISHOP:
                    dirs = BISHOP_D
                elif t == ROOK:
                    dirs = ROOK_D
                else:
                    dirs = BISHOP_D + ROOK_D
                for d in dirs:
                    u = s + d
                    while b[u] == EMPTY:
                        if not caps_only:
                            moves.append(mk(s, u, 0, 0))
                        u += d
                    q = b[u]
                    if q != OFF and (q >> 3) != side:
                        moves.append(mk(s, u, 0, F_CAP))
        if not caps_only:
            other = side ^ 1
            k = 25 if side == WHITE else 95
            kbit = 1 if side == WHITE else 4
            qbit = kbit << 1
            if self.castle & kbit and b[k + 1] == EMPTY and b[k + 2] == EMPTY:
                if not self.attacked(k, other) and not self.attacked(k + 1, other) and not self.attacked(k + 2, other):
                    moves.append(mk(k, k + 2, 0, F_CASTLE))
            if self.castle & qbit and b[k - 1] == EMPTY and b[k - 2] == EMPTY and b[k - 3] == EMPTY:
                if not self.attacked(k, other) and not self.attacked(k - 1, other) and not self.attacked(k - 2, other):
                    moves.append(mk(k, k - 2, 0, F_CASTLE))
        return moves

    def make(self, m):
        frm = m & 127
        to = (m >> 7) & 127
        promo = (m >> 14) & 7
        fl = m >> 18
        b = self.sq
        p = b[frm]
        cap = b[to]
        side = self.side
        self.undo.append([m, cap, self.castle, self.ep, self.half, self.hash])
        h = self.hash
        if self.ep:
            h ^= ZEP[self.ep % 10]
        h ^= ZC[self.castle]
        h ^= ZP[p][frm]
        b[frm] = EMPTY
        if fl & F_EP:
            capsq = to - 10 if side == WHITE else to + 10
            h ^= ZP[b[capsq]][capsq]
            b[capsq] = EMPTY
        elif cap != EMPTY:
            h ^= ZP[cap][to]
        np = p
        if promo:
            np = (side << 3) + promo
        b[to] = np
        h ^= ZP[np][to]
        if fl & F_CASTLE:
            if to > frm:
                rf = frm + 3
                rt = frm + 1
            else:
                rf = frm - 4
                rt = frm - 1
            r = b[rf]
            b[rf] = EMPTY
            b[rt] = r
            h ^= ZP[r][rf] ^ ZP[r][rt]
        if (p & 7) == KING:
            self.ksq[side] = to
        self.castle &= CMASK[frm] & CMASK[to]
        h ^= ZC[self.castle]
        self.ep = 0
        if fl & F_DOUBLE:
            self.ep = (frm + to) // 2
            h ^= ZEP[self.ep % 10]
        if (p & 7) == PAWN or cap != EMPTY:
            self.half = 0
        else:
            self.half += 1
        if side == BLACK:
            self.full += 1
        self.side = side ^ 1
        h ^= ZSIDE
        self.hash = h

    def unmake(self):
        u = self.undo.pop()
        m = u[0]
        frm = m & 127
        to = (m >> 7) & 127
        promo = (m >> 14) & 7
        fl = m >> 18
        b = self.sq
        side = self.side ^ 1
        self.side = side
        p = b[to]
        if promo:
            p = (side << 3) + PAWN
        b[frm] = p
        b[to] = u[1]
        if fl & F_EP:
            capsq = to - 10 if side == WHITE else to + 10
            b[capsq] = ((side ^ 1) << 3) + PAWN
        if fl & F_CASTLE:
            if to > frm:
                rf = frm + 3
                rt = frm + 1
            else:
                rf = frm - 4
                rt = frm - 1
            b[rf] = b[rt]
            b[rt] = EMPTY
        if (p & 7) == KING:
            self.ksq[side] = frm
        self.castle = u[2]
        self.ep = u[3]
        self.half = u[4]
        self.hash = u[5]
        if side == BLACK:
            self.full -= 1

    def legal_moves(self):
        out = []
        side = self.side
        for m in self.gen_pseudo(False):
            self.make(m)
            if not self.attacked(self.ksq[side], side ^ 1):
                out.append(m)
            self.unmake()
        return out


# ---------------------------------------------------------------- perft

def perft(bd, depth):
    if depth == 0:
        return 1
    side = bd.side
    n = 0
    for m in bd.gen_pseudo(False):
        bd.make(m)
        if not bd.attacked(bd.ksq[side], side ^ 1):
            if depth == 1:
                n += 1
            else:
                n += perft(bd, depth - 1)
        bd.unmake()
    return n


def perft_stats(bd, depth, st):
    side = bd.side
    for m in bd.gen_pseudo(False):
        bd.make(m)
        if not bd.attacked(bd.ksq[side], side ^ 1):
            if depth == 1:
                st[0] += 1
                fl = m_flags(m)
                if fl & F_CAP:
                    st[1] += 1
                if fl & F_EP:
                    st[2] += 1
                if fl & F_CASTLE:
                    st[3] += 1
                if fl & F_PROMO:
                    st[4] += 1
                if bd.in_check(bd.side):
                    st[5] += 1
                    if len(bd.legal_moves()) == 0:
                        st[6] += 1
            else:
                perft_stats(bd, depth - 1, st)
        bd.unmake()


def hash_walk(bd, depth, acc):
    acc[0] += 1
    if bd.hash != bd.compute_hash():
        acc[1] += 1
    acc[2] = (acc[2] * 31 + bd.hash) & 0x7FFFFFFF
    if depth == 0:
        return
    for m in bd.legal_moves():
        bd.make(m)
        hash_walk(bd, depth - 1, acc)
        bd.unmake()


def divide(bd, depth):
    total = 0
    rows = []
    for m in bd.legal_moves():
        bd.make(m)
        n = perft(bd, depth - 1)
        bd.unmake()
        rows.append([uci(m), n])
        total += n
    rows.sort()
    for r in rows:
        print("  %-6s %7d" % (r[0], r[1]))
    return total


# ---------------------------------------------------------------- SAN

def san(bd, m, legal):
    frm = m_from(m)
    to = m_to(m)
    fl = m_flags(m)
    p = bd.sq[frm]
    t = p & 7
    if fl & F_CASTLE:
        s = "O-O" if to > frm else "O-O-O"
    elif t == PAWN:
        s = ""
        if fl & F_CAP:
            s = FILES[frm % 10 - 1] + "x"
        s += sq_name(to)
        if m_promo(m):
            s += "=" + "NBRQ"[m_promo(m) - 2]
    else:
        s = " PNBRQK"[t]
        others = [o for o in legal if o != m and m_to(o) == to and bd.sq[m_from(o)] == p]
        if len(others) > 0:
            same_file = any([m_from(o) % 10 == frm % 10 for o in others])
            same_rank = any([m_from(o) // 10 == frm // 10 for o in others])
            if not same_file:
                s += FILES[frm % 10 - 1]
            elif not same_rank:
                s += str(frm // 10 - 1)
            else:
                s += sq_name(frm)
        if fl & F_CAP:
            s += "x"
        s += sq_name(to)
    bd.make(m)
    if bd.in_check(bd.side):
        if len(bd.legal_moves()) == 0:
            s += "#"
        else:
            s += "+"
    bd.unmake()
    return s


def find_san(bd, text):
    legal = bd.legal_moves()
    for m in legal:
        if san(bd, m, legal) == text:
            return m
    return 0


# ---------------------------------------------------------------- evaluation

MAT = [0, 100, 320, 330, 500, 900, 0]


def centrality(i):
    f = i % 8
    r = i // 8
    return 7 - (abs(2 * f - 7) + abs(2 * r - 7)) // 2


PST = [[0] * 64 for k in range(7)]
for i in range(64):
    f = i % 8
    r = i // 8
    c = centrality(i)
    PST[PAWN][i] = (r - 1) * 6 + (12 if (f == 3 or f == 4) and (r == 3 or r == 4) else 0) if 0 < r < 7 else 0
    PST[KNIGHT][i] = c * 6 - 14
    PST[BISHOP][i] = c * 3 - 4
    PST[ROOK][i] = 12 if r == 6 else (4 if f == 3 or f == 4 else 0)
    PST[QUEEN][i] = c - 2
    PST[KING][i] = -c * 5 + (14 if r == 0 and (f == 1 or f == 2 or f == 6) else 0)


def evaluate(bd):
    score = 0
    bishops = [0, 0]
    b = bd.sq
    for s in SQ120:
        p = b[s]
        if p == EMPTY:
            continue
        t = p & 7
        i = SQ64[s]
        if p >> 3:
            score -= MAT[t] + PST[t][i ^ 56]
            if t == BISHOP:
                bishops[1] += 1
        else:
            score += MAT[t] + PST[t][i]
            if t == BISHOP:
                bishops[0] += 1
    if bishops[0] >= 2:
        score += 30
    if bishops[1] >= 2:
        score -= 30
    return score if bd.side == WHITE else -score


# ---------------------------------------------------------------- search

INF = 1000000
MATE = 30000
EXACT = 0
LOWER = 1
UPPER = 2


class Searcher:
    def __init__(self, bd):
        self.bd = bd
        self.nodes = 0
        self.qnodes = 0
        self.tt = {}
        self.killers = [[0, 0] for k in range(80)]
        self.hist = {}
        self.cutoffs = 0
        self.tt_hits = 0

    def order(self, moves, ttm, ply):
        b = self.bd.sq
        scored = []
        for m in moves:
            fl = m_flags(m)
            if m == ttm:
                sc = 1000000
            elif fl & F_CAP:
                victim = PAWN if fl & F_EP else (b[m_to(m)] & 7)
                sc = 100000 + victim * 100 - (b[m_from(m)] & 7)
            elif fl & F_PROMO:
                sc = 90000 + m_promo(m)
            elif m == self.killers[ply][0]:
                sc = 80001
            elif m == self.killers[ply][1]:
                sc = 80000
            else:
                sc = self.hist.get(m, 0)
            scored.append([-sc, m])
        scored.sort()
        return [x[1] for x in scored]

    def repeated(self):
        bd = self.bd
        n = len(bd.undo)
        i = n - 2
        lo = n - bd.half
        while i >= 0 and i >= lo:
            if bd.undo[i][5] == bd.hash:
                return True
            i -= 2
        return False

    def qsearch(self, alpha, beta, ply):
        self.qnodes += 1
        bd = self.bd
        stand = evaluate(bd)
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
        if ply >= 70:
            return stand
        side = bd.side
        for m in self.order(bd.gen_pseudo(True), 0, ply):
            bd.make(m)
            if bd.attacked(bd.ksq[side], side ^ 1):
                bd.unmake()
                continue
            sc = -self.qsearch(-beta, -alpha, ply + 1)
            bd.unmake()
            if sc >= beta:
                return sc
            if sc > alpha:
                alpha = sc
        return alpha

    def negamax(self, depth, alpha, beta, ply):
        self.nodes += 1
        bd = self.bd
        if ply > 0 and (bd.half >= 100 or self.repeated()):
            return 0
        incheck = bd.in_check(bd.side)
        if incheck and ply < 40:
            depth += 1
        if depth <= 0:
            return self.qsearch(alpha, beta, ply)
        e = self.tt.get(bd.hash)
        ttm = 0
        if e is not None:
            ttm = e[3]
            if e[0] >= depth and ply > 0:
                self.tt_hits += 1
                if e[2] == EXACT:
                    return e[1]
                if e[2] == LOWER and e[1] >= beta:
                    return e[1]
                if e[2] == UPPER and e[1] <= alpha:
                    return e[1]
        alpha0 = alpha
        best = -INF
        bestm = 0
        legal = 0
        side = bd.side
        for m in self.order(bd.gen_pseudo(False), ttm, ply):
            bd.make(m)
            if bd.attacked(bd.ksq[side], side ^ 1):
                bd.unmake()
                continue
            legal += 1
            sc = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            bd.unmake()
            if sc > best:
                best = sc
                bestm = m
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                self.cutoffs += 1
                if not (m_flags(m) & F_CAP):
                    k = self.killers[ply]
                    if k[0] != m:
                        k[1] = k[0]
                        k[0] = m
                    self.hist[m] = self.hist.get(m, 0) + depth * depth
                break
        if legal == 0:
            return -MATE + ply if incheck else 0
        if best <= alpha0:
            flag = UPPER
        elif best >= beta:
            flag = LOWER
        else:
            flag = EXACT
        self.tt[bd.hash] = [depth, best, flag, bestm]
        return best

    def pv(self, maxlen):
        bd = self.bd
        out = []
        made = 0
        seen = {}
        while made < maxlen:
            e = self.tt.get(bd.hash)
            if e is None or e[3] == 0 or bd.hash in seen:
                break
            seen[bd.hash] = 1
            legal = bd.legal_moves()
            if e[3] not in legal:
                break
            out.append(san(bd, e[3], legal))
            bd.make(e[3])
            made += 1
        while made > 0:
            bd.unmake()
            made -= 1
        return out

    def think(self, maxdepth, verbose):
        best = 0
        score = 0
        for d in range(1, maxdepth + 1):
            score = self.negamax(d, -INF, INF, 0)
            e = self.tt.get(self.bd.hash)
            best = e[3] if e is not None else 0
            if verbose:
                line = self.pv(d + 2)
                print("    depth %d score %6d nodes %6d q %6d cut %5d tt %5d pv %s" % (
                    d, score, self.nodes, self.qnodes, self.cutoffs, self.tt_hits, " ".join(line)))
            if score > MATE - 100 or score < -MATE + 100:
                break
        return [best, score]


# ---------------------------------------------------------------- sections

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
KIWI = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq -"
POS3 = "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - -"
POS4 = "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1"
POS5 = "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8"


def section(title):
    print("")
    print("=" * 8 + " " + title + " " + "=" * (60 - len(title)))


def show_position(bd, name):
    print("-- %s" % name)
    for ln in bd.show():
        print("   " + ln)
    print("   fen  %s" % bd.to_fen())
    print("   hash %08x  side %s  castle %x  ep %s  eval %d" % (
        bd.hash, "wb"[bd.side], bd.castle, sq_name(bd.ep) if bd.ep else "-", evaluate(bd)))


def list_moves(bd):
    legal = bd.legal_moves()
    names = [san(bd, m, legal) for m in legal]
    names.sort()
    print("   %d legal moves" % len(names))
    line = "  "
    for nm in names:
        if len(line) + len(nm) + 1 > 100:
            print(line)
            line = "  "
        line += " " + nm
    if line.strip() != "":
        print(line)
    enc = 0
    for m in legal:
        enc = ((enc << 5) ^ (enc >> 26) ^ m) & 0xFFFFFFFF
    print("   move code mix %08X  first %06x last %06x" % (enc, legal[0], legal[-1]))


def run_perft():
    section("perft")
    cases = [
        ["start", START, 3 if SMALL else 4],
        ["kiwipete", KIWI, 2 if SMALL else 3],
        ["position 3", POS3, 3 if SMALL else 4],
        ["position 4", POS4, 2 if SMALL else 3],
        ["position 5", POS5, 2 if SMALL else 3],
    ]
    bd = Board()
    for c in cases:
        bd.set_fen(c[1])
        show_position(bd, c[0])
        for d in range(1, c[2] + 1):
            print("   perft(%d) = %d" % (d, perft(bd, d)))
        print("   divide(%d):" % (c[2] - 1))
        total = divide(bd, c[2] - 1)
        print("   divide total %d" % total)
        before = bd.to_fen()
        h = bd.hash
        st = [0, 0, 0, 0, 0, 0, 0]
        sd = 2 if SMALL else 3
        if c[0] == "start" and not SMALL:
            sd = 3
        perft_stats(bd, sd, st)
        print("   depth %d: nodes %d captures %d ep %d castles %d promotions %d checks %d mates %d" % (
            sd, st[0], st[1], st[2], st[3], st[4], st[5], st[6]))
        print("   restored: %s" % ("yes" if bd.to_fen() == before and bd.hash == h and len(bd.undo) == 0 else "NO"))


def run_hashes():
    section("hash consistency")
    bd = Board()
    for fen in [START, KIWI, POS3, POS4, POS5]:
        bd.set_fen(fen)
        acc = [0, 0, 0]
        hash_walk(bd, 2, acc)
        print("   %-50s nodes %5d mismatches %d mix %08x" % (fen[:50], acc[0], acc[1], acc[2]))
    # transposition: the same position by two move orders has the same hash
    bd.set_fen(START)
    a = []
    for t in ["g1f3", "g8f6", "b1c3", "b8c6"]:
        a.append(t)
        for m in bd.legal_moves():
            if uci(m) == t:
                bd.make(m)
                break
    h1 = bd.hash
    bd.set_fen(START)
    for t in ["b1c3", "b8c6", "g1f3", "g8f6"]:
        for m in bd.legal_moves():
            if uci(m) == t:
                bd.make(m)
                break
    print("   transposition %s: %08x %08x %s" % (" ".join(a), h1, bd.hash, "same" if h1 == bd.hash else "DIFFERENT"))
    keys = [ZP[p][s] for p in [1, 2, 9, 14] for s in [21, 55, 98]]
    print("   keys " + " ".join(["%08x" % k for k in keys]))
    print("   ZC " + " ".join(["%x" % (k & 0xFFFF) for k in ZC]))
    bits = 0
    for row in ZP:
        for k in row:
            bits += bin(k).count("1")
    print("   total set bits in piece keys %d, side key %08x, ep[5] %d" % (bits, ZSIDE, ZEP[5]))


def run_positions():
    section("positions and moves")
    bd = Board()
    fens = [
        ["start", START],
        ["kiwipete", KIWI],
        ["promotions", POS4],
        ["pinned knight", "4k3/8/8/8/4n3/8/8/4RK2 b - - 0 1"],
        ["en passant out of a pin", "8/8/8/K2pP2r/8/8/8/7k w - d6 0 2"],
        ["double check", "4k3/8/8/8/8/5n2/3r4/4K3 w - - 0 1"],
        ["two knights to d2", "4k3/8/8/8/8/1N3N2/8/4K3 w - - 0 1"],
        ["three queens", "7k/8/8/1Q3Q2/8/1Q6/8/K7 w - - 0 1"],
        ["rooks on a file", "R6k/8/8/8/8/8/8/R5K1 w - - 0 1"],
        ["stalemate", "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"],
        ["mated", "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1"],
    ]
    for f in fens:
        bd.set_fen(f[1])
        show_position(bd, f[0])
        print("   in check %s" % ("yes" if bd.in_check(bd.side) else "no"))
        legal = bd.legal_moves()
        if len(legal) == 0:
            print("   no moves: %s" % ("checkmate" if bd.in_check(bd.side) else "stalemate"))
        else:
            list_moves(bd)


OPERA = ("e4 e5 Nf3 d6 d4 Bg4 dxe5 Bxf3 Qxf3 dxe5 Bc4 Nf6 Qb3 Qe7 Nc3 c6 Bg5 b5 Nxb5 cxb5 Bxb5+ Nbd7 O-O-O Rd8 "
         "Rxd7 Rxd7 Rd1 Qe6 Bxd7+ Nxd7 Qb8+ Nxb8 Rd8#")

PROMO_GAME = "e4 d5 exd5 c6 dxc6 Nf6 cxb7 Nbd7 bxa8=Q Qc7 Qxa7 e5 Bb5 Bc5 Qa4 O-O Nf3 e4 Ng1 Rb8"


def play_line(name, text):
    section("replay: " + name)
    bd = Board()
    bd.set_fen(START)
    words = text.split()
    for i in range(len(words)):
        m = find_san(bd, words[i])
        if m == 0:
            print("   cannot play %s" % words[i])
            return
        mover = "white" if bd.side == WHITE else "black"
        bd.make(m)
        print("   %2d. %-6s %-5s %-6s %s  hash %08x eval %5d" % (
            i // 2 + 1, words[i], uci(m), mover, bd.to_fen(), bd.hash, evaluate(bd)))
    legal = bd.legal_moves()
    if len(legal) == 0:
        print("   end: %s" % ("checkmate" if bd.in_check(bd.side) else "stalemate"))
    else:
        print("   end: %d moves for %s" % (len(legal), "white" if bd.side == WHITE else "black"))
    for ln in bd.show():
        print("   " + ln)
    n = len(bd.undo)
    while len(bd.undo) > 0:
        bd.unmake()
    print("   unmade %d plies: %s" % (n, "start again" if bd.to_fen() == START else "WRONG " + bd.to_fen()))


def run_search():
    section("search")
    bd = Board()
    tests = [
        ["back rank mate", "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", 3],
        ["scholar", "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", 3],
        ["legal mate", "r2qkb1r/pp2nppp/3p4/2pNN1B1/2BnP3/3P4/PPP2PPP/R2bK2R w KQkq - 1 1", 3 if SMALL else 4],
        ["fork", "r3k3/8/8/8/8/8/8/4K1N1 w q - 0 1", 3],
        ["pawn ending", "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1", 4 if SMALL else 6],
        ["kiwipete", KIWI, 2 if SMALL else 3],
        ["start", START, 2 if SMALL else 3],
    ]
    for t in tests:
        bd.set_fen(t[1])
        print("-- %s (%s)" % (t[0], bd.to_fen()))
        s = Searcher(bd)
        r = s.think(t[2], True)
        legal = bd.legal_moves()
        print("   best %s (%s) score %d, tt entries %d, history %d" % (
            san(bd, r[0], legal) if r[0] else "-", uci(r[0]) if r[0] else "-", r[1], len(s.tt), len(s.hist)))


def self_play(start_fen, plies, depth):
    bd = Board()
    bd.set_fen(start_fen)
    sans = []
    first_black = bd.side == BLACK
    first_full = bd.full
    result = "*"
    for ply in range(plies):
        legal = bd.legal_moves()
        if len(legal) == 0:
            if bd.in_check(bd.side):
                result = "0-1" if bd.side == WHITE else "1-0"
            else:
                result = "1/2-1/2"
            break
        s = Searcher(bd)
        r = s.think(depth, False)
        m = r[0]
        if m == 0 or m not in legal:
            m = legal[0]
        name = san(bd, m, legal)
        print("   ply %2d %-7s score %6d nodes %6d q %6d  %s" % (ply + 1, name, r[1], s.nodes, s.qnodes, uci(m)))
        sans.append(name)
        bd.make(m)
    if result == "*" and len(bd.legal_moves()) == 0:
        if bd.in_check(bd.side):
            result = "0-1" if bd.side == WHITE else "1-0"
        else:
            result = "1/2-1/2"
    parts = []
    num = first_full
    i = 0
    if first_black and len(sans) > 0:
        parts.append(str(num) + "... " + sans[0])
        num += 1
        i = 1
    while i < len(sans):
        chunk = str(num) + ". " + sans[i]
        if i + 1 < len(sans):
            chunk += " " + sans[i + 1]
        parts.append(chunk)
        num += 1
        i += 2
    print('[Event "zen vs zen"]')
    print('[FEN "%s"]' % start_fen)
    print('[Result "%s"]' % result)
    line = ""
    for p in parts + [result]:
        if len(line) + len(p) + 1 > 79:
            print(line)
            line = ""
        line = p if line == "" else line + " " + p
    if line:
        print(line)
    print("final fen %s" % bd.to_fen())


def run_self_play():
    section("self play")
    self_play(START, 8 if SMALL else 14, 2 if SMALL else 3)
    print("")
    self_play("6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1", 6 if SMALL else 10, 2 if SMALL else 3)
    print("")
    self_play("8/P6k/8/8/8/8/6pK/8 w - - 0 1", 6 if SMALL else 10, 2 if SMALL else 3)


def bit_index(v):
    n = -1
    while v:
        v >>= 1
        n += 1
    return n


def run_sort_and_bits():
    section("ordering and bits")
    bd = Board()
    bd.set_fen(KIWI)
    legal = bd.legal_moves()
    by_piece = sorted(legal, key=lambda m: bd.sq[m_from(m)] & 7)
    print("   stable by piece: " + " ".join([uci(m) for m in by_piece]))
    by_dist = sorted(legal, key=lambda m: -abs(m_to(m) - m_from(m)))
    print("   stable by distance: " + " ".join([uci(m) for m in by_dist]))
    hist = {}
    for m in legal:
        k = PIECE_CHARS[bd.sq[m_from(m)]]
        hist[k] = hist.get(k, 0) + 1
    print("   per piece: " + ", ".join(["%s=%d" % (k, hist[k]) for k in sorted(hist.keys())]))
    masks = [0, 0]
    for m in legal:
        i = SQ64[m_to(m)]
        masks[i >> 5] |= 1 << (i & 31)
    print("   target mask %08x:%08x popcount %d" % (masks[1], masks[0], bin(masks[0]).count("1") + bin(masks[1]).count("1")))
    low = masks[0] & -masks[0]
    print("   lowest bit %x index %d, hi >> 7 = %06x, ~lo & 0xFFFF = %04x, -lo = %d" % (
        low, bit_index(low), masks[1] >> 7, ~masks[0] & 0xFFFF, -masks[0]))
    att = [[0, 0], [0, 0]]
    for side in [WHITE, BLACK]:
        for s in SQ120:
            if bd.attacked(s, side):
                i = SQ64[s]
                att[side][i >> 5] |= 1 << (i & 31)
    print("   attacked by white %08x:%08x by black %08x:%08x both %08x:%08x" % (
        att[0][1], att[0][0], att[1][1], att[1][0], att[0][1] & att[1][1], att[0][0] & att[1][0]))
    for rank in range(7, -1, -1):
        row = ""
        for f in range(8):
            i = rank * 8 + f
            w = (att[0][i >> 5] >> (i & 31)) & 1
            k = (att[1][i >> 5] >> (i & 31)) & 1
            row += "x" if w and k else ("w" if w else ("b" if k else "."))
        print("   %d %s" % (rank + 1, row))


run_positions()
run_perft()
run_hashes()
run_sort_and_bits()
play_line("opera game", OPERA)
play_line("promotion", PROMO_GAME)
run_search()
run_self_play()
print("")
print("done")
