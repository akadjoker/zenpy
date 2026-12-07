print(len(f"{5:100000}"), len("%100000d" % 5), len("{:>100000}".format("a")))
print(len(f"{1.5:.300f}"), len("%.300f" % 1.5))
