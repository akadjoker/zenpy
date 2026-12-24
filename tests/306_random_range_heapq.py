# J62 C: random.sample, choice and choices over a range; heapq.nlargest and nsmallest.
import heapq
import random

random.seed(7)
print(random.sample(range(10), 3), random.choice(range(3)), random.choices(range(100, 200, 10), k=4))
print(random.sample(range(0, 1000000, 7), 5))
print(random.sample("abcdef", 2), random.choice([4, 5, 6]))


class Deck:
    def __init__(self):
        self.cards = ["a", "b", "c", "d"]

    def __len__(self):
        return len(self.cards)

    def __getitem__(self, i):
        return self.cards[i]


print(random.choice(Deck()))


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: random.sample({1, 2, 3}, 2)))
print(message(lambda: random.sample(range(3), 4)))
print(message(lambda: random.choice(range(0))))

xs = [5, 1, 8, 3, 9, 2]
print(heapq.nlargest(3, xs), heapq.nsmallest(2, xs))
print(heapq.nlargest(2, ["aaa", "b", "cc"], key=len), heapq.nsmallest(1, ["aaa", "b", "cc"], len))
print(heapq.nlargest(0, xs), heapq.nsmallest(10, xs), heapq.nlargest(-1, xs))
print(heapq.nsmallest(3, (n * n % 11 for n in range(8))))
people = [{"n": "ana", "age": 40}, {"n": "rui", "age": 20}, {"n": "eva", "age": 40}]
print([p["n"] for p in heapq.nlargest(2, people, key=lambda p: p["age"])])
print(xs)
