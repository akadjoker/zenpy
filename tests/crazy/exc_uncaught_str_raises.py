# expect: E|KeyError|Exception
class E(Exception):
    def __str__(self):
        raise KeyError("in str")
raise E()
