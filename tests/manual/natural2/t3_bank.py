"""Bank and inventory simulation."""
from collections import defaultdict, Counter


class InsufficientFunds(Exception):
    def __init__(self, account, amount):
        self.account = account
        self.amount = amount
        super().__init__(f"insufficient funds: {account.owner} needs {amount:,.2f}")


class InvalidAmount(ValueError):
    pass


class LCG:
    def __init__(self, seed):
        self.x = seed

    def below(self, n):
        self.x = (self.x * 1103515245 + 12345) % (2 ** 31)
        return (self.x >> 16) % n


account_count = [0]


class Account:
    registry = {}

    def __init__(self, owner, balance=0):
        if type(self).__name__ == "Account":
            raise TypeError("abstract")
        self.valid = bool(owner)
        if self.valid:
            account_count[0] += 1
            self.number = f"AC{account_count[0]:05d}"
            self.owner = owner
            self._balance = balance
            self.log = []
            Account.registry[self.number] = self

    def balance(self):
        return self._balance

    def set_balance(self, value):
        if value < -self.limit():
            raise InsufficientFunds(self, self._balance - value)
        self._balance = value

    def limit(self):
        return 0

    def kind(self):
        pass

    def deposit(self, amount):
        self._check(amount)
        self.set_balance(self.balance() + amount)
        self.log.append(("dep", amount))
        return self

    def withdraw(self, amount):
        self._check(amount)
        self.set_balance(self.balance() - amount)
        self.log.append(("wd", amount))
        return self

    @staticmethod
    def _check(amount):
        if not isinstance(amount, (int, float)):
            raise TypeError("amount must be a number, not " + type(amount).__name__)
        if amount <= 0:
            raise InvalidAmount(f"amount must be positive: {amount}")

    def __lt__(self, other):
        return (self.balance(), self.owner) < (other.balance(), other.owner)

    def __eq__(self, other):
        if not isinstance(other, Account):
            return False
        return self.number == other.number

    def __hash__(self):
        return hash(self.number)

    def __repr__(self):
        return "<%s %s %s %.2f>" % (type(self).__name__, self.number, self.owner, self.balance())


class Savings(Account):
    rate = 0.02

    def kind(self):
        return "savings"

    def accrue(self):
        interest = round(self.balance() * self.rate, 2)
        if interest <= 0:
            return 0
        self.deposit(interest)
        return interest


class Checking(Account):
    def __init__(self, owner, balance=0, overdraft=100):
        super().__init__(owner, balance)
        if self.valid:
            self.overdraft = overdraft

    def limit(self):
        return self.overdraft

    def kind(self):
        return "checking"


class Premium(Savings):
    rate = 0.035

    def kind(self):
        return "premium " + super().kind()


next_sku = [1000]


class Item:

    def __init__(self, name, price, stock=0):
        next_sku[0] += 1
        self.sku = next_sku[0]
        self.name, self.price, self.stock = name, price, stock

    def value(self):
        return self.price * self.stock

    def __str__(self):
        return f"{self.sku} {self.name:12s} {self.price:8.2f} x {self.stock:3d} = {self.value():10.2f}"


class Inventory:
    def __init__(self):
        self.items = {}
        self.moves = defaultdict(list)

    def add(self, item):
        if item.name in self.items:
            raise KeyError(f"duplicate item {item.name}")
        self.items[item.name] = item

    def __len__(self):
        return len(self.items)

    def __contains__(self, name):
        return name in self.items

    def __getitem__(self, name):
        return self.items[name]

    def __iter__(self):
        return iter(sorted(self.items.values(), key=lambda i: i.sku))

    def sell(self, name, qty):
        if name not in self:
            raise KeyError(name)
        item = self[name]
        if qty > item.stock:
            raise InvalidAmount("only {} {} left".format(item.stock, name))
        item.stock -= qty
        self.moves[name].append(-qty)
        return qty * item.price

    def restock(self, name, qty):
        self[name].stock += qty
        self.moves[name].append(+qty)

    def total_value(self):
        return sum(item.value() for item in self)


class Transaction:
    def __init__(self, *accounts):
        self.accounts = accounts
        self.committed = False

    def __enter__(self):
        self.saved = [(a, a.balance(), len(a.log)) for a in self.accounts]
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.committed = True
            return False
        for account, balance, n in self.saved:
            account._balance = balance
            account.log = account.log[:n]
        print(f"  rollback ({exc_type.__name__}): {exc}")
        return issubclass(exc_type, InsufficientFunds)


class audit:
    def __init__(self, label, journal):
        self.label = label
        self.journal = journal

    def __enter__(self):
        self.journal.append(f"begin {self.label}")
        return self.journal

    def __exit__(self, exc_type, exc, tb):
        self.journal.append(f"end {self.label}")
        return False


def transfer(src, dst, amount):
    tx = Transaction(src, dst)
    tx.__enter__()
    try:
        dst.deposit(amount)
        src.withdraw(amount)
    except Exception as e:
        if not tx.__exit__(type(e), e, None):
            raise
    else:
        tx.__exit__(None, None, None)
    return tx.committed


def main():
    accounts = [
        Savings("ana", 500),
        Checking("bruno", 200, overdraft=50),
        Premium("carla", 10000),
        Checking("diego"),
    ]
    ghost = Checking("")
    print("ghost valid:", ghost.valid, "count:", account_count[0], hasattr(ghost, "number"))

    try:
        Account("x")
    except TypeError as e:
        print("TypeError: cannot instantiate abstract class")

    journal = []
    with audit("transfers", journal):
        print(transfer(accounts[0], accounts[1], 100))
        print(transfer(accounts[1], accounts[0], 1000))
        print(transfer(accounts[3], accounts[0], 90))
        print(transfer(accounts[3], accounts[0], 20))
    for bad in (-5, 0, "10"):
        try:
            accounts[0].deposit(bad)
        except InvalidAmount as e:
            print("invalid:", e)
        except TypeError as e:
            print("type:", e)

    for a in accounts:
        print(a, "|", a.kind())
    print(sorted(accounts))
    print(max(accounts).owner, min(accounts, key=lambda a: a.owner.upper()).owner)
    print(accounts[0] in accounts, accounts[0] == accounts[1], accounts[0] == 3)
    print(len({a for a in accounts} | {accounts[0]}), accounts.index(accounts[2]))

    savers = [a for a in accounts if isinstance(a, Savings)]
    for year in range(1, 4):
        earned = [a.accrue() for a in savers]
        print(f"year {year}: {earned} total={sum(earned):.2f}")

    inv = Inventory()
    for name, price, stock in [("apple", 0.5, 100), ("banana", 0.25, 150),
                               ("cherry", 3, 20), ("date", 2.75, 0)]:
        inv.add(Item(name, price, stock))
    try:
        inv.add(Item("apple", 1))
    except KeyError as e:
        print("KeyError:", e)

    rng = LCG(12345)
    names = [item.name for item in inv] + ["elderberry"]
    revenue = 0.0
    failures = Counter()
    sales = Counter()
    for step in range(120):
        name = names[rng.below(len(names))]
        qty = 1 + rng.below(12)
        try:
            revenue += inv.sell(name, qty)
            sales[name] += qty
        except InvalidAmount:
            failures["stock"] += 1
            inv.restock(name, 25)
        except KeyError as missing:
            failures[f"missing {missing}"] += 1
        if step % 30 == 29:
            print("step", step + 1, "revenue %.2f" % revenue, "value {:.2f}".format(inv.total_value()))

    print(*inv, sep="\n")
    print(len(inv), "apple" in inv, "kiwi" in inv)
    print("failures:", {k: failures[k] for k in failures})
    print("top:", "[" + ", ".join(["(%r, %d)" % (k, v) for k, v in sales.most_common(2)]) + "]")
    for name, moves in sorted(inv.moves.items()):
        ins = sum(m for m in moves if m > 0)
        outs = -sum(m for m in moves if m < 0)
        print(f"{name:>8}: in={ins:<4} out={outs:<4} n={len(moves)} last={moves[-3:]}")

    busiest = sorted(Account.registry.values(), key=lambda a: (-len(a.log), a.number))[:2]
    for a in busiest:
        print(a.number, a.owner, len(a.log), "[" + ", ".join(["(%r, %r)" % (k, v) for k, v in a.log[:3]]) + "]")
    print(f"Account.count={account_count[0]} Item._next_sku={next_sku[0]}")
    print("journal:", " / ".join(journal))
    total = sum([a.balance() for a in accounts], 0)
    print(f"total balance: {total:,.2f}")
    print(Savings.__name__, Premium.rate, Savings.rate)


main()
