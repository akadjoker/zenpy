# expect: 'else' after a loop is not supported
n = 0
while n < 2:
    n += 1
else:
    print(n)
