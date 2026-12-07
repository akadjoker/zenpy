# expect: compile-error|RuntimeError
# zen refuses a bare raise with no handler around it when it compiles; CPython raises RuntimeError.
raise
