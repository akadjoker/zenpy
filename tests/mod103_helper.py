SCALE = 1
names = []
hits = 0

def scale():
    return SCALE

def count_names():
    return len(names)

def bump():
    global hits
    hits += 1
    return hits

def greet():
    return "hello"
