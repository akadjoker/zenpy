# A sales CSV (dates, quotes, commas, accents, a note with a line break) turned into a monthly
# report and an output CSV.
import csv
import statistics
from datetime import date, datetime, timedelta

PRODUCTS = ["Café \"Delta\", moído", "Pão de ló", "Queijo da Serra", "Azeite, 0,75 l", "Maçã"]
SELLERS = ["João", "Inês", "Zé \"Grande\""]


def make_input(path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, delimiter=";")
        out.writerow(["data", "vendedor", "produto", "quantidade", "preço", "nota"])
        day = date(2024, 1, 2)
        for i in range(120):
            note = ""
            if i % 17 == 0:
                note = "entrega;\nurgente"
            elif i % 11 == 0:
                note = 'diz "obrigado"'
            out.writerow([day.strftime("%d/%m/%Y"), SELLERS[i % 3], PRODUCTS[(i * 7) % 5],
                          (i * 13) % 9 + 1, "%.2f" % (((i * 37) % 200) / 10 + 1.5), note])
            day += timedelta(days=i % 4 + 1)


def read_sales(path):
    sales = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            when = datetime.strptime(row["data"], "%d/%m/%Y").date()
            total = int(row["quantidade"]) * float(row["preço"])
            sales.append({"when": when, "seller": row["vendedor"], "product": row["produto"],
                          "total": total, "note": row["nota"]})
    return sales


def month_of(sale):
    return sale["when"].replace(day=1)


def report(sales):
    months = {}
    for sale in sales:
        months.setdefault(month_of(sale), []).append(sale)
    rows = []
    for month in sorted(months):
        totals = [s["total"] for s in months[month]]
        by_seller = {}
        for s in months[month]:
            by_seller[s["seller"]] = by_seller.get(s["seller"], 0.0) + s["total"]
        best = max(by_seller, key=by_seller.get)
        next_month = (month + timedelta(days=32)).replace(day=1)
        rows.append({"mês": month.strftime("%Y-%m"), "nome": month.strftime("%B"),
                     "dias": (next_month - month).days, "vendas": len(totals),
                     "total": round(sum(totals), 2), "média": round(statistics.mean(totals), 3),
                     "desvio": round(statistics.stdev(totals), 3), "melhor": best,
                     "último": max(s["when"] for s in months[month]).isoformat()})
    return rows


make_input("vendas.csv")
sales = read_sales("vendas.csv")
print(len(sales), "vendas de", min(s["when"] for s in sales), "a", max(s["when"] for s in sales))
print("notas com quebra de linha:", len([s for s in sales if "\n" in s["note"]]))
rows = report(sales)
for r in rows:
    print(f"{r['mês']} {r['nome']:<10} {r['vendas']:>3} vendas {r['total']:>9.2f}  média {r['média']:>7.3f}"
          f"  desvio {r['desvio']:>7.3f}  {r['melhor']:<12} último {r['último']}")

with open("relatorio.csv", "w", newline="", encoding="utf-8") as f:
    out = csv.DictWriter(f, fieldnames=list(rows[0]), quoting=csv.QUOTE_NONNUMERIC)
    out.writeheader()
    out.writerows(rows)
with open("relatorio.csv", newline="", encoding="utf-8") as f:
    text = f.read()
print(text.replace("\r\n", "\n"), end="")
with open("relatorio.csv", newline="", encoding="utf-8") as f:
    back = list(csv.reader(f, quoting=csv.QUOTE_NONNUMERIC))
print(back[1])
print(sum(r[3] for r in back[1:]) == len(sales))
