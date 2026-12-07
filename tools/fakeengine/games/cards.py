# Trick-taking card tournament: four players with different habits, hand evaluation, a ledger and a text save format.
import math
import random

SUITS = "CDHS"
RANKS = "23456789TJQKA"
SUIT_NAMES = {"C": "clubs", "D": "diamonds", "H": "hearts", "S": "spades"}
RANK_VALUE = {rank: i + 2 for i, rank in enumerate(RANKS)}
NAMES = ["Ada Lovelace", "grace hopper", "ALAN TURING", "Edsger-W. Dijkstra"]
PHRASES = {
    "win": "{name} takes the trick with the {card}",
    "lead": "{name} leads {card}",
    "round": "Round {n:03d}: {summary}",
}


class Card:
    def __init__(self, rank, suit):
        self.rank = rank
        self.suit = suit
        self.value = RANK_VALUE[rank]
        self.code = rank + suit

    def __str__(self):
        return {"T": "10", "J": "Jack", "Q": "Queen", "K": "King", "A": "Ace"}.get(self.rank, self.rank) + " of " + SUIT_NAMES[self.suit]

    def __repr__(self):
        return self.code

    def __lt__(self, other):
        return (SUITS.index(self.suit), self.value) < (SUITS.index(other.suit), other.value)

    def __eq__(self, other):
        return isinstance(other, Card) and self.code == other.code

    def __hash__(self):
        return SUITS.index(self.suit) * 13 + self.value


class Deck:
    def __init__(self, rng):
        self.cards = [Card(r, s) for s in SUITS for r in RANKS]
        rng.shuffle(self.cards)

    def deal(self, hands, size):
        for i in range(size):
            for hand in hands:
                hand.append(self.cards.pop())

    def __len__(self):
        return len(self.cards)


def hand_text(hand):
    by_suit = {}
    for card in sorted(hand, reverse=True):
        by_suit.setdefault(card.suit, []).append(card.rank)
    return " ".join(s + ":" + "".join(by_suit.get(s, [])).ljust(1, "-") for s in reversed(SUITS))


def poker_rank(cards):
    values = sorted([c.value for c in cards], reverse=True)
    counts = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    shape = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    flush = len({c.suit for c in cards}) == 1
    straight = len(counts) == 5 and values[0] - values[4] == 4
    if values == [14, 5, 4, 3, 2]:
        straight, values = True, [5, 4, 3, 2, 1]
    kinds = [n for _, n in shape]
    if straight and flush:
        return (8, values[0]), "straight flush"
    if kinds[0] == 4:
        return (7, shape[0][0]), "four of a kind"
    if kinds[:2] == [3, 2]:
        return (6, shape[0][0], shape[1][0]), "full house"
    if flush:
        return tuple([5] + values), "flush"
    if straight:
        return (4, values[0]), "straight"
    if kinds[0] == 3:
        return (3, shape[0][0]), "three of a kind"
    if kinds[:2] == [2, 2]:
        return (2, shape[0][0], shape[1][0], shape[2][0]), "two pair"
    if kinds[0] == 2:
        return tuple([1] + [v for v, _ in shape]), "pair"
    return tuple([0] + values), "high card"


class Player:
    style = "plain"

    def __init__(self, name, seat):
        self.name = name.replace("-", " ").title()
        self.initials = "".join(part[0] for part in self.name.split())
        self.seat = seat
        self.hand = []
        self.tricks = 0
        self.score = 0
        self.memory = {}

    def legal(self, lead):
        if lead is None:
            return list(self.hand)
        follow = [c for c in self.hand if c.suit == lead]
        return follow or list(self.hand)

    def choose(self, lead, table, trump, rng):
        return rng.choice(self.legal(lead))

    def see(self, card):
        self.memory[card.suit] = self.memory.get(card.suit, "") + card.rank


class Greedy(Player):
    style = "greedy"

    def choose(self, lead, table, trump, rng):
        return max(self.legal(lead), key=lambda c: (c.suit == trump, c.value, c.suit))


class Miser(Player):
    style = "miser"

    def choose(self, lead, table, trump, rng):
        options = self.legal(lead)
        winning = [c for c in options if beats(c, table, trump)]
        if winning:
            return min(winning, key=lambda c: (c.suit == trump, c.value))
        return min(options, key=lambda c: (c.suit == trump, c.value, c.suit))


class Counter(Player):
    style = "counter"

    def choose(self, lead, table, trump, rng):
        options = self.legal(lead)

        def danger(card):
            gone = self.memory.get(card.suit, "")
            higher = sum(1 for r in RANKS if RANK_VALUE[r] > card.value and r not in gone)
            return higher * 3 + (0 if card.suit == trump else 1)

        if table:
            winning = [c for c in options if beats(c, table, trump)]
            return min(winning or options, key=lambda c: (danger(c), c.value, c.suit))
        return min(options, key=lambda c: (danger(c), -c.value, c.suit))


def strength(card, lead, trump):
    if card.suit == trump:
        return 100 + card.value
    if card.suit == lead:
        return card.value
    return 0


def beats(card, table, trump):
    if not table:
        return True
    lead = table[0][1].suit
    return strength(card, lead, trump) > max(strength(c, lead, trump) for _, c in table)


def encode(state):
    rows = []
    for key in sorted(state):
        value = state[key]
        if isinstance(value, list):
            rows.append(f"{key}[]={','.join(str(v) for v in value)}")
        elif isinstance(value, int):
            rows.append(f"{key}#={value}")
        else:
            rows.append(f"{key}={value}")
    return ";".join(rows)


def decode(text):
    state = {}
    for row in text.split(";"):
        key, _, value = row.partition("=")
        if key.endswith("[]"):
            state[key[:-2]] = value.split(",") if value else []
        elif key.endswith("#"):
            state[key[:-1]] = int(value)
        else:
            state[key] = value
    return state


class Game(Node):
    hand_size = 13

    def _ready(self):
        self.rng = random.Random(2024)
        classes = [Player, Greedy, Miser, Counter]
        self.players = [cls(name, seat) for seat, (cls, name) in enumerate(zip(classes, NAMES))]
        self.round = 0
        self.log = []
        self.ledger = {}
        self.best_hand = ((0,), "", "")
        self.word_count = {}
        self.saves = 0
        self.start_round()

    def start_round(self):
        self.round += 1
        for p in self.players:
            p.hand = []
            p.tricks = 0
            p.memory = {}
        deck = Deck(self.rng)
        deck.deal([p.hand for p in self.players], self.hand_size)
        for p in self.players:
            p.hand.sort()
            five = self.rng.sample(p.hand, 5)
            rank, label = poker_rank(five)
            if rank > self.best_hand[0]:
                self.best_hand = (rank, label, p.initials + " " + " ".join(sorted(c.code for c in five)))
        self.trump = SUITS[(self.round + len(self.log)) % 4]
        self.leader = (self.round - 1) % 4
        self.table = []
        self.bids = {p.name: max(0, round(sum(1 for c in p.hand if c.value > 11) * 0.8 +
                                          sum(1 for c in p.hand if c.suit == self.trump) / 4)) for p in self.players}

    def say(self, key, **values):
        text = PHRASES[key].format(**values)
        self.log.append(text)
        if len(self.log) > 20:
            self.log.pop(0)
        for word in text.lower().replace(":", " ").split():
            if word.isalpha():
                self.word_count[word] = self.word_count.get(word, 0) + 1

    def turn(self):
        seat = (self.leader + len(self.table)) % 4
        player = self.players[seat]
        lead = self.table[0][1].suit if self.table else None
        card = player.choose(lead, self.table, self.trump, self.rng)
        player.hand.remove(card)
        if not self.table:
            self.say("lead", name=player.name, card=card)
        self.table.append((seat, card))
        for p in self.players:
            p.see(card)

    def finish_trick(self):
        lead = self.table[0][1].suit
        seat, card = max(self.table, key=lambda entry: strength(entry[1], lead, self.trump))
        self.players[seat].tricks += 1
        self.say("win", name=self.players[seat].initials, card=card)
        self.leader = seat
        self.table = []

    def finish_round(self):
        parts = []
        for p in self.players:
            bid = self.bids[p.name]
            gained = 10 + bid * 3 if p.tricks == bid else -2 * abs(p.tricks - bid)
            p.score += gained
            history = self.ledger.setdefault(p.name, [])
            history.append(gained)
            if len(history) > 30:
                self.ledger[p.name] = history[-30:]
            parts.append(f"{p.initials}:{p.tricks}/{bid}{gained:+d}")
        self.say("round", n=self.round, summary=" ".join(parts))
        if self.round % 7 == 0:
            self.save_and_load()

    def save_and_load(self):
        state = {"round": self.round, "trump": self.trump, "names": [p.name for p in self.players],
                 "scores": [p.score for p in self.players], "styles": [p.style for p in self.players],
                 "leader": self.leader}
        text = encode(state)
        loaded = decode(text)
        assert [int(s) for s in loaded["scores"]] == state["scores"]
        assert loaded["names"] == state["names"] and loaded["round"] == self.round
        self.saved = text
        self.checksum = sum(ord(ch) * (i % 7 + 1) for i, ch in enumerate(text)) % 65521
        self.saves += 1

    def standings(self):
        order = sorted(self.players, key=lambda p: (-p.score, p.name))
        lines = ["pos name                 style    score  form"]
        for pos, p in enumerate(order, 1):
            form = "".join("+" if g > 0 else "-" if g < 0 else "." for g in self.ledger.get(p.name, [])[-10:])
            lines.append(f"{pos:>3} {p.name:<20} {p.style:<8}{p.score:>6}  {form:^10}|")
        common = sorted(self.word_count.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
        lines.append(", ".join("%s=%d" % kv for kv in common))
        lines.append("best: %s (%s)" % (self.best_hand[1].capitalize(), self.best_hand[2]))
        return lines

    def _process(self, delta):
        if keyboard_check_pressed(KEY_R):
            self.start_round()
        if len(self.table) < 4 and self.players[(self.leader + len(self.table)) % 4].hand:
            self.turn()
        elif self.table:
            self.finish_trick()
        else:
            self.finish_round()
            self.start_round()
        if frame_count() % 10 == 0:
            self.view = self.standings()
            self.hands = [f"{p.initials} {hand_text(p.hand)}" for p in self.players]
            for i, line in enumerate(self.view + self.hands + self.log[-4:]):
                hud_text(10, 10 + 14 * i, line.rstrip())
        hud_text(10, 700, f"round {self.round} trump {SUIT_NAMES[self.trump].upper():>8} {len(self.table)}/4")
