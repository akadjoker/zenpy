# Bugs 171 and 172. Expected output:
#   after add_child: [1, 2, 3] keep 0
#   after emit: [1, 2, 3] keep 1
#   loop after: keep012
# and two errors in the host's list, each with its file and line. Bug 171 printed "after emit:" twice and gave wrong
# values; bug 172 left the listener's error (line 20) with no text because the emit sits inside a try.
class Bad(Node3D):
    def _ready(self):
        x = None
        x.boom()


class Probe(Node3D):
    def _ready(self):
        self.connect("ping", self.listener_fails)
        self.connect("ping", self.listener_ok)
        self.got = 0

    def listener_fails(self):
        return 1 // 0

    def listener_ok(self):
        self.got += 1

    def _process(self, delta):
        a = [1, 2, 3]
        k = "keep"
        b = self.get_tree().instantiate("bad.scene")
        self.add_child(b)
        print("after add_child:", a, k, self.got)
        try:
            self.emit("ping")
            print("after emit:", a, k, self.got)
        except Exception as e:
            print("emit raised into the caller:", e)
        for i in range(3):
            k = k + str(i)
        print("loop after:", k)
        self.get_tree().quit()
