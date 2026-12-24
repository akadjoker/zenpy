# J61: sort of ints, floats, texts, with a key
seed = 12345
nums = []
for i in range(20000):
    seed = (seed * 1103515245 + 12345) % 2147483648
    nums.append(seed)
total = 0
for _ in range(4):
    a = sorted(nums)
    b = sorted([n / 3 for n in nums])
    c = sorted([str(n) for n in nums])
    d = sorted(nums, key=lambda n: n % 1000)
    total += a[100] + int(b[200]) + len(c[300]) + d[-1]
print(total)
