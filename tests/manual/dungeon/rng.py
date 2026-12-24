"""A small deterministic random generator that stays inside 64 bits."""


class Rng:
    MODULUS = 2147483647
    MULTIPLIER = 48271

    def __init__(self, seed=1):
        self.state = seed % self.MODULUS or 1
        self.calls = 0

    def next_int(self):
        self.state = (self.state * self.MULTIPLIER) % self.MODULUS
        self.calls += 1
        return self.state

    def randint(self, low, high):
        return low + self.next_int() % (high - low + 1)

    def chance(self, percent):
        return self.randint(1, 100) <= percent

    def choice(self, items):
        if not items:
            raise IndexError("choice from an empty sequence")
        return items[self.randint(0, len(items) - 1)]

    def shuffle(self, items):
        for i in range(len(items) - 1, 0, -1):
            j = self.randint(0, i)
            items[i], items[j] = items[j], items[i]

    def weighted(self, table):
        total = sum(weight for _, weight in table)
        roll = self.randint(1, total)
        for value, weight in table:
            roll -= weight
            if roll <= 0:
                return value
        return None
