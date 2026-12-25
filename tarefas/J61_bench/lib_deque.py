# J61: a queue, a window of fixed length, rotate and index
from collections import deque

q = deque(range(100))
total = 0
for i in range(120000):
    q.append(i)
    total += q.popleft()
last = deque(maxlen=50)
for i in range(60000):
    last.append(i)
    total += last[0] + len(last)
for i in range(3000):
    last.rotate(3)
    last.appendleft(last.pop())
    total += last.index(last[20]) + sum(last)
print(total)
