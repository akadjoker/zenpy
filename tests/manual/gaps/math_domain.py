import math
for f in (lambda: math.sqrt(-1), lambda: math.log(0), lambda: math.log(-1), lambda: math.acos(2)):
    try:
        print(f())
    except ValueError:
        print("ValueError")
