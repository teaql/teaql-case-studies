"""Cross-check the Java dashboard against October 2026 CNY order headers in read-only SQLite."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


def expected_buckets(db):
    rows = db.execute("""
        SELECT s.store_code, st.code, ch.code, m.member_code, o.business_date, o.total_minor
        FROM sales_order_data o
        JOIN retail_store_data s ON s.id = o.retail_store
        JOIN order_status_data st ON st.id = o.order_status
        JOIN sales_channel_data ch ON ch.id = o.sales_channel
        JOIN member_account_data m ON m.id = o.member_account
        WHERE o.business_date >= '2026-10-01' AND o.business_date < '2026-11-01'
          AND o.currency_code = 'CNY'
    """)
    buckets = {}
    for store, status, channel, member, day, amount in rows:
        dimensions = {"byStatus": status}
        if status == "PAID":
            dimensions.update(byChannel=channel, byMember=member, byDay=day)
        for name, value in dimensions.items():
            key = (store, name, value)
            count, total = buckets.get(key, (0, 0))
            buckets[key] = (count + 1, total + amount)
    return buckets


def read_report(path, labels):
    stores, buckets = set(), {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        fields = line.split("\t")
        if fields[0] == "STORE":
            if len(fields) != 2 or fields[1] in stores:
                raise ValueError(f"Invalid or duplicate STORE on line {number}")
            stores.add(fields[1])
        elif fields[0] == "BUCKET":
            if len(fields) != 6:
                raise ValueError(f"Invalid BUCKET on line {number}")
            store, alias, raw = fields[1:4]
            # Direct grouping returns IDs. A roll-up already returns business codes.
            label = raw if labels is None or alias == "byDay" else labels[alias][raw]
            key = store, alias, label
            if key in buckets:
                raise ValueError(f"Invalid or duplicate BUCKET on line {number}")
            buckets[key] = (int(fields[4]), int(fields[5]))
    return stores, buckets


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("db", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--rollup", action="store_true", help="Expect business codes from rollUpTo")
    args = parser.parse_args()
    uri = args.db.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only = ON")
        db.execute("BEGIN")
        labels = None if args.rollup else {
            "byStatus": dict(db.execute("SELECT CAST(id AS TEXT), code FROM order_status_data")),
            "byChannel": dict(db.execute("SELECT CAST(id AS TEXT), code FROM sales_channel_data")),
            "byMember": dict(db.execute("SELECT CAST(id AS TEXT), member_code FROM member_account_data")),
        }
        stores, actual = read_report(args.report, labels)
        codes = [row[0] for row in db.execute("SELECT store_code FROM retail_store_data ORDER BY store_code")]
        expected = expected_buckets(db)
    if codes != ["E1", "E2", "E3", "E4", "W1"] or sorted(stores) != codes:
        raise ValueError(f"Expected all five stores, got SQLite {codes} and Java {sorted(stores)}")
    if len(expected) != 16 or {key[0] for key in expected} != {"E1", "E2", "W1"}:
        raise ValueError("Expected 16 October groups across E1, E2 and W1")
    for key in sorted(expected.keys() | actual.keys()):
        if actual.get(key) != expected.get(key):
            raise ValueError(f"{key}: expected {expected.get(key)}, got {actual.get(key)}")
    for store in sorted(stores):
        for alias in ("byStatus", "byChannel", "byMember", "byDay"):
            values = [f"{key}={amount}" for (code, view, key), (_, amount) in sorted(actual.items())
                      if code == store and view == alias]
            if values:
                print(store, alias, " ".join(values), "fen")
    print(f"PASS SQLite dashboard: {len(stores)} stores, {len(expected)} buckets, "
          "counts and amounts by status, channel, member and day")


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, ValueError, KeyError) as error:
        raise SystemExit(f"FAIL SQLite dashboard: {error}") from error
