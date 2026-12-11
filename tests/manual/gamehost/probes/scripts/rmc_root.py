class Root(Node3D):
    def _process(self, delta):
        f = self.get_tree().frame()
        pad = self.get_node("Pad")
        if f == 2:
            print("[1a] next frame, the node's instance: VERSION", type(pad).VERSION, "hits", pad.hits, "notes", pad.notes)
        elif f == 3:
            # 1b: A._process -> paddle.on_hit() (v2) -> Notifier.notify() -> reload to v3
            print("[1b] Root calls pad.on_hit(); pad VERSION", type(pad).VERSION)
            r = pad.on_hit()
            print("[1b] Root got", r, "; the old reference pad: VERSION", type(pad).VERSION)
            try:
                print("[1b] old pad.on_hit() ->", pad.on_hit())
            except Exception as e:
                print("[1b] old pad.on_hit() raises", type(e).__name__, e)
            now = self.get_node("Pad")
            print("[1b] the node now: VERSION", type(now).VERSION, "hits", now.hits, "on_hit()", now.on_hit())
        elif f == 5:
            # 1c: a top level that fails half way, called with this frame on the stack
            before = self.get_node("Pad")
            ok = self.get_tree().reload_script("scripts/rmc_paddle.py", "scripts/rmc_paddle_half.py")
            collect()
            print("[1c] reload returned", ok)
            print("[1c] globals: Paddle.VERSION", Paddle.VERSION, "SPEED", SPEED)
            try:
                print("[1c] EXTRA", EXTRA)
            except Exception as e:
                print("[1c] EXTRA raises", type(e).__name__, e)
            now = self.get_node("Pad")
            print("[1c] node kept its instance:", now is before, "VERSION", type(now).VERSION, now.on_hit())
            p2 = self.get_tree().instantiate("pad.scene")
            print("[1c] a node made after the failed reload: VERSION", type(p2).VERSION)
            p2.queue_free()
        elif f == 7:
            self.get_tree().quit()
