class A(Exception): pass
class B(A): pass
for c in (A, B, ValueError):
    try:
        raise c()
    except B:
        print("B")
    except A:
        print("A")
    except:
        print("other")
