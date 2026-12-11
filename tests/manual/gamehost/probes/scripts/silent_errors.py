# Bug 176. Expected output (strict mode, bug 134 closed):
#   missing key: KeyError
#   unset field: AttributeError
#   field set later: AttributeError
#   after later(): 5
class Probe(Node):
    def _ready(self):
        self.table = {"a": 1}

    def later(self):
        self.score = 5

    def _process(self, delta):
        try:
            v = self.table["zz"]
            print("missing key: no error, got", v)
        except KeyError:
            print("missing key: KeyError")
        try:
            v = self.not_there
            print("unset field: no error, got", v)
        except AttributeError:
            print("unset field: AttributeError")
        try:
            v = self.score
            print("field set later: no error, got", v)
        except AttributeError:
            print("field set later: AttributeError")
        self.later()
        print("after later():", self.score)
        self.get_tree().quit()
