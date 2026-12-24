# expect: read its lines with f.readlines()
import os
with open("/dev/null" if os.path.exists("/dev/null") else "NUL") as f:
    for line in f:
        print(line)
