try:
    print([1][::0])
except ValueError:
    print("ValueError")
