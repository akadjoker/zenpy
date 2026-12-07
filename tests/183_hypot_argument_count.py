# math.hypot takes two arguments; any other count used to compute from whatever the registers held.
import math

def three():
    try:
        math.hypot(3, 4, 12)
    except TypeError:
        return "TypeError"
    return "value"

def one():
    try:
        math.hypot(-3)
    except TypeError:
        return "TypeError"
    return "value"

def none():
    try:
        math.hypot()
    except TypeError:
        return "TypeError"
    return "value"

assert math.hypot(3, 4) == 5.0
print(three(), one(), none())
assert [three(), one(), none()] == ["TypeError", "TypeError", "TypeError"]
