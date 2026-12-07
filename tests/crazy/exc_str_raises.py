class E(Exception):
    def __str__(self):
        raise KeyError("in str")
try:
    raise E()
except E as e:
    try:
        print(str(e))
    except KeyError:
        print("KeyError")
