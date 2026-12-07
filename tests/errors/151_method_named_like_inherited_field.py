# expect: AttributeError: 'Fast.speed' is a method; zenpy instance attributes cannot hide methods
class Base:
    speed = 1

class Fast(Base):
    def speed(self):
        return 9
