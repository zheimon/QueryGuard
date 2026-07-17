# Copyright 2026 Anish Kumar Thakur (CSE25-IIITM)
# SPDX-License-Identifier: Apache-2.0
"""
Phase 1 — Synthetic company database.

Builds a small, realistic e-commerce SaaS database in SQLite with FAKE data
(no real PII). Deterministic (seed=42) so results are reproducible. Includes
PII columns (email, phone, address) on purpose — the governance layer (Phase 4)
must protect them.

Run:  python data/seed_db.py
"""

import os
import random
import sqlite3
from datetime import datetime, timedelta

SEED = 42
DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "company.db"))

# Row counts are configurable. Defaults keep the demo fast + tests deterministic.
#   SEED_SCALE=large  -> company scale (5k customers, 50k orders, ~125k line items)
#   or set SEED_CUSTOMERS / SEED_ORDERS / SEED_PRODUCTS / SEED_TICKETS individually.
if os.environ.get("SEED_SCALE", "").lower() == "large":
    N_CUSTOMERS, N_PRODUCTS, N_ORDERS, N_TICKETS = 5000, 200, 50000, 8000
else:
    N_CUSTOMERS = int(os.environ.get("SEED_CUSTOMERS", 200))
    N_PRODUCTS = int(os.environ.get("SEED_PRODUCTS", 30))
    N_ORDERS = int(os.environ.get("SEED_ORDERS", 900))
    N_TICKETS = int(os.environ.get("SEED_TICKETS", 250))

FIRST = ["Aarav", "Diya", "Vihaan", "Ananya", "Kabir", "Isha", "Reyansh", "Sara",
         "Arjun", "Myra", "Liam", "Emma", "Noah", "Olivia", "Ethan", "Sofia"]
LAST = ["Sharma", "Verma", "Iyer", "Nair", "Khan", "Reddy", "Bose", "Mehta",
        "Smith", "Johnson", "Garcia", "Chen", "Muller", "Rossi"]
CITIES = [("Delhi", "India"), ("Mumbai", "India"), ("Bengaluru", "India"),
          ("Pune", "India"), ("London", "UK"), ("Berlin", "Germany"),
          ("Austin", "USA"), ("Toronto", "Canada")]
SEGMENTS = ["free", "pro", "enterprise"]
CATEGORIES = ["Electronics", "Software", "Books", "Home", "Apparel"]
TICKET_SUBJECTS = ["Login issue", "Refund request", "Bug report",
                   "Feature request", "Billing question", "Shipping delay"]
STATUSES = ["completed", "pending", "cancelled", "refunded"]
PRIORITIES = ["low", "medium", "high", "urgent"]


def build():
    random.seed(SEED)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.executescript("""
    CREATE TABLE customers (
        id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
        city TEXT, country TEXT, segment TEXT, created_at TEXT
    );
    CREATE TABLE products (
        id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL
    );
    CREATE TABLE orders (
        id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT,
        status TEXT, total_amount REAL,
        FOREIGN KEY (customer_id) REFERENCES customers(id)
    );
    CREATE TABLE order_items (
        id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER,
        quantity INTEGER, unit_price REAL,
        FOREIGN KEY (order_id) REFERENCES orders(id),
        FOREIGN KEY (product_id) REFERENCES products(id)
    );
    CREATE TABLE support_tickets (
        id INTEGER PRIMARY KEY, customer_id INTEGER, subject TEXT,
        status TEXT, priority TEXT, created_at TEXT,
        FOREIGN KEY (customer_id) REFERENCES customers(id)
    );
    """)

    base = datetime(2025, 1, 1)

    # customers (with fake PII)
    customers = []
    for i in range(1, N_CUSTOMERS + 1):
        fn, ln = random.choice(FIRST), random.choice(LAST)
        city, country = random.choice(CITIES)
        email = f"{fn.lower()}.{ln.lower()}{i}@example.com"
        phone = f"+91-9{random.randint(100000000, 999999999)}"
        created = base + timedelta(days=random.randint(0, 300))
        customers.append((i, f"{fn} {ln}", email, phone, city, country,
                          random.choice(SEGMENTS), created.date().isoformat()))
    cur.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?)", customers)

    # products
    products = []
    for i in range(1, N_PRODUCTS + 1):
        cat = random.choice(CATEGORIES)
        products.append((i, f"{cat} Item {i}", cat, round(random.uniform(5, 500), 2)))
    cur.executemany("INSERT INTO products VALUES (?,?,?,?)", products)

    # orders + items
    orders, items = [], []
    oid, iid = 0, 0
    for _ in range(N_ORDERS):
        oid += 1
        cust = random.randint(1, N_CUSTOMERS)
        odate = base + timedelta(days=random.randint(0, 330))
        n_items = random.randint(1, 4)
        total = 0.0
        for _ in range(n_items):
            iid += 1
            p = random.choice(products)
            qty = random.randint(1, 5)
            total += p[3] * qty
            items.append((iid, oid, p[0], qty, p[3]))
        orders.append((oid, cust, odate.date().isoformat(),
                       random.choice(STATUSES), round(total, 2)))
    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", orders)
    cur.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", items)

    # support tickets
    tickets = []
    for i in range(1, N_TICKETS + 1):
        cust = random.randint(1, N_CUSTOMERS)
        cdate = base + timedelta(days=random.randint(0, 330))
        tickets.append((i, cust, random.choice(TICKET_SUBJECTS),
                        random.choice(["open", "closed", "pending"]),
                        random.choice(PRIORITIES), cdate.date().isoformat()))
    cur.executemany("INSERT INTO support_tickets VALUES (?,?,?,?,?,?)", tickets)

    con.commit()
    counts = {t: cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ["customers", "products", "orders", "order_items", "support_tickets"]}
    con.close()
    return counts


if __name__ == "__main__":
    counts = build()
    print(f"Built {DB_PATH}")
    for t, c in counts.items():
        print(f"  {t:16} {c:>5} rows")
