g = 0
def f():
    global g
    g += 1
    def h():
        global g
        g += 10
    h()
f()
print(g)
