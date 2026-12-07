# expect: AttributeError: 'P.shoot' is a method; zenpy instance attributes cannot hide methods
class Base:
    def shoot(self):
        return 1

class P(Base):
    shoot = 1
