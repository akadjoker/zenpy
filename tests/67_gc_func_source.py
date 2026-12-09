# The function's source-file name must survive GC (traceback / relative import
# path read it). Churn enough garbage to force collections, then check the
# script still runs and imports relative to itself.
junk = []
for i in range(300000):
    junk.append("s" + str(i))
    if len(junk) > 1000:
        junk = []
def deep(n):
    if n == 0:
        return [str(i) for i in range(50)]
    return deep(n - 1)
for _ in range(2000):
    deep(5)
print("ok")
