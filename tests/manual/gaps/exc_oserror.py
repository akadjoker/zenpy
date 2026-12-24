try:
    open("/nonexist/x")
except FileNotFoundError as e:
    print("FNF")
