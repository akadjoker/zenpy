# The few `os` calls the game scripts make, the same for both interpreters.
def isfile(path):
    try:
        f = open(path, "r")
        f.close()
        return True
    except Exception:
        return False

def getcwd():
    return "."
