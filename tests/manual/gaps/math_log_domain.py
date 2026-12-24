import math
for v in (0, -1):
    try:
        print(math.log(v))
    except ValueError:
        print("ValueError")
