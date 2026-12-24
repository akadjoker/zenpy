#!/usr/bin/env python3
"""Expense tracker: import, list and summarise expenses kept in CSV files."""
import argparse
import csv
import os
import sys
import tempfile
from collections import defaultdict
from datetime import date, datetime

FIELDS = ["date", "category", "description", "amount"]


class ExpenseError(Exception):
    """Something the user did wrong."""


def parse_amount(text):
    try:
        value = round(float(text.replace(",", ".")), 2)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid amount: {text!r}")
    if value <= 0:
        raise argparse.ArgumentTypeError("the amount must be positive")
    return value


def parse_day(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as err:
        raise argparse.ArgumentTypeError(f"invalid date: {text!r}") from err


class Ledger:
    def __init__(self, path):
        self.path = path
        self.rows = []
        if os.path.exists(path):
            self.load()

    def load(self):
        with open(self.path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != FIELDS:
                raise ExpenseError(f"{os.path.basename(self.path)}: unexpected columns {reader.fieldnames}")
            for number, row in enumerate(reader, start=2):
                try:
                    row["amount"] = float(row["amount"])
                    row["date"] = date.fromisoformat(row["date"])
                except ValueError as err:
                    raise ExpenseError(f"line {number}: {err}") from None
                self.rows.append(row)

    def save(self):
        with open(self.path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            for row in sorted(self.rows, key=lambda r: (r["date"], r["description"])):
                writer.writerow({**row, "amount": f"{row['amount']:.2f}"})

    def add(self, day, category, description, amount):
        self.rows.append(dict(date=day, category=category, description=description, amount=amount))

    def select(self, category=None, since=None, until=None):
        for row in self.rows:
            if category and row["category"] != category:
                continue
            if since is not None and row["date"] < since:
                continue
            if until is not None and row["date"] > until:
                continue
            yield row


def cmd_add(ledger, args):
    ledger.add(args.date, args.category, " ".join(args.description), args.amount)
    ledger.save()
    print(f"added {args.amount:.2f} to {args.category}")


def cmd_list(ledger, args):
    rows = list(ledger.select(args.category, args.since, args.until))
    if not rows:
        print("nothing to show")
        return
    width = max(len(r["description"]) for r in rows)
    for r in sorted(rows, key=lambda r: r[args.sort], reverse=args.reverse):
        print(f"{r['date']:%d/%m/%Y}  {r['category']:<10} {r['description']:<{width}} {r['amount']:>9.2f}")


def cmd_summary(ledger, args):
    totals = defaultdict(float)
    months = defaultdict(lambda: defaultdict(float))
    for r in ledger.select():
        totals[r["category"]] += r["amount"]
        months[r["date"].strftime("%Y-%m")][r["category"]] += r["amount"]
    grand = sum(totals.values())
    for category, total in sorted(totals.items(), key=lambda kv: -kv[1]):
        print(f"{category:<12}{total:>10.2f}{total / grand:>8.1%}")
    print("-" * 30)
    if args.monthly:
        for month in sorted(months):
            parts = ", ".join(f"{c}={v:.2f}" for c, v in sorted(months[month].items()))
            print(f"{month}: {parts}")
    print(f"{'total':<12}{grand:>10.2f}")


def build_parser():
    parser = argparse.ArgumentParser(prog="expenses", description=__doc__)
    parser.add_argument("--file", default="expenses.csv", help="the CSV file (default: %(default)s)")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="add one expense")
    p.add_argument("amount", type=parse_amount)
    p.add_argument("category", choices=["food", "travel", "home", "fun"])
    p.add_argument("description", nargs="+")
    p.add_argument("--date", type=parse_day, default=date(2026, 1, 15))
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("list", help="show expenses")
    p.add_argument("-c", "--category")
    p.add_argument("--since", type=parse_day)
    p.add_argument("--until", type=parse_day)
    p.add_argument("--sort", choices=("date", "amount"), default="date")
    p.add_argument("-r", "--reverse", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("summary")
    p.add_argument("--monthly", action="store_true")
    p.set_defaults(func=cmd_summary)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.verbose:
        print(f"[{args.command}] file={os.path.basename(args.file)} verbose={args.verbose}")
    try:
        ledger = Ledger(args.file)
        args.func(ledger, args)
    except ExpenseError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "book.csv")
        base = ["--file", path]
        for line in (
            "add 12,50 food lunch with Ana",
            "add 340 travel --date 2026-02-03 train, Porto to Faro",
            "-vv add 7.2 food --date=2026-02-01 coffee",
            "add 89.99 home lamp --date 2025-12-30",
            "list",
            "list -c food -r",
            "list --since 2026-01-01 --sort amount --reverse",
            "list --category fun",
            "summary --monthly",
        ):
            print("$ expenses", line)
            code = main(base + line.split())
            if code:
                print("exit", code)
        try:
            main(base + ["add", "-5", "food", "x"])
        except SystemExit as stop:
            print("stopped with", stop.code)
        with open(path, "a") as handle:
            handle.write("2026-13-01,food,bad,1\n")
        print("exit", main(base + ["summary"]))
