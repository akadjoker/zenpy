# Helper for 101_kwargs_two_classes.py: a class from an imported module whose
# method shares its name with a method of the importing script, with other
# parameters.
class ZzA:
    def line(self, x0, y0, color=0, width=1, z=50):
        return [x0, y0, color, width, z]
