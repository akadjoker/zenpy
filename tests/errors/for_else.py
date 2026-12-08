# expect: 'else' after a loop is not supported
for x in [1, 2]:
    if x == 3:
        break
else:
    print("none")
