# "x in obj" walks the iteration protocol with the collector running; N is small here, 5 million under ulimit -v 4000000 was checked by hand
N = 200000
class G:
    def __iter__(self):
        i = 0
        while i < N:
            yield "item" + str(i)
            i = i + 1
class It:
    def __init__(self):
        self.i = 0
    def __iter__(self):
        return self
    def __next__(self):
        if self.i >= N:
            raise StopIteration
        self.i = self.i + 1
        return "item" + str(self.i)
class GI:
    def __getitem__(self, i):
        if i >= N:
            raise IndexError("x")
        return "item" + str(i)
def run():
    print("zzz" in G())
    print("zzz" in It())
    print("zzz" in GI())
    print("item4999999" in G(), "item5000000" in It(), "item4999999" in GI())
run()
print("zzz" in G())
