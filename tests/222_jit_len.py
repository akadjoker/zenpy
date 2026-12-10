# len() in compiled loops: a list and a string in machine code, a dict / a set / a tuple through the helper,
# and one register that holds each kind in turn (ASCII strings only: zen counts bytes)


def strings(n):
    total = 0
    for i in range(n):
        s = "item" + str(i % 100)
        total += len(s)
    return total


def empty_and_long(n):
    t = 0
    for i in range(n):
        s = "" if i % 3 == 0 else "x" * (i % 50)
        t += len(s)
    return t


def mixed(n):
    things = ["abc", [1, 2, 3, 4], {"a": 1, "b": 2}, {1, 2, 3, 4, 5}, (1, 2), "", [], "hello world"]
    t = 0
    for i in range(n):
        t += len(things[i % len(things)]) * (i % 7)
    return t


def lists(n):
    xs = []
    t = 0
    for i in range(n):
        xs.append(i)
        t += len(xs)
    return t


def to_str(n):
    t = 0
    for i in range(n):
        v = i if i % 4 else -i
        t += len(str(v)) + len(str(v * 0.5))
    return t


print(strings(3000))
print(empty_and_long(3000))
print(mixed(3000))
print(lists(3000))
print(to_str(3000))
