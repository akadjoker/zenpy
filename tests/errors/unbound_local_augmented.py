# expect: UnboundLocalError: cannot access local variable 'n'
n = 0


def bump():
    n += 1


bump()
