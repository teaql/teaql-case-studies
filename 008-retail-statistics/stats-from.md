# One store query, four independent order summaries

The sales desk needs to see draft orders. The channel, customer and daily sales reports must exclude them. [StoreDashboard.java](StoreDashboard.java) returns both views on each store using four named `statsFromSalesOrdersAs` projections and a single `executeForList(context)` call.

## Run it

Use a full JDK 21, Maven 3.9 and Python 3.10 or later with SQLite support. Set `JAVA_HOME` to your JDK. From the root of the case studies repository run these commands.

```sh
cd 008-retail-statistics
python3 -B verify_stats_from.py
```

The first build may download Maven dependencies. If they are cached, add `--offline`. The [runner](verify_stats_from.py) reuses the [original model](model.xml), [generated source archive](java-app-console.zip) and [synthetic orders](RetailSeed.java). It builds the application, seeds a fresh file in one JVM and runs the dashboard in another. No generator or separate database service is required.

## Start with the order scope

[DashboardChecks](DashboardChecks.java) calls `StoreDashboard.load(context, YearMonth.of(2026, 10), "CNY")`. The request uses the first day of October as an inclusive lower bound and the first day of November as an exclusive upper bound. Each group returns a distinct order count and the sum of the original order amounts in fen. There are 100 fen in one yuan.

```java
var orders = Q.salesOrdersWithMinimalFields()
        .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
        .withBusinessDateBefore(month.plusMonths(1).atDay(1))
        .withCurrencyCodeIs(currency)
        .countDistinctIdAs("orders").sumTotalMinorAs("amount").limit(100);
```

## Give each summary its own filter and grouping

Copy the shared request before adding a dimension. Keep every status in the first copy. Use a paid-only base for the remaining three.

```java
var byStatus = orders.copy().groupByOrderStatusAs("status")
        .comment("Include every order status, even drafts");

var paid = orders.copy().withOrderStatusIsPaid();
var byChannel = paid.copy().groupBySalesChannelAs("channel")
        .comment("Split paid orders by sales channel");

var byMember = paid.copy().groupByMemberAccountAs("member")
        .comment("Split paid orders by member");

var byDay = paid.copy().groupByBusinessDateAs("day")
        .comment("Split paid orders by business date");
```

Attach all four requests to the reverse relationship from one store to its orders. Each alias names a list of groups on that store. An individual group contains the grouping key, `orders` and `amount`. The application never selects the order collection.

```java
return Q.retailStoresWithMinimalFields().selectStoreCode()
        .statsFromSalesOrdersAs("byStatus", byStatus)
        .statsFromSalesOrdersAs("byChannel", byChannel)
        .statsFromSalesOrdersAs("byMember", byMember)
        .statsFromSalesOrdersAs("byDay", byDay)
        .orderByStoreCodeAscending().limit(100)
        .comment("Load stores with four separate order summaries")
        .purpose("Compare sales activity and paid sales without loading order lists")
        .executeForList(context);
```

## Read the groups

The Java output uses a tab-separated line per bucket. The columns are the record type, store code, alias, dimension key, order count and amount. For example, these are the two channels for store E2.

```text
BUCKET	E2	byChannel	1001	1	30000
BUCKET	E2	byChannel	1002	1	90000
```

The Java relationship groups return IDs. Interpret each ID in its own table. In this model `1001` means DRAFT for a status and ONLINE for a channel. The [independent SQLite checker](check_dashboard.py) resolves these labels and member codes, then compares every group with the original orders. Its output includes these lines.

```text
E1 byStatus DRAFT=10000 PAID=20000 fen
E1 byChannel ONLINE=20000 fen
E1 byMember A=20000 fen
E1 byDay 2026-10-02=20000 fen
E2 byStatus PAID=120000 fen
E2 byChannel COUNTER=90000 ONLINE=30000 fen
E2 byMember A=90000 B=30000 fen
E2 byDay 2026-10-03=30000 2026-10-04=90000 fen
```

- **E1** has a CNY 100 draft and a CNY 200 paid sale. If the paid filter leaks into the status projection, the draft disappears.
- **E2** has two paid orders. Each of the last three views accounts for the same CNY 1,200. Adding them together would count the same money three times.
- **E3 and E4** remain in the store list. With this fixture and runtime, no group means the corresponding dynamic property is absent. The Java reader checks `hasDynamicProperty` before reading `getDynamicProperty`. It fails if an expected group is missing on a selling store.
- **W1** sold CNY 400 at the counter. Together the three selling stores had four paid orders worth CNY 1,800.

To find how much each member spent **in each channel**, group by the pair on a single request. Two separate summaries do not retain that pairing.

## Verification and scope

The [run receipt](verification-2026-12-28.stats-from.json) covers five stores, four views and 16 groups. The runner also interchanges the E2 channel amounts in a copy of the output. The total is unchanged, yet the checker must reject the altered channel groups. The temporary files are removed on exit.

This case covers the published TeaQL Java 6.4.0 runtime with SQLite. One application-level query may involve multiple database statements. The explicit limits are sized for this fixture. The dashboard measures original order amounts before refunds. See the [gross profit case](README.md#trace-the-loss) for return accounting.

The tested code groups directly on fields of `SalesOrder`. A separate attempt to nest `rollUpTo` inside these child projections raised `Statistical membership requires a prepared request scope`. The working example makes no claim about that combination. The hosted Java Assist help omitted the grouped method. A local, model-aware help rendering exposed its signature for this run. Neither the published runtime nor the generated application library was changed.
