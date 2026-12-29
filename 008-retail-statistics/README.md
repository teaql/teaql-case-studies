# 008 — Retail analytics with TeaQL Java and SQLite

Store E2 sold CNY 1,200 in October, twice as much as the other stores combined. It also lost CNY 144 on merchandise. Run this case to find the order, item and return behind the loss, then move the reporting date forward five days.

[Model](model.xml) · [Sales and returns](RetailSeed.java) · [Queries](RetailReports.java) · [Assertions](ReportChecks.java) · [Run receipt](verification-2026-12-29.json)

**Follow-up** · [One query, four order summaries with `statsFrom`](stats-from.md) returns a status distribution, paid sales by channel, spend by member and daily totals on each store. Run `python3 -B verify_stats_from.py` in this directory. [Group by ID](StoreDashboard.java) · [Group by business code with `rollUpTo`](NestedStoreDashboard.java) · [Separate receipt](verification-2026-12-29.stats-from.json)

## Problem and source

A buyer is deciding whether to reorder a day pack. The store report shows strong sales, but six returned packs could not go back into inventory. To measure the loss we need both the refund to the customer and the amount of inventory cost recovered.

All inputs are synthetic. [RetailSeed](RetailSeed.java) creates two regions, five stores, four members, three categories, eight SKUs, 20 orders, 30 sales lines and four return records. The September baskets and November export exercise different reporting questions using the same model.

## Run

Use JDK 21, Maven 3.9 and Python 3.10 or later with its standard `sqlite3` module. Set `JAVA_HOME` to a full JDK. From the repository root run the following commands.

```sh
cd 008-retail-statistics
python3 -B verify.py
```

The first build may download Maven dependencies. With the dependencies cached you can use `python3 -B verify.py --offline`. No generator, separate database server or sibling repository is required.

[verify.py](verify.py) checks the model and [generated source archive](java-app-console.zip), places the four editable Java files in their package and builds both modules with [Maven](pom.xml). [RetailDemo](RetailDemo.java) opens SQLite in two separate JVMs. The first creates the schema and saves the transactions. The second reopens the file, runs the reports and checks their results. A [read-only SQL cross-check](check_store.py) independently verifies the stored rows. The runner removes its temporary workspace, including the database, on exit.

Look for the following lines. One yuan is 100 fen.

```text
E1 net sales = 17000 fen, gross profit = 6800 fen
E2 net sales = 90000 fen, gross profit = -14400 fen
W1 net sales = 40000 fen, gross profit = 16000 fen
```

After the return details, the final comparison shows how the cutoff affects the same sales.

```text
October gross profit (fen)  Oct 31 = 8400  Nov 5 = 7200
PASS report
```

## Design

The [KSML model](model.xml) describes four parts of one retail business. The arrows below follow references from the object being queried to its parent.

```text
RetailStore   -> SalesRegion -> RetailGroup
MemberAccount -> RetailGroup
StockItem     -> ProductCategory -> RetailGroup
SalesOrder    -> RetailStore, MemberAccount, SalesChannel, OrderStatus
SalesLine     -> SalesOrder, StockItem
ReturnCredit  -> SalesLine, RefundStatus
```

A member belongs to the chain and can shop at several stores. A line records the quantity, selling price, whole-line discount and unit cost at the time of sale. Its order stores the sum of the discounted lines and their original cost. A return points to one line. Two partial returns can refer to that same line.

### Calculate gross profit for a sales month

Start in [ReportChecks.performance](ReportChecks.java). Keep the month and currency fixed and move only the cutoff.

```java
var close = reports.performance(OCTOBER, "CNY", OCTOBER.atEndOfMonth());
```

[RetailReports.performance](RetailReports.java) sums the original sales and costs once per paid order. It groups them by the selling store and counts distinct members within each store.

```java
var sales = paid.copy().sumTotalMinorAs("sales").sumCostMinorAs("cost")
        .countDistinctMemberAccountAs("buyers").limit(101);
sales.rollUpToRetailStore().groupByStoreCodeAs("store").limit(101)
        .comment("Attribute paid orders to the selling store");
```

It then sums settled refunds and recoverable cost from `ReturnCredit`. This path groups a credit by the store on its original order. The sale date sets the reporting month. The settlement date controls whether the credit is visible yet.

```java
var credits = Q.returnCreditsWithMinimalFields().withRefundStatusIsSettled()
        .withCreditDateLessThanOrEqualTo(through)
        .sumRefundMinorAs("refund").sumRecoveredCostMinorAs("recovered").limit(101);
var lines = credits.rollUpToSalesLine();
var orders = lines.rollUpToSalesOrder();
orders.withOrderStatusIsPaid().withCurrencyCodeIs(currency)
        .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
        .withBusinessDateBefore(month.plusMonths(1).atDay(1));
orders.rollUpToRetailStore().groupByStoreCodeAs("store").limit(101)
        .comment("Use the original selling store for each refund");
```

The application matches the two results by store code. A selling store with no credit keeps its full sales and cost. It computes **gross profit = sales − refunds − (original cost − recovered cost)**. The two aggregations prevent one order amount from being counted once per return.

### Trace the loss

`settledDetails` follows each credit to the order and the SKU. For E2, `RC-0003` points to `SO-004` and `SKU-005`. The store sold 18 packs at CNY 50 each with a unit cost of CNY 48. The initial gross profit was CNY 36. Refunding six damaged packs cost CNY 300, with zero inventory value recovered. That left a loss of CNY 264 on the line. The other paid order contributed CNY 120, leaving E2 at **−144**.

For E1, the customer returned two shirts from one line on different dates. Each refund was CNY 30 and each shirt restored CNY 18 of inventory cost. The second refund on November 5 therefore reduces October's gross profit by another CNY 12. The pending cap claim `RC-0002` never enters either total.

### Reconcile the other four reports

| Method in [RetailReports.java](RetailReports.java) | What to change or check | Expected result |
| --- | --- | --- |
| `onlinePage` | Change the page and shorten the line preview from three rows to one. | Paid online orders still total CNY 500. Repeating their header amounts per line gives CNY 2,500. |
| `storeSize` | Compare one vote per region with one vote per store. Include stores with no sales. | 450 vs 660 square meters. Population standard deviation is 280. |
| `baskets` | Require at least three units on one line. Compare an empty order with a free sample. | CNY 13.50 qualifies out of 38.50. An empty sum is `null` and the gift totals zero. |
| `reconcile` | Filter November orders by member and USD, then raise the minimum to USD 50. | Eight orders total USD 353.50. The first page and cancelled group each total USD 131 but share no orders. Three orders meet the new minimum and total USD 156. |

## Verification results

The [dated receipt](verification-2026-12-29.json) records the Java 6.4.1 runtime dependencies, source hashes, commands and output. All five reports passed on SQLite. At October 31, the chain had CNY 1,470 in net sales and CNY 84 in gross profit. By November 5 the same orders had CNY 1,440 in net sales and CNY 72 in gross profit. Store buyer counts add to four, but only two distinct members bought across the chain.

## Scope and limitations

- The case uses one isolated chain with unique reporting codes and a small, bounded data set. There is no tenant isolation test or concurrent posting workflow.
- Each query selects one currency. The fixture uses integer minor units and does no currency conversion. All gross profit figures exclude rent, payroll, taxes and shipping.
- For settled credits, `credit_date` is the settlement date. The case assumes the original payment status, store and product category remain fixed. It revisits an October sales cohort and does not reconstruct a closed accounting period.
- The generated Java workspace is a fixed source fixture. The case tests TeaQL Java 6.4.1 with SQLite only. Both the application and domain library pin the published runtime. The [earlier reports](verification-2026-12-28.json) and [earlier dashboard](verification-2026-12-28.stats-from.json) record the 6.4.0 run. See [the assertions](ReportChecks.java) before changing the data or the reporting rules.
