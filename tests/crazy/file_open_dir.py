try:
    f = open("/tmp")
    f.read()
    print("read dir?")
except OSError:
    print("dir")
