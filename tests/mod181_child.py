from mod181_base import Node

class Tank(Node):
    armor = 5

    def hit(self):
        self.armor -= 1
        self.a += 100
        return self.armor
