# loops and arithmetic
def run():
    acc = 0
    x = 0.0
    for i in range(1, 20000001):
        acc = (acc + i * 7 + (i // 3) % 11) % 1000003
        if i % 2 == 0:
            x += 0.5
        else:
            x -= 0.25
    print(acc, int(x))

run()
