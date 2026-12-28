"""Read-only SQLite cross-check for the synthetic retail history. Money is in minor units."""

import sqlite3
import statistics
import sys
from contextlib import closing
from pathlib import Path


def expect(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def reconcile(db):
    expect("foreign keys", db.execute("PRAGMA foreign_key_check").fetchall(), [])
    expect("order, line, credit counts", db.execute("""
        SELECT (SELECT COUNT(*) FROM sales_order_data), (SELECT COUNT(*) FROM sales_line_data),
               (SELECT COUNT(*) FROM return_credit_data)
    """).fetchone(), (20, 30, 4))
    expect("line arithmetic", db.execute("""
        SELECT id FROM sales_line_data
        WHERE quantity <= 0 OR unit_price_minor < 0 OR discount_minor < 0
           OR line_amount_minor < 0 OR unit_cost_minor < 0
           OR line_amount_minor IS NOT quantity * unit_price_minor - discount_minor
    """).fetchall(), [])
    expect("order revenue and cost", db.execute("""
        SELECT o.order_number FROM sales_order_data o
        LEFT JOIN sales_line_data l ON l.sales_order = o.id
        GROUP BY o.id
        HAVING o.total_minor IS NOT COALESCE(SUM(l.line_amount_minor), 0)
            OR o.cost_minor IS NOT COALESCE(SUM(l.quantity * l.unit_cost_minor), 0)
    """).fetchall(), [])
    expect("settled returns per line", db.execute("""
        SELECT l.id FROM return_credit_data c
        JOIN refund_status_data r ON r.id = c.refund_status
        JOIN sales_line_data l ON l.id = c.sales_line
        JOIN sales_order_data o ON o.id = l.sales_order
        WHERE r.code = 'SETTLED'
        GROUP BY l.id
        HAVING MIN(c.returned_units) <= 0 OR MIN(c.refund_minor) < 0 OR MIN(c.recovered_cost_minor) < 0
            OR MIN(c.credit_date) < o.business_date
            OR MAX(c.recovered_cost_minor - c.returned_units * l.unit_cost_minor) > 0
            OR SUM(c.returned_units) > l.quantity
            OR SUM(c.refund_minor) > l.line_amount_minor
            OR SUM(c.recovered_cost_minor) > l.unit_cost_minor * SUM(c.returned_units)
    """).fetchall(), [])


def stores(db):
    rows = db.execute("""
        SELECT r.region_code, s.store_code, s.floor_sqm
        FROM retail_store_data s JOIN sales_region_data r ON r.id = s.sales_region
        ORDER BY s.store_code
    """).fetchall()
    expect("store network", rows, [("EAST", f"E{i}", 800) for i in range(1, 5)] + [("WEST", "W1", 100)])
    sizes = [size for _, _, size in rows]
    regional_means = [statistics.mean(size for code, _, size in rows if code == region)
                      for region in ("EAST", "WEST")]
    expect("mean per store and mean per region", (statistics.mean(sizes), statistics.mean(regional_means)),
           (660, 450))
    expect("population and sample variance", (statistics.pvariance(sizes), statistics.variance(sizes)),
           (78400, 98000))


def september(db):
    orders = db.execute("""
        SELECT o.order_number, COUNT(l.id), SUM(l.line_amount_minor),
               COUNT(CASE WHEN l.quantity >= 3 THEN 1 END),
               SUM(CASE WHEN l.quantity >= 3 THEN l.line_amount_minor END)
        FROM sales_order_data o LEFT JOIN sales_line_data l ON l.sales_order = o.id
        WHERE o.business_date >= '2026-09-01' AND o.business_date < '2026-10-01'
          AND o.currency_code = 'CNY'
        GROUP BY o.id ORDER BY o.order_number
    """).fetchall()
    expect("conditional sums", orders, [
        ("ORD-1001", 2, 3850, 1, 1350), ("ORD-1002", 2, 3850, 1, 1350),
        ("ORD-1003", 2, 3850, 1, 1350), ("ORD-1004", 0, None, 0, None),
        ("ORD-1005", 1, 0, 0, None),
    ])


def october(db):
    cohort = """
        WITH orders AS (
            SELECT o.*, s.code AS status, ch.code AS channel
            FROM sales_order_data o
            JOIN order_status_data s ON s.id = o.order_status
            JOIN sales_channel_data ch ON ch.id = o.sales_channel
            WHERE o.business_date >= '2026-10-01' AND o.business_date < '2026-11-01'
              AND o.currency_code = 'CNY'
        )
    """
    expect("online page", db.execute(cohort + """
        SELECT order_number, total_minor FROM orders WHERE channel = 'ONLINE'
        ORDER BY business_date DESC, id DESC LIMIT 1 OFFSET 1
    """).fetchall(), [("SO-002", 20000)])
    expect("online groups", db.execute(cohort + """
        SELECT status, COUNT(*), SUM(total_minor) FROM orders WHERE channel = 'ONLINE'
        GROUP BY status ORDER BY status
    """).fetchall(), [("DRAFT", 1, 10000), ("PAID", 2, 50000)])
    # Deliberately wrong: the JOIN repeats each order amount for each sales line.
    expect("wrong JOIN control", db.execute(cohort + """
        SELECT COUNT(*), SUM(o.total_minor) FROM orders o
        JOIN sales_line_data l ON l.sales_order = o.id
        WHERE o.status = 'PAID' AND o.channel = 'ONLINE'
    """).fetchone(), (10, 250000))
    sales, cost = db.execute(cohort + """
        SELECT SUM(total_minor), SUM(cost_minor) FROM orders WHERE status = 'PAID'
    """).fetchone()
    expect("paid sales and cost", (sales, cost), (180000, 140400))
    expect("paid buyers across stores", db.execute(cohort + """
        SELECT COUNT(DISTINCT member_account) FROM orders WHERE status = 'PAID'
    """).fetchone(), (2,))
    expect("paid sales, costs and buyers by store", db.execute(cohort + """
        SELECT s.store_code, SUM(o.total_minor), SUM(o.cost_minor), COUNT(DISTINCT o.member_account)
        FROM orders o JOIN retail_store_data s ON s.id = o.retail_store
        WHERE o.status = 'PAID' GROUP BY s.store_code ORDER BY s.store_code
    """).fetchall(), [("E1", 20000, 12000, 1), ("E2", 120000, 104400, 2), ("W1", 40000, 24000, 1)])
    expect("credit status, date, original sale and item", db.execute(cohort + """
        SELECT c.credit_number, r.code, c.credit_date, s.store_code, o.order_number,
               p.category_code, i.sku_code, c.returned_units, c.refund_minor, c.recovered_cost_minor
        FROM return_credit_data c
        JOIN refund_status_data r ON r.id = c.refund_status
        JOIN sales_line_data l ON l.id = c.sales_line
        JOIN orders o ON o.id = l.sales_order
        JOIN retail_store_data s ON s.id = o.retail_store
        JOIN stock_item_data i ON i.id = l.stock_item
        JOIN product_category_data p ON p.id = i.product_category
        WHERE o.status = 'PAID' ORDER BY c.credit_number
    """).fetchall(), [
        ("RC-0001", "SETTLED",   "2026-10-15", "E1", "SO-002", "APPAREL", "SKU-003", 1, 3000, 1800),
        ("RC-0002", "REQUESTED", "2026-10-16", "E1", "SO-002", "APPAREL", "SKU-002", 1, 2000, 0),
        ("RC-0003", "SETTLED",   "2026-10-20", "E2", "SO-004", "GEAR",    "SKU-005", 6, 30000, 0),
        ("RC-0004", "SETTLED",   "2026-11-05", "E1", "SO-002", "APPAREL", "SKU-003", 1, 3000, 1800),
    ])
    for cutoff, expected in [
        ("2026-10-31", (33000, 1800, 147000, 8400)),
        ("2026-11-05", (36000, 3600, 144000, 7200)),
    ]:
        refunds, recovered = db.execute(cohort + """
            SELECT SUM(c.refund_minor), SUM(c.recovered_cost_minor)
            FROM return_credit_data c
            JOIN refund_status_data r ON r.id = c.refund_status
            JOIN sales_line_data l ON l.id = c.sales_line
            JOIN orders o ON o.id = l.sales_order
            WHERE o.status = 'PAID' AND r.code = 'SETTLED' AND c.credit_date <= ?
        """, (cutoff,)).fetchone()
        net = sales - refunds
        expect(f"refunds, recovered cost, net sales, gross profit through {cutoff}",
               (refunds, recovered, net, net - (cost - recovered)), expected)


def november(db):
    rows = db.execute("""
        SELECT o.order_number, s.code, o.total_minor FROM sales_order_data o
        JOIN order_status_data s ON s.id = o.order_status
        JOIN member_account_data a ON a.id = o.member_account
        WHERE o.business_date >= '2026-11-01' AND o.business_date < '2026-12-01'
          AND a.member_code = 'BUYER-EXPORT' AND o.currency_code = 'USD'
        ORDER BY o.id
    """).fetchall()

    def summary(orders):
        return len(orders), sum(amount for _, _, amount in orders)

    expect("export total", summary(rows), (8, 35350))
    expect("draft orders", summary([row for row in rows if row[1] == "DRAFT"]), (3, 11850))
    expect("confirmed orders", summary([row for row in rows if row[1] == "CONFIRMED"]), (2, 10400))
    expect("first page", summary(rows[:3]), (3, 13100))
    cancelled = [row for row in rows if row[1] == "CANCELLED"]
    expect("cancelled orders", summary(cancelled), (3, 13100))
    expect("first page and cancellations", [number for number, _, _ in rows[:3] + cancelled],
           [f"ORD-EXPORT-{i:04d}" for i in (1, 2, 3, 7, 8, 9)])
    qualifying = [row for row in rows if row[2] >= 5000]
    expect("USD 50 threshold", summary(qualifying), (3, 15600))
    expect("USD 50 matching groups", [row[1] for row in qualifying],
           ["CONFIRMED", "CONFIRMED", "CANCELLED"])


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 -B check_store.py /path/to/results.sqlite")
    uri = Path(sys.argv[1]).resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only = ON")
        db.execute("BEGIN")
        reconcile(db)
        stores(db)
        september(db)
        october(db)
        november(db)
    print("PASS SQLite: line and return limits, store statistics, conditional sums, "
          "order totals, wrong JOIN control, gross profit and export reconciliation")


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, ValueError) as error:
        raise SystemExit(f"FAIL SQLite: {error}") from error
