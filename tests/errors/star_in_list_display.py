# expect: '*' unpacking works in a call (f(*xs)) and in an assignment target, not inside a list
xs = [1, 2]
ys = [0, *xs]
