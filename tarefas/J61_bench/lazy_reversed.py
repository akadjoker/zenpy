# J66: `for x in reversed(xs)`, a list and a range: nothing in the loop hides the cost of the step
xs = list(range(1000))
total = 0
for turn in range(400):
    for x in reversed(xs):
        total += x
    for i in reversed(range(500)):
        total -= i
print(total)
