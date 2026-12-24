try:
    try:
        1 / 0
    except ZeroDivisionError as e:
        raise ValueError("x") from e
except ValueError as v:
    print(v.__cause__.__class__.__name__ if v.__cause__ else None)
