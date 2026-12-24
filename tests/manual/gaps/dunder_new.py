class C:
    def __new__(cls):
        print("new")
        return super().__new__(cls)
C()
print("end")
