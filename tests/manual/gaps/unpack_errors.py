for bad in ([1, 2, 3], [1]):
    try:
        a, b = bad
        print(a, b)
    except ValueError:
        print("ValueError")
