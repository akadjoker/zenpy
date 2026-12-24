class E(Exception):
    def __str__(self): return "custom"
try:
    raise E("x")
except E as e:
    print(e, f"{e}", str(e))
