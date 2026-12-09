# expect: '**' unpacking works in a call (f(**d)), not inside a dict
d = {"a": 1}
m = {**d, "b": 2}
