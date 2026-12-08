# expect: read its lines with f.readlines()
with open("/dev/null") as f:
    for line in f:
        print(line)
