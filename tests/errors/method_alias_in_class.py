# expect: a class variable cannot hold a method
class Shape:
    def area(self):
        return 3
    surface = area
