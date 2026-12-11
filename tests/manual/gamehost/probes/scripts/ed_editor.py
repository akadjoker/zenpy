import ed_shared


class Key:
    def __init__(self, v):
        self.v = v

    def __hash__(self):
        return hash(self.v)

    def __eq__(self, o):
        return isinstance(o, Key) and self.v == o.v


class Editor:
    def __init__(self):
        self.held = -1
        self.held2 = -1
        self.cls = None
        print("[3e] editor imported ed_shared (its top level reloaded the game's ed_tool.py):", ed_shared.ok)

    def call(self, label, i, m):
        try:
            print(label, game_held(i), game_call(i, m))
        except Exception as e:
            print(label, game_held(i), "raises", type(e).__name__, e)

    def tick(self, f):
        if f == 0:
            self.call("[3e] the game's Tool:", game_hold("Tool"), "which")
        elif f == 1:
            self.cls = editor_class("scripts/ed_pad.py:Pad")
            print("[3b] the editor loaded ed_pad.py too: Pad.VERSION", self.cls.VERSION)
            self.held = game_hold("Pad")
            self.call("[3c] the editor holds the game's Pad:", self.held, "version")
        elif f == 2:
            d = {Key(1): "one", Key(2): "two"}
            mid = [1, 2, 3]
            ok = game_reload("scripts/ed_pad.py", "scripts/ed_pad_v2.py")
            collect()
            print("[3a] game_reload from inside Editor.tick:", ok, "; the editor's own values after it:", mid, d[Key(2)], Key(1) in d)
            print("[3b] the editor's Pad after the game's reload: VERSION", self.cls.VERSION,
                  "; editor_class again:", editor_class("scripts/ed_pad.py:Pad").VERSION)
            self.call("[3c] the held Pad after the reload:", self.held, "version")
        elif f == 3:
            self.held2 = game_hold("Pad")
            self.call("[3c] the game's Pad now:", self.held2, "version")
        elif f == 6:
            # after the scene change at frame 4: with --vm-per-scene the game VM that made them is gone
            self.call("[3c] after the scene change, held 1:", self.held, "version")
            self.call("[3c] after the scene change, held 2:", self.held2, "version")
            h3 = game_hold("Pad")
            self.call("[3c] the new scene's Pad:", h3, "version")
            ok = game_reload("scripts/ed_pad.py", "scripts/ed_pad.py")
            collect()
            self.call("[3c] reloaded back to v1 in the game VM of now:", h3, "version")
            print("[3b] the editor's Pad still: VERSION", self.cls.VERSION)
