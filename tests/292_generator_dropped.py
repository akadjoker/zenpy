# A generator that nothing holds any more is closed: its finally runs, and the __exit__ of a with it waits in.
import gc

log = []


def flush(title):
    print(title, log)
    log.clear()


def numbers(name, n=5):
    try:
        for i in range(n):
            yield i
    finally:
        log.append("end " + name)


class Room:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        log.append("left " + self.name + " " + (kind.__name__ if kind else "-"))

    def visitors(self, n):
        with self:
            for i in range(n):
                yield i


for i in numbers("break"):
    if i == 2:
        break
flush("break")

for i in Room("hall").visitors(9):
    if i == 1:
        break
flush("with")


def first_over(limit):
    for i in numbers("return"):
        if i > limit:
            return i
    return None


print(first_over(1))
flush("return")


def returns_nothing():
    for i in numbers("bare"):
        for j in numbers("inner"):
            if j == 1:
                return


returns_nothing()
flush("two loops")


def in_try():
    for i in numbers("in try"):
        try:
            if i == 1:
                return i * 10
        finally:
            log.append("body " + str(i))


print(in_try())
flush("return in a try")

for i in numbers("whole", 2):
    pass
flush("to the end")

for i in numbers("else", 2):
    if i == 7:
        break
else:
    log.append("else")
flush("else")

# held by a name: the loop does not close it
kept = numbers("kept")
for i in kept:
    if i == 1:
        break
flush("kept")
print(next(kept), next(kept))
kept.close()
flush("closed")

# the last name goes
lost = numbers("lost")
next(lost)
del lost
gc.collect()
flush("del")

# never started: nothing to close
idle = numbers("idle")
del idle
gc.collect()
flush("not started")


def with_except():
    try:
        yield 1
        yield 2
    except GeneratorExit:
        log.append("exit seen")
        raise


for x in with_except():
    break
flush("except")


def nested():
    try:
        yield from numbers("sub")
    finally:
        log.append("end outer")


for x in nested():
    break
flush("yield from")


def fails():
    for i in numbers("raise"):
        if i == 1:
            raise ValueError("stop")


try:
    fails()
except ValueError as e:
    log.append(str(e))
gc.collect()
print("raise", sorted(log))
log.clear()

# many dropped by a loop that allocates
count = 0


def counted():
    global count
    try:
        yield 1
    finally:
        count += 1


for i in range(2000):
    next(counted())
gc.collect()
print("many", count > 1990) # the last may still be in a register


def last():
    try:
        yield 1
    finally:
        print("closed at the end")


at_end = last()
next(at_end)
print("done")
