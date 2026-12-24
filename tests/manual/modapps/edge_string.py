import string
from string import Template, capwords

print(string.ascii_letters, string.digits, string.hexdigits, string.octdigits)
print(string.punctuation)
print(repr(string.whitespace), len(string.printable))
print(repr(capwords("  hello   WORLD  ")), repr(capwords("a-b--c", "-")), repr(capwords("")))

t = Template("$who owes ${what}s: $$$amount (${who})")
print(t.substitute({"who": "Ana", "what": "euro"}, amount=12))
print(t.substitute(who="Rui", what="coin", amount=0.5))
print(t.safe_substitute(who="é"))
print(t.get_identifiers(), t.is_valid())
try:
    t.substitute(who="x")
except KeyError as e:
    print("KeyError", e)
for bad in ["a $", "linha 1\nção $-x", "${ab", "$1"]:
    try:
        Template(bad).substitute()
    except ValueError as e:
        print("ValueError", e)
    print(repr(Template(bad).safe_substitute()), Template(bad).is_valid())
print(Template("$a $b").substitute({"a": None, "b": [1, 2]}))
