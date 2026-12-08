# expect: os.getenv() takes only the name
import os
print(os.getenv("NO_SUCH_VAR_ZEN", "x"))
