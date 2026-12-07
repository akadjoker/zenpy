# The .out is zen's: past 64 bits it raises where CPython has big ints (and no unicode digits, json 1e400).
import json
for s in ["1" + "0" * 70, "1" + "0" * 70 + ".0", "12345678901234567890", "-9223372036854775808", "9223372036854775807", "9223372036854775808", "0." + "0" * 80 + "1", "1e400", "-0", "-0.0", "1E5", "[1, 2.5, -3e-2]"]:
    try:
        print(json.loads(s))
    except (ValueError, OverflowError) as e:
        print("err", type(e).__name__)
