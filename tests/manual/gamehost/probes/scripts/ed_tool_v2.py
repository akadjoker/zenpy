# reloaded by the editor while the editor VM is in the middle of importing ed_shared (bug 180): the game imports its
# own copy
import ed_shared


class Tool(Node3D):
    def which(self):
        return "tool v2 " + ed_shared.WHO
