# names declared inside an f-string expression outlive the expression's text
def comprehension(xs):
    return f"{[x * x for x in xs]}|{sum([y for y in xs])}"


def walrus(n):
    s = f"{(doubled := n * 2)}"
    return s + f"-{doubled}" + str(doubled)


def many():
    a = f"{[alpha for alpha in range(3)]}"
    b = f"{[beta + gamma for beta in range(2) for gamma in range(2)]}"
    delta = 5
    return a + b + str(delta)


for round in range(3):
    assert comprehension([1, 2, 3]) == "[1, 4, 9]|6"
    assert walrus(4) == "8-88"
    assert many() == "[0, 1, 2][0, 1, 1, 2]5"
assert f"{[i for i in range(4)]}" == "[0, 1, 2, 3]"
print("ok")
