class A:
    k = 1
class B(A):
    k = A.k + 1
print(B.k, B().k, A().k)
