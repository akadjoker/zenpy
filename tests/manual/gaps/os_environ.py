import os
print("HOME" in os.environ, os.getenv("NOPE", "d"))
