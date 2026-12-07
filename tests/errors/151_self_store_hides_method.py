# expect: AttributeError: 'P.shoot' is a method; zenpy instance attributes cannot hide methods
class P:
    def shoot(self):
        return 1
    def arm(self, f):
        self.shoot = f
