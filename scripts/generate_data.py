"""
TrustLayer - fake e-commerce data generator.

Creates the raw data of a pretend online store, "BrightCart".

Two things are planted in the data ON PURPOSE:
  1. Business patterns - real customer behavior for the analysis to discover
     (answer key: docs/business_patterns.md, marked "PATTERN" in the code)
  2. Data problems - the messiness of real company data, for the warehouse
     to find and fix (list: docs/data_issues.md, marked "MESS #n" in the code)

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
NUM_CUSTOMERS = 20_000
NUM_PRODUCTS = 200
START_DATE = datetime(2025, 1, 1)
END_DATE = datetime(2026, 11, 30, 23, 59, 59)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

random.seed(SEED)
fake = Faker("en_US")
Faker.seed(SEED)

# How customers find BrightCart, and how often each source brings someone
ACQUISITION_MIX = {"google_ads": 0.24, "meta_ads": 0.20, "tiktok_ads": 0.16,
                   "email": 0.08, "organic": 0.22, "referral": 0.10}

# What BrightCart pays the ad platform to win one customer (cost per acquisition)
COST_PER_CUSTOMER = {"google_ads": 46, "meta_ads": 38, "tiktok_ads": 17, "email": 6}

# PATTERN 1: chance a customer orders AGAIN after each order, by how they found us.
# TikTok customers are the cheapest to win (above) but the least loyal (here).
REPEAT_CHANCE = {"organic": 0.74, "referral": 0.76, "email": 0.72,
                 "google_ads": 0.68, "meta_ads": 0.64, "tiktok_ads": 0.42}

LATE_DELIVERY_EFFECT = 0.55    # PATTERN 2: a late delivery cuts the repeat chance to 55%
DEAL_SEEKER_EFFECT = 0.75      # PATTERN 3: 20% off on the FIRST order -> 75% repeat chance, forever
REFUND_EFFECT = 0.85           # a refund makes the customer a bit less likely to return


def random_date(start, end):
    """Return a random datetime between start and end."""
    seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, seconds))


def money(x):
    return round(x, 2)


def coin_flips(n, chance):
    """A True/False column of length n; each value is True with the given chance."""
    return pd.Series([random.random() < chance for _ in range(n)])


def is_holiday_season(ts):
    return ts.month == 12 or (ts.month == 11 and ts.day >= 15)


# ---------------------------------------------------------------
# 1. Customers (CRM)
# ---------------------------------------------------------------
def make_customers():
    """Clean customers. Mess is added just before saving."""
    rows = []
    for i in range(1, NUM_CUSTOMERS + 1):
        # More people sign up in November and December (holiday shopping)
        while True:
            signup = random_date(START_DATE, END_DATE - timedelta(days=3))
            if signup.month in (11, 12) or random.random() < 0.6:
                break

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
            "signup_dt": signup,
            "acquisition_channel": random.choices(
                list(ACQUISITION_MIX), weights=list(ACQUISITION_MIX.values()))[0],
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
    twins = customers.sample(frac=0.03, random_state=SEED).copy()
    twins["customer_id"] = [f"C{NUM_CUSTOMERS + k:05d}" for k in range(1, len(twins) + 1)]
    twins["email"] = [random.choice([e.upper(), "  " + e + " ", e.capitalize()]) for e in twins["email"]]
    return pd.concat([customers, twins], ignore_index=True)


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
    """Returns (messy products for the CSV, clean category per product for the simulation)."""
    rows = []
    for i in range(1, NUM_PRODUCTS + 1):
        category = list(CATEGORIES)[(i - 1) % len(CATEGORIES)]     # even spread
        typical_price, names = CATEGORIES[category]
        price = money(max(4.99, random.lognormvariate(0, 0.4) * typical_price))
        # PATTERN 4: Clothing costs BrightCart more to buy, so it earns a thinner margin
        cost_share = random.uniform(0.55, 0.72) if category == "Clothing" else random.uniform(0.35, 0.60)
        rows.append({
            "product_id": f"P{i:04d}",
            "product_name": f"{fake.color_name()} {random.choice(names)}",
            "category": category,
            "unit_price": price,
            "unit_cost": money(price * cost_share),
            "is_active": random.random() > 0.08,
        })
    products = pd.DataFrame(rows)
    clean = products.copy()

    # MESS #5: category typed differently by different catalog editors
    variants = {"Home & Kitchen": "home and kitchen", "Electronics": "electronics ", "Beauty": "BEAUTY"}
    for right, wrong in variants.items():
        change = (products["category"] == right) & coin_flips(len(products), 0.25)
        products.loc[change, "category"] = wrong

    # MESS #6: 4% of products have no cost filled in -> profit margin can't be computed
    products.loc[coin_flips(len(products), 0.04), "unit_cost"] = None
    return products, clean


# ---------------------------------------------------------------
# 3. Orders and order items - simulated customer by customer
# ---------------------------------------------------------------
def make_one_order(customer, ts, is_first, products):
    """One order: items, money, delivery and status. Returns (order, items)."""
    chosen = random.sample(products, random.choices([1, 2, 3, 4], weights=[50, 30, 15, 5])[0])
    items = [{"product_id": p["product_id"], "unit_price": p["unit_price"],
              "quantity": random.choices([1, 2, 3], weights=[80, 15, 5])[0]} for p in chosen]
    categories = {p["category"] for p in chosen}

    subtotal = money(sum(it["quantity"] * it["unit_price"] for it in items))
    # Bigger and more frequent discounts during holiday promotions
    if is_holiday_season(ts):
        discount_rate = random.choice([0, 0.10, 0.20, 0.20])
    else:
        discount_rate = random.choice([0, 0, 0, 0, 0.10, 0.15, 0.20])
    discount = money(subtotal * discount_rate)
    shipping = 0.0 if subtotal >= 75 else 6.99
    tax = money((subtotal - discount) * 0.07)

    channel = random.choices(["web", "mobile_app", "marketplace"], weights=[0.55, 0.35, 0.10])[0]

    # Delivery: promised in 5 days. Late more often in the holiday rush and on the marketplace.
    late_chance = 0.10 + (0.15 if is_holiday_season(ts) else 0) + (0.08 if channel == "marketplace" else 0)
    is_late = random.random() < late_chance
    days_to_deliver = random.randint(6, 12) if is_late else random.randint(2, 5)
    delivered_at = ts + timedelta(days=days_to_deliver, hours=random.randint(-6, 6))

    # Status
    if ts > END_DATE - timedelta(days=4) and random.random() < 0.7:
        status = "pending"
    elif random.random() < 0.06:
        status = "cancelled"
    else:
        # PATTERN 4: Clothing is refunded far more often (wrong size). Late orders too.
        refund_chance = 0.05 + (0.14 if "Clothing" in categories else 0) + (0.08 if is_late else 0)
        status = "refunded" if random.random() < refund_chance else "completed"

    if status in ("pending", "cancelled") or delivered_at > END_DATE:
        delivered_at = None
        is_late = False if status == "cancelled" else is_late

    order = {
        "customer_id": customer["customer_id"],
        "order_ts": ts,
        "status": status,
        "channel": channel,
        "currency": "USD",
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "tax": tax,
        "total": money(subtotal - discount + shipping + tax),
        "promised_delivery_date": (ts + timedelta(days=5)).date(),
        "delivered_at": delivered_at,
        # helper fields used by the simulation only - removed before saving
        "sim_is_late": is_late and status != "cancelled",
        "sim_discount_rate": discount_rate,
        "sim_categories": categories,
        "sim_is_first": is_first,
    }
    return order, items


def make_orders_and_items(customers, product_catalog):
    products = product_catalog[["product_id", "unit_price", "category"]].to_dict("records")
    orders, items = [], []

    for customer in customers.to_dict("records"):
        ts = customer["signup_dt"] + timedelta(hours=random.randint(0, 72))
        repeat_chance = REPEAT_CHANCE[customer["acquisition_channel"]]
        is_first = True

        while ts <= END_DATE:
            order, order_items = make_one_order(customer, ts, is_first, products)
            key = len(orders)
            orders.append(order)
            for it in order_items:
                items.append({"_order_key": key, **it})

            # Will this customer come back? (the business patterns live here)
            if is_first and order["sim_discount_rate"] >= 0.20:
                repeat_chance *= DEAL_SEEKER_EFFECT           # PATTERN 3
            this_time = repeat_chance
            if order["sim_is_late"]:
                this_time *= LATE_DELIVERY_EFFECT              # PATTERN 2
            if order["status"] == "refunded":
                this_time *= REFUND_EFFECT
            if random.random() > this_time:
                break

            # Next order: on average about 6 weeks later, sooner before the holidays
            mean_gap = 20 if ts.month in (10, 11) else 45
            ts = ts + timedelta(days=3 + random.expovariate(1 / mean_gap), hours=random.randint(0, 23))
            is_first = False

    # Order numbers follow time, like a real system
    orders = pd.DataFrame(orders).sort_values("order_ts").reset_index()
    orders["order_id"] = [f"O{i:06d}" for i in range(1, len(orders) + 1)]
    key_to_id = dict(zip(orders["index"], orders["order_id"]))
    orders = orders.drop(columns="index")

    items = pd.DataFrame(items)
    items["order_id"] = items["_order_key"].map(key_to_id)
    items = items.sort_values(["order_id"]).reset_index(drop=True)
    items["order_item_id"] = [f"I{i:07d}" for i in range(1, len(items) + 1)]
    items = items[["order_item_id", "order_id", "product_id", "quantity", "unit_price"]]

    # MESS #8: 0.5% of items point to a product that was deleted from the catalog
    deleted = coin_flips(len(items), 0.005)
    items.loc[deleted, "product_id"] = [f"P{random.randint(9000, 9999)}" for _ in range(deleted.sum())]
    return orders, items


def mess_up_orders(orders):
    orders = orders[[c for c in orders.columns if not c.startswith("sim_")]].copy()

    # MESS #7: 2% of orders point to a customer who doesn't exist
    broken = coin_flips(len(orders), 0.02)
    orders.loc[broken, "customer_id"] = [f"C{random.randint(90000, 99999)}" for _ in range(broken.sum())]

    # MESS #9: status typed differently by different systems
    spellings = {
        "completed": ["completed", "Completed", "COMPLETE"],
        "cancelled": ["cancelled", "Canceled"],
        "refunded":  ["refunded", "Refunded"],
        "pending":   ["pending"],
    }
    orders["status"] = [random.choice(spellings[s]) for s in orders["status"]]

    # MESS #10: one-week incident - the marketplace partner changed its system and
    # sent amounts in CENTS from Sep 8 to Sep 14, 2026. The currency column still
    # says "USD", so only a test that checks the amounts themselves can catch it.
    money_cols = ["subtotal", "discount", "shipping", "tax", "total"]
    incident = (
        (orders["channel"] == "marketplace")
        & (orders["order_ts"] >= "2026-09-08")
        & (orders["order_ts"] < "2026-09-15")
    )
    orders.loc[incident, money_cols] = (orders.loc[incident, money_cols] * 100).round(0)

    # MESS #11: 1% of orders were loaded twice
    double_loaded = orders.sample(frac=0.01, random_state=SEED)
    orders = pd.concat([orders, double_loaded]).sort_values("order_ts").reset_index(drop=True)
    orders["order_ts"] = orders["order_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    orders["delivered_at"] = pd.to_datetime(orders["delivered_at"]).dt.strftime("%Y-%m-%d %H:%M:%S")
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
            refund_ts = (o.delivered_at if pd.notna(o.delivered_at) else ts) + timedelta(days=random.randint(1, 14))
            add(o.order_id, refund_ts, method, o.total, "refunded")

    return pd.DataFrame(rows)


# ---------------------------------------------------------------
# 5. Marketing spend (ad platforms)
# ---------------------------------------------------------------
def make_marketing_spend(customers):
    """Daily spend per paid channel = customers won that day x cost per customer (+ noise)."""
    customers = customers.assign(day=customers["signup_dt"].dt.strftime("%Y-%m-%d"))
    won = customers.groupby(["day", "acquisition_channel"]).size()

    rows = []
    day = START_DATE
    while day <= END_DATE:
        d = day.strftime("%Y-%m-%d")
        for channel, cpa in COST_PER_CUSTOMER.items():
            n_won = won.get((d, channel), 0)
            always_on = {"google_ads": 60, "meta_ads": 45, "tiktok_ads": 20, "email": 5}[channel]
            spend = money(always_on + n_won * cpa * random.uniform(0.8, 1.2))
            impressions = int(spend * random.uniform(80, 140))
            rows.append({
                "date": d,
                "channel": channel,
                "campaign_name": f"{channel}_{'holiday' if is_holiday_season(day) else 'always_on'}_{day.year}",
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
# 6. Support tickets (help desk) - created by what happened to each order
# ---------------------------------------------------------------
def make_support_tickets(orders, customers):
    emails = customers.set_index("customer_id")["email"]
    rows = []

    for o in orders.itertuples():
        reasons = []
        if o.sim_is_late and random.random() < 0.45:
            reasons.append("late_delivery")
        if o.status == "refunded" and random.random() < 0.50:
            reasons.append("refund_request")
        if "Electronics" in o.sim_categories and random.random() < 0.04:
            reasons.append("damaged_item")
        if random.random() < 0.015:
            reasons.append("wrong_item")
        if random.random() < 0.008:
            reasons.append(random.choice(["account_issue", "other"]))

        for reason in reasons:
            base = o.delivered_at if pd.notna(o.delivered_at) else o.order_ts + timedelta(days=6)
            created = base + timedelta(hours=random.randint(1, 96))
            priority = random.choices(["low", "medium", "high"], weights=[0.5, 0.35, 0.15])[0]
            resolved = created + timedelta(hours=random.lognormvariate(3, 1))
            if reason == "late_delivery":
                score = random.choice([1, 1, 2, 2, 3])
            else:
                score = random.choice([2, 3, 4, 4, 5, 5])

            # MESS #18: the help desk stores the customer's EMAIL, not their ID,
            # and 20% are typed with different capital letters
            email = emails[o.customer_id]
            if random.random() < 0.20:
                email = email.title()

            if random.random() < 0.06 or resolved > END_DATE:
                resolved_text = None             # still open
            elif random.random() < 0.01:
                # MESS #19: a clock bug - resolved BEFORE it was created
                resolved_text = (created - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")
            else:
                resolved_text = resolved.strftime("%Y-%m-%d %H:%M:%S")

            if created > END_DATE:
                continue
            rows.append({
                "order_id": None if random.random() < 0.10 else o.order_id,   # some customers skip it
                "customer_email": email,
                "created_at": created,
                "resolved_at": resolved_text,
                "reason": reason,
                "priority": priority,
                # Only about 40% of customers answer the satisfaction survey
                "satisfaction_score": score if random.random() < 0.40 else None,
            })

    tickets = pd.DataFrame(rows).sort_values("created_at").reset_index(drop=True)
    tickets.insert(0, "ticket_id", [f"T{i:06d}" for i in range(1, len(tickets) + 1)])
    tickets["created_at"] = tickets["created_at"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return tickets


# ---------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------
def save(df, name):
    df.to_csv(OUTPUT_DIR / name, index=False)
    print(f"{name:<22}{len(df):>9,} rows")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    customers = make_customers()
    products, clean_products = make_products()
    orders, items = make_orders_and_items(customers, clean_products)
    payments = make_payments(orders)
    tickets = make_support_tickets(orders, customers)

    save(mess_up_customers(customers), "customers.csv")
    save(products, "products.csv")
    save(mess_up_orders(orders), "orders.csv")
    save(items, "order_items.csv")
    save(payments, "payments.csv")
    save(make_marketing_spend(customers), "marketing_spend.csv")
    save(tickets, "support_tickets.csv")

    print(f"\nSaved to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
