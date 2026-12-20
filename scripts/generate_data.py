"""
TrustLayer - fake e-commerce data generator.

Creates the raw data of a pretend online store, "ShopWave".
The data is messy ON PURPOSE, like real company data, so that later
we can clean it, test it, and measure how much each number can be trusted.

Part 4 creates two source systems:
  1. customers.csv  - from the store's customer database (CRM)
  2. orders.csv     - from the store's order system

Run:  python scripts/generate_data.py
"""

import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from faker import Faker

# ---------------------------------------------------------------
# Settings
# ---------------------------------------------------------------
SEED = 42                      # same seed = same data every run (reproducible)
NUM_CUSTOMERS = 5_000
NUM_ORDERS = 50_000
START_DATE = datetime(2025, 1, 1)
END_DATE = datetime(2026, 11, 30)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

random.seed(SEED)
fake = Faker("en_US")
Faker.seed(SEED)


def random_date(start, end):
    """Return a random datetime between start and end."""
    seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, seconds))


# ---------------------------------------------------------------
# 1. Customers
# ---------------------------------------------------------------
def make_customers():
    # The same country, written four different ways (mess #1)
    country_spellings = ["US", "USA", "United States", "us"]

    rows = []
    for i in range(1, NUM_CUSTOMERS + 1):
        first = fake.first_name()
        last = fake.last_name()
        signup = random_date(START_DATE - timedelta(days=365), END_DATE)

        # Most dates are ISO (2025-03-14); 10% use US style (03/14/2025) (mess #2)
        if random.random() < 0.10:
            signup_text = signup.strftime("%m/%d/%Y")
        else:
            signup_text = signup.strftime("%Y-%m-%d")

        rows.append({
            "customer_id": f"C{i:05d}",
            "first_name": first,
            "last_name": last,
            "email": f"{first}.{last}{random.randint(1, 999)}@{fake.free_email_domain()}".lower(),
            # 5% of phone numbers are missing (mess #3)
            "phone": None if random.random() < 0.05 else fake.numerify("###-###-####"),
            "city": fake.city(),
            "state": fake.state_abbr(),
            "country": random.choice(country_spellings),
            "signup_date": signup_text,
            "marketing_opt_in": random.choice([True, False]),
        })

    # 3% of customers signed up twice: same person, new ID,
    # and the email has different capital letters or extra spaces (mess #4)
    duplicates = []
    next_id = NUM_CUSTOMERS + 1
    for original in random.sample(rows, int(NUM_CUSTOMERS * 0.03)):
        copy = dict(original)
        copy["customer_id"] = f"C{next_id:05d}"
        copy["email"] = random.choice([
            original["email"].upper(),
            "  " + original["email"] + " ",
            original["email"].capitalize(),
        ])
        duplicates.append(copy)
        next_id += 1

    return pd.DataFrame(rows + duplicates)


# ---------------------------------------------------------------
# 2. Orders
# ---------------------------------------------------------------
def make_orders(customers):
    customer_ids = customers["customer_id"].tolist()

    # Status is typed differently by different systems (mess #5)
    status_spellings = {
        "completed": ["completed", "Completed", "COMPLETE"],
        "cancelled": ["cancelled", "Canceled"],
        "refunded":  ["refunded", "Refunded"],
        "pending":   ["pending"],
    }
    status_weights = {"completed": 0.82, "cancelled": 0.07, "refunded": 0.08, "pending": 0.03}

    rows = []
    for i in range(1, NUM_ORDERS + 1):
        order_date = random_date(START_DATE, END_DATE)

        # Holiday rush: re-pick some dates to land in November or December
        if random.random() < 0.15:
            year = random.choice([2025, 2026])
            month = 11 if year == 2026 else random.choice([11, 12])
            order_date = order_date.replace(year=year, month=month, day=random.randint(1, 28))

        status = random.choices(list(status_weights), weights=list(status_weights.values()))[0]

        subtotal = round(random.lognormvariate(4.0, 0.6), 2)   # most orders $30-$100
        discount = round(subtotal * random.choice([0, 0, 0, 0.10, 0.15, 0.20]), 2)
        shipping = 0.0 if subtotal >= 75 else 6.99
        tax = round((subtotal - discount) * 0.07, 2)
        total = round(subtotal - discount + shipping + tax, 2)

        # 2% of orders point to a customer who doesn't exist (mess #6)
        if random.random() < 0.02:
            customer_id = f"C{random.randint(90000, 99999)}"
        else:
            customer_id = random.choice(customer_ids)

        rows.append({
            "order_id": f"O{i:06d}",
            "customer_id": customer_id,
            "order_ts": order_date.strftime("%Y-%m-%d %H:%M:%S"),
            "status": random.choice(status_spellings[status]),
            "channel": random.choices(["web", "mobile_app", "marketplace"], weights=[0.55, 0.35, 0.10])[0],
            "currency": "USD",
            "subtotal": subtotal,
            "discount": discount,
            "shipping": shipping,
            "tax": tax,
            "total": total,
        })

    orders = pd.DataFrame(rows)

    # Marketplace orders arrive in cents, not dollars (mess #7)
    money = ["subtotal", "discount", "shipping", "tax", "total"]
    marketplace = orders["channel"] == "marketplace"
    orders.loc[marketplace, money] = (orders.loc[marketplace, money] * 100).round(0)
    orders.loc[marketplace, "currency"] = "USD_CENTS"

    # 1% of orders were loaded twice by the order system (mess #8)
    double_loaded = orders.sample(frac=0.01, random_state=SEED)
    orders = pd.concat([orders, double_loaded]).sort_values("order_ts").reset_index(drop=True)

    return orders


# ---------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------
def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    customers = make_customers()
    customers.to_csv(OUTPUT_DIR / "customers.csv", index=False)
    print(f"customers.csv  {len(customers):>7,} rows")

    orders = make_orders(customers)
    orders.to_csv(OUTPUT_DIR / "orders.csv", index=False)
    print(f"orders.csv     {len(orders):>7,} rows")

    print(f"\nSaved to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
