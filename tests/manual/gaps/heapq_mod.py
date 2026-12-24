import heapq
h = [3, 1, 2]; heapq.heapify(h)
print(heapq.heappop(h), heapq.nsmallest(1, h), heapq.nlargest(1, h))
