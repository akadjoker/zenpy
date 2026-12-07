s = "abcdefghij"
print(s[::-1], s[8:2:-2], s[-3:-1], s[5:2], s[100:200], s[::3], s[-100:3])
try:
    print(s[::0])
except ValueError:
    print("ValueError")
