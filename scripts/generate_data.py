"""
TrustLayer - fake e-commerce data generator.

Creates the raw data of a pretend online store, "ShopWave".
The data is messy ON PURPOSE, like real company data, so that later
we can clean it, test it, and measure how much each number can be trusted.

It creates 7 tables, as if exported from 5 different source systems:

  Source system           File                  What one row is
  ----------------------  --------------------  ---------------------------
  Customer database (CRM) customers.csv         one customer account
  Product catalog         products.csv          one product
  Order system            orders.csv            one order
                          order_items.csv       one product line in an order
  Payment processor       payments.csv          one payment attempt / refund
  Ad platforms            marketing_spend.csv   one channel, one day
  Help desk               support_tickets.csv   one support ticket

Every planted problem is marked "MESS #n" and listed in docs/data_issues.md.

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
NUM_PRODUCTS = 200
NUM_ORDERS = 50_000
START_DATE = datetime(2025, 1, 1)
END_DATE = datetime(2026, 11, 30)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

random.seed(SEED)
fake = Faker("en_US")
Faker.seed(SEED)

ACQUISITION_CHANNELS = ["google_ads", "meta_ads", "tiktok_ads", "email", "organic", "referral"]
PAID_CHANNELS = ["google_ads", "meta_ads", "tiktok_ads", "email"]


def random_date(start, end):
    """Return a random datetime between start and end."""
    seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, seconds))


def money(x):
    return round(x, 2)


def coin_flips(n, chance):
    """A True/False column of length n; each value is True with the given chance."""
    return pd.Series([random.random() < chance for _ in range(n)])


# ---------------------------------------------------------------
# 1. Customers (CRM)
# ---------------------------------------------------------------
def make_customers():
    """Clean customers. Mess is added later, after we know their orders."""
    rows = []
    for i in range(1, NUM_CUSTOMERS + 1):
        first = fake.first_name()
        last = fake.last_name()
        rows.append({
            "customer_id": f"C{i:05d}",
            "first_name": first,
            "last_name": last,
            "email": f"{first}.{last}{random.randint(1, 999)}@{fake.free_email_domain()}".lower(),
            "phone": fake.numerify("###-###-####"),
            "city": fake.city(),
            "state": fake.state_abbr(),
            "country": "US",
            "signup_dt": random_date(START_DATE - timedelta(days=365), END_DATE),
            "acquisition_channel": random.choices(
                ACQUISITION_CHANNELS, weights=[0.25, 0.20, 0.10, 0.10, 0.25, 0.10])[0],
            "marketing_opt_in": random.choice([True, False]),
        })
    return pd.DataFrame(rows)


def mess_up_customers(customers):
    customers = customers.copy()
    n = len(customers)

    # MESS #1: the same country written four different ways
    customers["country"] = random.choices(["US", "USA", "United States", "us"], k=n)

    # MESS #2: most dates are ISO (2025-03-14); 10% are US style (03/14/2025)
    customers["signup_date"] = [
        d.strftime("%m/%d/%Y") if random.random() < 0.10 else d.strftime("%Y-%m-%d")
        for d in customers["signup_dt"]
    ]
    customers = customers.drop(columns="signup_dt")

    # MESS #3: 5% of phone numbers missing, 8% of acquisition channels missing
    customers.loc[coin_flips(n, 0.05), "phone"] = None
    customers.loc[coin_flips(n, 0.08), "acquisition_channel"] = None

    # MESS #4: 3% of people signed up twice - new ID, and the email
    # has different capital letters or extra spaces
    originals = customers.sample(frac=0.03, random_state=SEED).copy()
    originals["customer_id"] = [f"C{NUM_CUSTOMERS + k:05d}" for k in range(1, len(originals) + 1)]
    originals["email"] = [
        random.choice([e.upper(), "  " + e + " ", e.capitalize()]) for e in originals["email"]
    ]
    return pd.concat([customers, originals], ignore_index=True)


# ---------------------------------------------------------------
# 2. Products (catalog)
# ---------------------------------------------------------------
CATEGORIES = {
    # category: (typical price, product name words)
    "Electronics":    (120, ["Wireless Earbuds", "Phone Charger", "Bluetooth Speaker", "Smart Watch", "USB-C Hub"]),
    "Home & Kitchen": (45,  ["Coffee Mug", "Chef Knife", "Throw Pillow", "Desk Lamp", "Storage Bin"]),
    "Beauty":         (25,  ["Face Serum", "Lip Balm", "Hair Oil", "Sunscreen", "Body Lotion"]),
    "Clothing":       (40,  ["Cotton T-Shirt", "Hoodie", "Running Socks", "Denim Jacket", "Rain Coat"]),
    "Sports":         (55,  ["Yoga Mat", "Water Bottle", "Resistance Bands", "Jump Rope", "Gym Bag"]),
    "Toys":           (30,  ["Puzzle Set", "Building Blocks", "Plush Bear", "Card Game", "RC Car"]),
    "Books":          (18,  ["Cookbook", "Mystery Novel", "Notebook", "Kids Storybook", "Travel Guide"]),
}


def make_products():
    rows = []
    for i in range(1, NUM_PRODUCTS + 1):
        category = random.choice(list(CATEGORIES))
        typical_price, names = CATEGORIES[category]
        price = money(max(4.99, random.lognormvariate(0, 0.4) * typical_price))
        rows.append({
            "product_id": f"P{i:04d}",
            "product_name": f"{fake.color_name()} {random.choice(names)}",
            "category": category,
            "unit_price": price,
            "unit_cost": money(price * random.uniform(0.35, 0.70)),   # what ShopWave pays
            "is_active": random.random() > 0.08,
        })
    products = pd.DataFrame(rows)

    # MESS #5: category typed differently by different catalog editors
    variants = {"Home & Kitchen": "home and kitchen", "Electronics": "electronics ", "Beauty": "BEAUTY"}
    for clean, messy in variants.items():
        rows_to_change = (products["category"] == clean) & coin_flips(len(products), 0.25)
        products.loc[rows_to_change, "category"] = messy

    # MESS #6: 4% of products have no cost filled in -> profit margin can't be computed
    products.loc[coin_flips(len(products), 0.04), "unit_cost"] = None
    return products


# ---------------------------------------------------------------
# 3. Orders and order items (order system)
# ---------------------------------------------------------------
def make_orders_and_items(customers, products):
    """Clean orders + items. Totals are built from the items, like a real checkout."""
    customer_ids = customers["customer_id"].tolist()
    product_rows = products[["product_id", "unit_price"]].to_dict("records")
    statuses = ["completed", "cancelled", "refunded", "pending"]
    status_weights = [0.82, 0.07, 0.08, 0.03]

    orders, items = [], []
    item_id = 1
    for i in range(1, NUM_ORDERS + 1):
        order_id = f"O{i:06d}"
        order_ts = random_date(START_DATE, END_DATE)

        # Holiday rush: re-pick some dates to land in November or December
        if random.random() < 0.15:
            year = random.choice([2025, 2026])
            month = 11 if year == 2026 else random.choice([11, 12])
            order_ts = order_ts.replace(year=year, month=month, day=random.randint(1, 28))

        # Pick 1-4 different products, 1-3 of each
        subtotal = 0.0
        for product in random.sample(product_rows, random.choices([1, 2, 3, 4], weights=[50, 30, 15, 5])[0]):
            quantity = random.choices([1, 2, 3], weights=[80, 15, 5])[0]
            items.append({
                "order_item_id": f"I{item_id:07d}",
                "order_id": order_id,
                "product_id": product["product_id"],
                "quantity": quantity,
                "unit_price": product["unit_price"],
            })
            subtotal += quantity * product["unit_price"]
            item_id += 1

        subtotal = money(subtotal)
        discount = money(subtotal * random.choice([0, 0, 0, 0.10, 0.15, 0.20]))
        shipping = 0.0 if subtotal >= 75 else 6.99
        tax = money((subtotal - discount) * 0.07)

        # MESS #7: 2% of orders point to a customer who doesn't exist
        if random.random() < 0.02:
            customer_id = f"C{random.randint(90000, 99999)}"
        else:
            customer_id = random.choice(customer_ids)

        orders.append({
            "order_id": order_id,
            "customer_id": customer_id,
            "order_ts": order_ts,
            "status": random.choices(statuses, weights=status_weights)[0],
            "channel": random.choices(["web", "mobile_app", "marketplace"], weights=[0.55, 0.35, 0.10])[0],
            "currency": "USD",
            "subtotal": subtotal,
            "discount": discount,
            "shipping": shipping,
            "tax": tax,
            "total": money(subtotal - discount + shipping + tax),
        })

    items = pd.DataFrame(items)
    # MESS #8: 0.5% of items point to a product that was deleted from the catalog
    deleted = coin_flips(len(items), 0.005)
    items.loc[deleted, "product_id"] = [f"P{random.randint(9000, 9999)}" for _ in range(deleted.sum())]

    return pd.DataFrame(orders), items


def fix_signups_after_first_order(customers, orders):
    """A customer can't order before signing up: move signup to before the first order."""
    first_order = orders.groupby("customer_id")["order_ts"].min()
    customers = customers.copy()
    for idx, row in customers.iterrows():
        first = first_order.get(row["customer_id"])
        if first is not None and row["signup_dt"] > first:
            customers.at[idx, "signup_dt"] = first - timedelta(days=random.randint(0, 30))
    return customers


def mess_up_orders(orders):
    orders = orders.copy()

    # MESS #9: status typed differently by different systems
    spellings = {
        "completed": ["completed", "Completed", "COMPLETE"],
        "cancelled": ["cancelled", "Canceled"],
        "refunded":  ["refunded", "Refunded"],
        "pending":   ["pending"],
    }
    orders["status"] = [random.choice(spellings[s]) for s in orders["status"]]

    # MESS #10: marketplace orders arrive in cents, not dollars
    money_cols = ["subtotal", "discount", "shipping", "tax", "total"]
    marketplace = orders["channel"] == "marketplace"
    orders.loc[marketplace, money_cols] = (orders.loc[marketplace, money_cols] * 100).round(0)
    orders.loc[marketplace, "currency"] = "USD_CENTS"

    # MESS #11: 1% of orders were loaded twice
    double_loaded = orders.sample(frac=0.01, random_state=SEED)
    orders = pd.concat([orders, double_loaded]).sort_values("order_ts").reset_index(drop=True)
    orders["order_ts"] = orders["order_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return orders


# ---------------------------------------------------------------
# 4. Payments (payment processor)
# ---------------------------------------------------------------
def make_payments(orders):
    """Built from the CLEAN orders, so payments are always in dollars."""
    methods = ["credit_card", "paypal", "apple_pay"]
    rows = []

    def add(order_id, ts, method, amount, status):
        rows.append({
            "payment_id": f"PAY{len(rows) + 1:07d}",
            "order_id": order_id,
            # MESS #12: payment times are in UTC; order times are US Eastern (5 hours behind)
            "created_at_utc": (ts + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M:%S"),
            "method": method,
            "amount": money(amount),
            "status": status,
        })

    for o in orders.itertuples():
        ts = o.order_ts + timedelta(seconds=random.randint(5, 120))
        method = random.choice(methods)

        # MESS #13: 3% of orders had a failed card attempt before the real payment
        if random.random() < 0.03:
            add(o.order_id, ts - timedelta(seconds=60), "credit_card", o.total, "failed")

        if o.status == "cancelled":
            add(o.order_id, ts, method, o.total, "voided")
            continue
        if o.status == "pending":
            add(o.order_id, ts, method, o.total, "pending")
            continue

        # MESS #14: 5% of orders are split between a gift card and another method
        if random.random() < 0.05 and o.total > 20:
            gift = money(min(o.total - 1, random.choice([10, 25, 50])))
            add(o.order_id, ts, "gift_card", gift, "succeeded")
            add(o.order_id, ts, method, o.total - gift, "succeeded")
        else:
            add(o.order_id, ts, method, o.total, "succeeded")

        # MESS #15: refunds are a separate row with a POSITIVE amount, not a negative one
        if o.status == "refunded":
            add(o.order_id, ts + timedelta(days=random.randint(2, 30)), method, o.total, "refunded")

    return pd.DataFrame(rows)


# ---------------------------------------------------------------
# 5. Marketing spend (ad platforms)
# ---------------------------------------------------------------
def make_marketing_spend():
    daily_budget = {"google_ads": 900, "meta_ads": 700, "tiktok_ads": 350, "email": 80}
    rows = []
    day = START_DATE
    while day <= END_DATE:
        holiday_boost = 1.8 if day.month in (11, 12) else 1.0
        for channel in PAID_CHANNELS:
            spend = money(daily_budget[channel] * holiday_boost * random.uniform(0.7, 1.3))
            impressions = int(spend * random.uniform(80, 140))
            rows.append({
                "date": day.strftime("%Y-%m-%d"),
                "channel": channel,
                "campaign_name": f"{channel}_{'holiday' if holiday_boost > 1 else 'always_on'}_{day.year}",
                "spend": spend,
                "impressions": impressions,
                "clicks": int(impressions * random.uniform(0.01, 0.04)),
            })
        day += timedelta(days=1)
    spend = pd.DataFrame(rows)

    # MESS #16: TikTok's data feed broke for 10 days - those days are missing
    outage = pd.date_range("2025-08-10", "2025-08-19").strftime("%Y-%m-%d")
    spend = spend[~((spend["channel"] == "tiktok_ads") & spend["date"].isin(outage))]

    # MESS #17: Meta re-sent March 2026 - those rows appear twice
    resent = spend[(spend["channel"] == "meta_ads") & spend["date"].str.startswith("2026-03")]
    return pd.concat([spend, resent]).sort_values(["date", "channel"]).reset_index(drop=True)


# ---------------------------------------------------------------
# 6. Support tickets (help desk)
# ---------------------------------------------------------------
def make_support_tickets(orders, customers):
    emails = customers.drop_duplicates("customer_id").set_index("customer_id")["email"]
    known = orders[orders["customer_id"].isin(emails.index)]
    reasons = {
        "late_delivery": 0.30, "damaged_item": 0.20, "refund_request": 0.20,
        "wrong_item": 0.15, "account_issue": 0.10, "other": 0.05,
    }

    rows = []
    for k, o in enumerate(known.sample(frac=0.08, random_state=SEED).itertuples(), start=1):
        created = o.order_ts + timedelta(days=random.randint(1, 20), hours=random.randint(0, 23))
        resolved = created + timedelta(hours=random.lognormvariate(3, 1))

        # MESS #18: the help desk stores the customer's EMAIL, not their ID,
        # and 20% are typed with different capital letters
        email = emails[o.customer_id]
        if random.random() < 0.20:
            email = email.title()

        if random.random() < 0.06:
            resolved_text = None            # still open
        elif random.random() < 0.01:
            # MESS #19: a clock bug - resolved BEFORE it was created
            resolved_text = (created - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")
        else:
            resolved_text = resolved.strftime("%Y-%m-%d %H:%M:%S")

        rows.append({
            "ticket_id": f"T{k:06d}",
            # 10% of tickets were opened without an order number
            "order_id": None if random.random() < 0.10 else o.order_id,
            "customer_email": email,
            "created_at": created.strftime("%Y-%m-%d %H:%M:%S"),
            "resolved_at": resolved_text,
            "reason": random.choices(list(reasons), weights=list(reasons.values()))[0],
            "priority": random.choices(["low", "medium", "high"], weights=[0.5, 0.35, 0.15])[0],
            # Only about 40% of customers answer the satisfaction survey
            "satisfaction_score": random.randint(1, 5) if random.random() < 0.40 else None,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------
def save(df, name):
    df.to_csv(OUTPUT_DIR / name, index=False)
    print(f"{name:<22}{len(df):>9,} rows")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    customers = make_customers()
    products = make_products()
    orders, items = make_orders_and_items(customers, products)
    customers = fix_signups_after_first_order(customers, orders)
    payments = make_payments(orders)
    tickets = make_support_tickets(orders, customers)

    save(mess_up_customers(customers), "customers.csv")
    save(products, "products.csv")
    save(mess_up_orders(orders), "orders.csv")
    save(items, "order_items.csv")
    save(payments, "payments.csv")
    save(make_marketing_spend(), "marketing_spend.csv")
    save(tickets, "support_tickets.csv")

    print(f"\nSaved to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
