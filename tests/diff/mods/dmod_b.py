import dmod_a

def twice(x):
    return dmod_a.scaled(x) * 2

state = {"n": 0}

def bump():
    state["n"] += 1
    return state["n"]
