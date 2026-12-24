class E(Exception):
    def __init__(self, code):
        super().__init__("code " + str(code))
        self.code = code
try:
    raise E(3)
except Exception as e:
    print(e, e.code, type(e).__name__, isinstance(e, E))
