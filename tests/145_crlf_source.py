# This file has CRLF line ends: a script written on Windows compiles and runs the same.
class Player:
    speed = 3

    def __init__(self, name):
        self.name = name

    def label(self):
        if self.speed > 2:
            return self.name + " fast"
        return self.name + " slow"

text = """first
second"""
total = 1 + \
    2
for i in range(2):
    print(i, total)
print(Player("a").label(), len(text), text.split("\n"))
