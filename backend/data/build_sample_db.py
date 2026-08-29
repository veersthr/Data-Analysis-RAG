"""One-off script to generate data/sample.db with fake analytics data.

Run manually: python build_sample_db.py
Not part of the runtime app - this is a dev fixture generator.
"""
import sqlite3
import random
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "sample.db"

REGIONS = ["East", "West", "North", "South"]
CATEGORIES = ["Electronics", "Home & Kitchen", "Apparel", "Sports", "Books"]

random.seed(42)


def build():
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            region TEXT NOT NULL,
            signup_date TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            unit_price REAL NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            order_date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        )
    """)

    cur.execute("""
        CREATE TABLE order_items (
            order_item_id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (product_id) REFERENCES products(product_id)
        )
    """)

    # customers
    customers = []
    for i in range(1, 61):
        region = REGIONS[i % len(REGIONS)]
        signup = date(2024, 1, 1) + timedelta(days=random.randint(0, 500))
        customers.append((i, f"Customer {i}", f"customer{i}@example.com", region, signup.isoformat()))
    cur.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers)

    # products
    products = []
    for i in range(1, 21):
        category = CATEGORIES[i % len(CATEGORIES)]
        price = round(random.uniform(9.99, 299.99), 2)
        products.append((i, f"Product {i}", category, price))
    cur.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)

    # orders + order_items
    # Deliberately shrink East region order volume in the most recent month
    # to give the sample data a realistic "revenue drop in East" story.
    today = date(2026, 8, 29)
    last_month_start = date(2026, 7, 29)

    orders = []
    order_items = []
    order_id = 1
    item_id = 1

    for day_offset in range(180):
        order_date = today - timedelta(days=day_offset)
        num_orders_today = random.randint(2, 6)
        for _ in range(num_orders_today):
            customer = random.choice(customers)
            region = customer[3]

            # East region: reduce order frequency in the most recent 30 days
            if region == "East" and order_date >= last_month_start:
                if random.random() < 0.7:
                    continue

            status = random.choices(
                ["completed", "completed", "completed", "cancelled", "refunded"],
                weights=[70, 10, 10, 5, 5],
            )[0]
            orders.append((order_id, customer[0], order_date.isoformat(), status))

            num_items = random.randint(1, 3)
            for _ in range(num_items):
                product = random.choice(products)
                qty = random.randint(1, 4)
                order_items.append((item_id, order_id, product[0], qty, product[3]))
                item_id += 1

            order_id += 1

    cur.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", orders)
    cur.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", order_items)

    conn.commit()
    conn.close()
    print(f"Built {DB_PATH} with {len(customers)} customers, {len(products)} products, "
          f"{len(orders)} orders, {len(order_items)} order_items.")


if __name__ == "__main__":
    build()
