"""Independent read-only SQLite acceptance; all checks survive python -O."""
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3


def require(value, message):
    if not value:
        raise RuntimeError(message)


def check(database, phase, fixture):
    database=Path(database).resolve()
    require(database.is_file(), "Application did not create the database")
    with sqlite3.connect(database.as_uri()+"?mode=ro",uri=True) as connection:
        connection.row_factory=sqlite3.Row
        require(connection.execute("PRAGMA integrity_check").fetchone()[0]=="ok","SQLite integrity failed")
        require(not connection.execute("PRAGMA foreign_key_check").fetchall(),"Foreign key violation")
        def rows(table):
            # Fixed schema names, never external query input.
            return [dict(row) for row in connection.execute('SELECT * FROM "'+table+'" ORDER BY id')]
        roots,statuses,orders,items=[rows(table) for table in ["commerce_platform_data","order_status_data","customer_order_data","order_item_data"]]
    require(len(roots)==1 and roots[0]["id"]==1 and roots[0]["version"]==1,"Root identity/version/count")
    require(roots[0]["name"]==fixture["platform"]["name"],"Root business value")
    require(len(statuses)==3,"Status count")
    for row,expected in zip(statuses,[(1001,"Draft","DRAFT",1,"#9CA3AF",0),(1002,"Confirmed","CONFIRMED",2,"#398DE8",100),(1003,"Cancelled","CANCELLED",3,"#DC2626",0)]):
        id,name,code,display,color,progress=expected
        require((row["id"],row["name"],row["code"],row["commerce_platform"],row["version"],row["color"])==(id,name,code,1,1,color),"Constant values/relations/version")
        require(Decimal(str(row["display_order"]))==Decimal(display) and Decimal(str(row["progress"]))==Decimal(progress),"Exact constant numeric values")
    expected=[] if phase=="bootstrap" else fixture["orders"]
    require(len(orders)==len(expected),"Order count")
    require(len(items)==sum(len(o["items"]) for o in expected),"Item count")
    by_number={row["order_number"]:row for row in orders};require(len(by_number)==len(orders),"Duplicate Order number")
    for data in expected:
        row=by_number[data["order_number"]];first=data["order_number"]=="ORD-2026-1001"
        edited=first and phase=="edited";stale=first and phase=="stale-order"
        require(row["id"]>0 and row["version"]==(2 if edited or stale else 1),"Order identity/version")
        require(row["commerce_platform"]==1 and row["order_status"]==1001,"Order relations")
        for field in ["order_number","buyer_reference","currency_code"]:
            require(row[field]==data[field],"Order "+field)
        require(row["order_note"]==("Reviewed winner" if stale else data["order_note"]),"Note value/NULL/empty/winner")
        require(row["total_minor"]==(5100 if edited else data["total_minor"]),"Order total")
        children=[i for i in items if i["customer_order"]==row["id"]];require(len(children)==len(data["items"]),"Complete child population")
        by_sku={child["sku_code"]:child for child in children};require(len(by_sku)==len(children),"Duplicate SKU in Order")
        for line in data["items"]:
            child=by_sku[line["sku_code"]];target=line["sku_code"]=="SKU-NOTEBOOK";changed=edited and target;winner=first and target and phase=="rollback-probe"
            require(child["id"]>0 and child["version"]==(2 if changed or winner else 1),"Item identity/version")
            require(child["product_name"]==("Notebook (concurrent winner)" if winner else line["product_name"]),"Item product name/winner")
            require(child["quantity"]==(3 if changed else line["quantity"]),"Item quantity")
            require(child["unit_price_minor"]==line["unit_price_minor"],"Item price")
            require(child["line_total_minor"]==(3750 if changed else line["line_total_minor"]),"Item total")
        require(row["total_minor"]==sum(child["line_total_minor"] for child in children),"Complete Order arithmetic")
    require(all(any(order["id"]==item["customer_order"] for order in orders) for item in items),"Orphan item")
    for row in roots+orders+items:
        for field in ["create_time","update_time"]:
            require(type(row[field]) is int and row[field] > 0,"Expected the published SQLite Unix-millisecond timestamp")
            datetime.fromtimestamp(row[field] / 1000, tz=timezone.utc)
        require(row["create_time"] <= row["update_time"], "Timestamp order")
    return {"roots":roots,"statuses":statuses,"orders":orders,"items":items}


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("database",type=Path);parser.add_argument("phase",choices=["bootstrap","seed","edited","stale-order","rollback-probe"]);parser.add_argument("--fixture",type=Path,default=Path(__file__).with_name("fixture.json"));args=parser.parse_args()
    print(json.dumps(check(args.database,args.phase,json.loads(args.fixture.read_text())),sort_keys=True))
