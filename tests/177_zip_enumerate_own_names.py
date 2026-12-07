# a name of one's own is not the builtin
def zip(a, b):
    return [(a, b)]

def shadowed():
    for a, b in zip(1, 2):
        pass
    assert (a, b) == (1, 2)
    enumerate = lambda s: [("mine", s)]
    for k, v in enumerate(3):
        pass
    assert (k, v) == ("mine", 3)

shadowed()
print("ok")
