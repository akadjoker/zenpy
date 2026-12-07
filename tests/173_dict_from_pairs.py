# dict(items): any sequence of two is a pair; a wrong length is a ValueError, an item that is no sequence a TypeError.
def error(items):
    try:
        dict(items)
    except ValueError as e:
        return "V " + str(e)
    except TypeError as e:
        return "T " + str(e)
    return "no error"

assert dict([[1, 2], (3, 4)]) == {1: 2, 3: 4}
assert dict(["ab", "cd"]) == {"a": "b", "c": "d"}
assert dict([range(2)]) == {0: 1}
assert dict([{"k": 1, "v": 2}]) == {"k": "v"}
assert dict(zip("ab", [1, 2])) == {"a": 1, "b": 2}
assert dict([[1, 2]], z=3) == {1: 2, "z": 3}

class Pair:
    def __init__(self, k, v):
        self.items = [k, v]
    def __iter__(self):
        return iter(self.items)

assert dict([Pair(5, 6)]) == {5: 6}

assert error(zip([1, 2, 3])) == "V dictionary update sequence element #0 has length 1; 2 is required"
assert error([[1, 2], [1, 2, 3]]) == "V dictionary update sequence element #1 has length 3; 2 is required"
assert error(["abc"]) == "V dictionary update sequence element #0 has length 3; 2 is required"
assert error([[]]) == "V dictionary update sequence element #0 has length 0; 2 is required"
assert error([1, 2]) == "T cannot convert dictionary update sequence element #0 to a sequence"
assert error([[1, 2], None]) == "T cannot convert dictionary update sequence element #1 to a sequence"
print("ok")
