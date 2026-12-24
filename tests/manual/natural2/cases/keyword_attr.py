import json
class R:
    def __init__(self): self.pattern = "a"
r = R()
print(r.match("a") if False else 1)
