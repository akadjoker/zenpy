# function calls and recursion
def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)

def add3(a, b, c):
    return a + b + c

def ack(m, n):
    if m == 0:
        return n + 1
    if n == 0:
        return ack(m - 1, 1)
    return ack(m - 1, ack(m, n - 1))

def run():
    f = fib(32)
    s = 0
    for i in range(5000000):
        s = add3(s, i, 1) % 1000003
    a = 0
    for i in range(100):
        a += ack(2, 200)
    print(f, s, a)

run()
