# One store query, four independent order summaries

The sales desk needs to see draft orders. The channel, customer and daily sales reports must exclude them. The [ID version](StoreDashboard.java) and the [business code version](NestedStoreDashboard.java) each return both views on every store using four named `statsFromSalesOrdersAs` projections and a single `executeForList(context)` call.

## Run it

Use a full JDK 21, Maven 3.9 and Python 3.10 or later with SQLite support. Set `JAVA_HOME` to your JDK. From the root of the case studies repository run these commands.

```sh
cd 008-retail-statistics
python3 -B verify_stats_from.py
```

The first build may download Maven dependencies. If they are cached, add `--offline`. The [runner](verify_stats_from.py) reuses the [retail model](model.xml), [generated source archive](java-app-console.zip) and [synthetic orders](RetailSeed.java). It builds the application, seeds one SQLite file, then runs each version in a fresh JVM against the same orders. No generator or separate database service is required.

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

## Ask for codes instead of IDs

An ID alone can be ambiguous on screen. In this fixture `1001` means DRAFT in the status table and ONLINE in the channel table. [NestedStoreDashboard.load](NestedStoreDashboard.java) keeps the same order measures, paid filter and four parent aliases. It changes where the first three grouping keys come from.

```java
var byStatus = orders.copy()
        .comment("Include every order status, even drafts");
byStatus.rollUpToOrderStatus().groupByCodeAs("status").limit(100)
        .comment("Use the status code for each group");

var paid = orders.copy().withOrderStatusIsPaid();
var byChannel = paid.copy()
        .comment("Split paid orders by sales channel");
byChannel.rollUpToSalesChannel().groupByCodeAs("channel").limit(100)
        .comment("Use the channel code for each group");

var byMember = paid.copy()
        .comment("Split paid orders by member");
byMember.rollUpToMemberAccount().groupByMemberCodeAs("member").limit(100)
        .comment("Use the member code for each group");
```

Keep `byDay` on the order because the business date already lives there. Each `rollUpTo…` returns the related request for you to configure. Pass the original order request, such as `byChannel`, to `statsFromSalesOrdersAs`. That keeps the count and amount at order level.

[DashboardChecks](DashboardChecks.java) reads each list with `getDynamicProperty` after checking its presence. With the nested request, a channel row has `orders` and `amount` at the top level. Its `sales_channel` map contains `channel`. Similarly, read `order_status.status` and `member_account.member`. The day key stays at `day`.

## Read the groups

The Java output uses a tab-separated line per bucket. The columns are the record type, store code, alias, dimension key, order count and amount. For example, these are the two channels for store E2 with direct grouping.

```text
BUCKET	E2	byChannel	1001	1	30000
BUCKET	E2	byChannel	1002	1	90000
```

Here is the same result with the related codes. The order counts and amounts are unchanged.

```text
BUCKET	E2	byChannel	COUNTER	1	90000
BUCKET	E2	byChannel	ONLINE	1	30000
```

The [independent SQLite checker](check_dashboard.py) resolves IDs only for the first version and checks both versions against the original orders. Its output includes these lines.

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

The [Java 6.4.1 and SQLite run](verification-2026-12-29.stats-from.json) checks five stores, four views and 16 groups per version. For each version the runner swaps the E2 channel amounts in a copy of the output. A total-only check would pass. The group comparison rejects both altered reports.

To discover the generated method, use Java Query Assist with this model. Start with the store and follow its reverse collection to the grouped method.

```sh
cargo teaql --endpoint-prefix https://api.teaql.io/latest/ java-assist-query/retail_store --input model.xml
cargo teaql --endpoint-prefix https://api.teaql.io/latest/ java-assist-query/retail_store.sales_order_list --input model.xml
```

Look for `.statsFromSalesOrdersAs(alias, childRequest)`. The [6.4.0 receipt](verification-2026-12-28.stats-from.json) records the earlier nested request failure and the gap in hosted help.

One application-level query may involve multiple database statements. The explicit limits are sized for this fixture, whose reporting codes uniquely identify individual groups. In a model with shared codes, grouping by code can merge records. The dashboard measures original order amounts before refunds. See the [gross profit case](README.md#trace-the-loss) for return accounting.
