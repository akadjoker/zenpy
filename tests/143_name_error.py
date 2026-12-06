# A name that was never defined is a NameError, wherever a game script reads it.
def check(call, expected_name):
    try:
        call()
        print("no error")
    except NameError as e:
        print("NameError", str(e) == "name '" + expected_name + "' is not defined")

class Enemy:
    speed = 2.0

    def __init__(self):
        self.hp = 10

    def hurt(self, amount):
        self.hp -= amount * damge_scale
        return self.hp

    def move(self, dt):
        return self.speed * dt + offset_x

    def spawn(self):
        return make_bullet(self.hp)

def total():
    return score + 1

def bump():
    counter += 1

e = Enemy()
check(lambda: e.hurt(1), "damge_scale")
check(lambda: e.move(0.5), "offset_x")
check(lambda: e.spawn(), "make_bullet")
check(total, "score")
check(lambda: undefined_thing, "undefined_thing")
check(lambda: undefined_fn(1, 2), "undefined_fn")
check(lambda: [undefined_in_list for i in range(2)], "undefined_in_list")
check(lambda: str(undefined_arg), "undefined_arg")

try:
    print(typo_name)
except NameError as err:
    print("caught", err)

try:
    for i in range(3):
        print(i, never_defined)
except NameError as err:
    print("caught in loop after", i)

nothing = None
zero = 0
text = ""
print(nothing, zero, text == "")

def reads_later():
    return defined_below

defined_below = 5
print(reads_later())

def late_global():
    global made_here
    made_here = 1

check(lambda: made_here, "made_here")
late_global()
print(made_here)

if False:
    maybe = 1
check(lambda: maybe, "maybe")
print(e.hp)
