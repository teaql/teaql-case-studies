package com.example.retailinsightservice;

import com.example.retailinsightservice.orderstatus.OrderStatus;
import io.teaql.core.UserContext;

import java.time.LocalDate;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** Business queries operate on an isolated retail group. Monetary amounts are in minor units. */
final class RetailReports {
    private final UserContext context;

    RetailReports(UserContext context) {
        this.context = context;
    }

    record Totals(long orders, Long amount) {}
    record OrderPage(String number, int amount, long matching, int preview, long lines,
                     Map<String, Totals> byStatus) {}

    // 01. Page the orders, limit the child preview and calculate the full status distribution.
    OrderPage onlinePage(YearMonth month, int offset, int previewSize) {
        if (offset < 0 || previewSize < 1 || previewSize > 20) {
            throw new IllegalArgumentException("Invalid page or preview");
        }
        var statuses = Q.orderStatusesWithMinimalFields().selectCode().countSalesOrdersAs("orders")
                .sumTotalMinorOfSalesOrdersAs("amount", Q.salesOrdersWithMinimalFields()
                        .limit(100).comment("Sum order amounts in this status"))
                .orderByIdAscending().limit(10).comment("Include every defined status");
        var rows = Q.salesOrdersWithMinimalFields()
                .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
                .withBusinessDateBefore(month.plusMonths(1).atDay(1))
                .withCurrencyCodeIs("CNY").withSalesChannelIsOnline()
                .selectOrderNumber().selectTotalMinor()
                .facetByOrderStatusAs("states", statuses, true)
                .selectSalesLineListWith(Q.salesLinesWithMinimalFields()
                        .orderByIdAscending().limit(previewSize).comment("Preview detail lines"))
                .countSalesLinesAs("lines")
                .orderByBusinessDateDescending().orderByIdDescending().offset(offset, 1).count()
                .comment("Page online orders and total each status")
                .purpose("Reconcile the CNY dashboard independently of preview size").executeForList(context);
        if (rows.size() == 0) throw new IllegalArgumentException("Page is empty");
        var states = new TreeMap<String, Totals>();
        for (var item : rows.getFacet("states")) {
            var status = (OrderStatus) item;
            var code = E.orderStatus(status).getCode().eval();
            states.put(code, new Totals(integer(status.getDynamicProperty("orders")),
                    nullable(status.getDynamicProperty("amount"))));
        }
        var first = rows.get(0);
        var order = E.salesOrder(first);
        return new OrderPage(order.getOrderNumber().eval(), order.getTotalMinor().eval(),
                rows.getExactTotalCount(), order.getSalesLineList().size().eval(),
                integer(first.getDynamicProperty("lines")), states);
    }

    private static long integer(Object value) {
        if (!(value instanceof Number n)) throw new IllegalStateException("Expected an integer: " + value);
        return new java.math.BigDecimal(n.toString()).longValueExact();
    }

    private static Long nullable(Object value) {
        return value == null ? null : integer(value);
    }

    record RegionSize(long stores, long sqm, double average) {}
    record StoreSize(Map<String, RegionSize> regions, double perRegion, double perStore,
                     double populationVariance, double sampleVariance,
                     double populationDeviation, double sampleDeviation) {}

    // 02. Group by the parent's business code. Keep floor area at the level of one store.
    StoreSize storeSize() {
        var request = Q.retailStoresWithMinimalFields().countDistinctIdAs("stores")
                .sumFloorSqmAs("area").avgFloorSqmAs("mean").limit(100);
        request.rollUpToSalesRegion().groupByRegionCodeAs("region").limit(100)
                .comment("Name each region by its code");
        var grouped = request.comment("Measure the stores in each sales region")
                .purpose("Compare regional averages with chain-wide store statistics")
                .aggregation(context).toList();
        var regions = new TreeMap<String, RegionSize>();
        for (var row : grouped) {
            String code = dimension(row, "sales_region", "region");
            regions.put(code, new RegionSize(integer(row.get("stores")),
                    integer(row.get("area")), decimal(row, "mean")));
        }
        var total = Q.retailStoresWithMinimalFields()
                .avgFloorSqmAs("mean")
                .sampleVarianceFloorSqmAs("sampleVar")
                .samplePopulationVarianceFloorSqmAs("populationVar")
                .standardDeviationFloorSqmAs("sampleSd")
                .squareRootOfPopulationStandardDeviationFloorSqmAs("populationSd")
                .limit(1).comment("Use all stores as observations")
                .purpose("Measure variation in the network's occupied area")
                .aggregation(context).toList().getFirst();
        double perRegion = regions.values().stream().mapToDouble(RegionSize::average)
                .average().orElseThrow();
        return new StoreSize(regions, perRegion, decimal(total, "mean"),
                decimal(total, "populationVar"), decimal(total, "sampleVar"),
                decimal(total, "populationSd"), decimal(total, "sampleSd"));
    }

    private static String dimension(Map<?, ?> row, String... path) {
        Object value = row;
        for (var key : path) {
            if (!(value instanceof Map<?, ?> map) || !map.containsKey(key)) {
                throw new IllegalStateException("Missing dimension " + key + " in " + row);
            }
            value = map.get(key);
        }
        if (!(value instanceof String code)) throw new IllegalStateException("Missing code: " + row);
        return code;
    }

    private static double decimal(Map<?, ?> row, String key) {
        return ((Number) row.get(key)).doubleValue();
    }

    record Basket(long lines, Long amount, long qualifyingLines, Long qualifyingAmount) {}

    // 03. Apply the quantity threshold to each line, independently for each projection.
    Map<String, Basket> baskets(YearMonth month, int minimumUnits) {
        if (minimumUnits < 1) throw new IllegalArgumentException("Invalid minimum quantity");
        var rows = Q.salesOrdersWithMinimalFields()
                .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
                .withBusinessDateBefore(month.plusMonths(1).atDay(1))
                .withCurrencyCodeIs("CNY").selectOrderNumber()
                .countSalesLinesAs("lines")
                .countSalesLinesWith("bulkCount", Q.salesLinesWithMinimalFields()
                        .withQuantityGreaterThanOrEqualTo(minimumUnits)
                        .limit(100).comment("Count lines meeting the unit threshold"))
                .sumLineAmountMinorOfSalesLinesAs("amount", Q.salesLinesWithMinimalFields()
                        .limit(100).comment("Sum all discounted line amounts"))
                .sumLineAmountMinorOfSalesLinesAs("bulkAmount", Q.salesLinesWithMinimalFields()
                        .withQuantityGreaterThanOrEqualTo(minimumUnits)
                        .limit(100).comment("Sum only qualifying lines"))
                .orderByIdAscending().limit(100).count()
                .comment("Project basket statistics without fetching the line collections")
                .purpose("Distinguish empty orders, free goods and bulk purchases")
                .executeForList(context);
        if (rows.getExactTotalCount() != rows.size()) throw new IllegalStateException("Basket limit reached");
        var result = new TreeMap<String, Basket>();
        for (var row : rows) {
            for (var key : List.of("lines", "amount", "bulkCount", "bulkAmount")) {
                if (!row.hasDynamicProperty(key)) throw new IllegalStateException("Missing metric " + key);
            }
            result.put(E.salesOrder(row).getOrderNumber().eval(),
                    new Basket(integer(row.getDynamicProperty("lines")), nullable(row.getDynamicProperty("amount")),
                            integer(row.getDynamicProperty("bulkCount")), nullable(row.getDynamicProperty("bulkAmount"))));
        }
        return result;
    }

    record Reconciliation(Totals total, Map<String, Totals> grouped, Map<String, Long> facets,
                          List<String> firstPage, long pageAmount, List<String> cancelled) {}

    // 04. The same scope supplies a summary, groups, navigation and order identities.
    Reconciliation reconcile(YearMonth month, String buyer, String currency, int minimum, boolean allStatuses) {
        var members = Q.memberAccountsWithMinimalFields().withMemberCodeIs(buyer).limit(2)
                .comment("Resolve one member by code").purpose("Reject ambiguous buyer identities")
                .executeForList(context);
        if (members.size() > 1) throw new IllegalArgumentException("Ambiguous member code");
        // An unmatched relation subquery can short-circuit before SQLite builds a SUM row.
        if (members.size() == 0) {
            var zeroCounts = new TreeMap<String, Long>();
            if (allStatuses) {
                for (var status : Q.orderStatusesWithMinimalFields().selectCode().limit(10)
                        .comment("List status choices for an unknown buyer")
                        .purpose("Keep empty dashboard navigation stable").executeForList(context)) {
                    zeroCounts.put(E.orderStatus(status).getCode().eval(), 0L);
                }
            }
            return new Reconciliation(new Totals(0, null), Map.of(), zeroCounts, List.of(), 0, List.of());
        }
        var scope = Q.salesOrdersWithMinimalFields()
                .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
                .withBusinessDateBefore(month.plusMonths(1).atDay(1))
                .filterByMemberAccount(E.memberAccount(members.get(0)).getId().eval())
                .withCurrencyCodeIs(currency).withTotalMinorGreaterThanOrEqualTo(minimum);
        var summary = scope.copy().countDistinctIdAs("orders").sumTotalMinorAs("amount")
                .limit(1).comment("Sum all matching order headers")
                .purpose("Check the export total for this currency").aggregation(context).toList().getFirst();

        var groups = scope.copy().countDistinctIdAs("orders").sumTotalMinorAs("amount").limit(10);
        groups.rollUpToOrderStatus().groupByCodeAs("status").limit(10).comment("Use the status code");
        var grouped = new TreeMap<String, Totals>();
        for (var row : groups.comment("Group the export by status")
                .purpose("Reconcile status subtotals").aggregation(context).toList()) {
            grouped.put(dimension(row, "order_status", "status"), totals(row));
        }
        var page = scope.copy().selectOrderNumber().selectTotalMinor()
                .facetByOrderStatusAs("states", Q.orderStatusesWithMinimalFields()
                        .selectCode().countSalesOrdersAs("orders").orderByIdAscending().limit(10)
                        .comment("Provide status counts for the full selection"), allStatuses)
                .orderByIdAscending().limit(3).count()
                .comment("Show the first three matching orders")
                .purpose("Compare page membership with cancellations").executeForList(context);
        if (page.getExactTotalCount() != integer(summary.get("orders"))) {
            throw new IllegalStateException("Page and summary disagree");
        }
        var facets = new TreeMap<String, Long>();
        for (var facet : page.getFacet("states")) {
            var status = (OrderStatus) facet;
            facets.put(E.orderStatus(status).getCode().eval(), integer(status.getDynamicProperty("orders")));
        }
        List<String> visible = new ArrayList<>();
        long pageAmount = 0;
        for (var row : page) {
            visible.add(E.salesOrder(row).getOrderNumber().eval());
            pageAmount += E.salesOrder(row).getTotalMinor().eval();
        }
        var cancelled = new ArrayList<String>();
        for (var row : scope.copy().withOrderStatusIsCancelled().selectOrderNumber()
                .orderByIdAscending().limit(100).comment("Read the cancelled order identities")
                .purpose("Check which orders contributed to the cancelled sum").executeForList(context)) {
            cancelled.add(E.salesOrder(row).getOrderNumber().eval());
        }
        return new Reconciliation(totals(summary), grouped, facets, visible, pageAmount, cancelled);
    }

    private static Totals totals(Map<?, ?> row) {
        if (!row.containsKey("amount")) throw new IllegalStateException("Missing order amount");
        return new Totals(integer(row.get("orders")), nullable(row.get("amount")));
    }

    record Margin(long sales, long originalCost, long refunds, long recoveredCost, long buyers) {
        long netSales() { return sales - refunds; }
        long grossProfit() { return netSales() - (originalCost - recoveredCost); }
    }
    record Performance(Map<String, Margin> activeStores, long distinctBuyers) {
        long netSales() { return activeStores.values().stream().mapToLong(Margin::netSales).sum(); }
        long grossProfit() { return activeStores.values().stream().mapToLong(Margin::grossProfit).sum(); }
    }

    // 05. Paid orders belong to the sale month. Count only credits settled through the cut-off.
    Performance performance(YearMonth month, String currency, LocalDate through) {
        if (through.isBefore(month.atEndOfMonth())) throw new IllegalArgumentException("Incomplete sale month");
        var paid = Q.salesOrdersWithMinimalFields().withOrderStatusIsPaid()
                .withCurrencyCodeIs(currency)
                .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
                .withBusinessDateBefore(month.plusMonths(1).atDay(1));
        var chain = paid.copy().countDistinctMemberAccountAs("buyers").limit(1)
                .comment("Count each paid member once across stores")
                .purpose("Measure chain reach without summing local distinct counts")
                .aggregation(context).toList().getFirst();

        var sales = paid.copy().sumTotalMinorAs("sales").sumCostMinorAs("cost")
                .countDistinctMemberAccountAs("buyers").limit(101);
        sales.rollUpToRetailStore().groupByStoreCodeAs("store").limit(101)
                .comment("Attribute paid orders to the selling store");
        var storeRows = sales.comment("Aggregate original sales and cost once per order")
                .purpose("Establish the paid cohort before returns").aggregation(context).toList();
        if (storeRows.size() > 100) throw new IllegalStateException("Store limit reached");

        // Aggregate credits separately. The original price and cost must never repeat per return.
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
        var byStore = new TreeMap<String, Map<String, Object>>();
        for (var row : credits.comment("Follow the original line and sale for settled credits")
                .purpose("Separate merchandise refunds from recoverable inventory cost")
                .aggregation(context).toList()) {
            String code = dimension(row, "sales_line", "sales_order", "retail_store", "store");
            if (byStore.put(code, row) != null) throw new IllegalStateException("Duplicate credit group");
        }
        var result = new TreeMap<String, Margin>();
        for (var row : storeRows) {
            String code = dimension(row, "retail_store", "store");
            var credit = byStore.remove(code);
            result.put(code, new Margin(integer(row.get("sales")), integer(row.get("cost")),
                    credit == null ? 0 : integer(credit.get("refund")),
                    credit == null ? 0 : integer(credit.get("recovered")), integer(row.get("buyers"))));
        }
        if (!byStore.isEmpty()) throw new IllegalStateException("Unmatched credit group");
        return new Performance(result, integer(chain.get("buyers")));
    }

    // This snapshot can appear on several credits. Count the original line only once.
    record OriginalLine(int sold, int amount, int unitCost) {
        long originalMargin() { return amount - (long) sold * unitCost; }
    }

    record CreditDetail(String credit, String order, String store, String category, String sku,
                        OriginalLine original, int units, int refund, int recovered) {
        long marginReduction() { return (long) refund - recovered; }
    }

    // Trace each settled credit back to its original item and selling store, without a query per row.
    List<CreditDetail> settledDetails(YearMonth month, String currency, LocalDate through) {
        if (through.isBefore(month.atEndOfMonth())) throw new IllegalArgumentException("Incomplete sale month");
        var paid = Q.salesOrdersWithMinimalFields().withOrderStatusIsPaid()
                .withCurrencyCodeIs(currency)
                .withBusinessDateGreaterThanOrEqualTo(month.atDay(1))
                .withBusinessDateBefore(month.plusMonths(1).atDay(1))
                .limit(101).comment("Keep the original paid order scope");
        var orders = Q.salesOrdersWithMinimalFields().selectOrderNumber()
                .selectRetailStoreWith(Q.retailStoresWithMinimalFields().selectStoreCode()
                        .limit(101).comment("Load the selling store"))
                .limit(101).comment("Identify the original order");
        var products = Q.stockItemsWithMinimalFields().selectSkuCode()
                .selectProductCategoryWith(Q.productCategoriesWithMinimalFields().selectCategoryCode()
                        .limit(101).comment("Identify the product category"))
                .limit(101).comment("Identify the returned SKU");
        var rows = Q.returnCreditsWithMinimalFields().withRefundStatusIsSettled()
                .withCreditDateLessThanOrEqualTo(through)
                .withSalesLineMatching(Q.salesLinesWithMinimalFields().withSalesOrderMatching(paid)
                        .limit(101).comment("Restrict credits to lines from the sale month"))
                .selectCreditNumber().selectReturnedUnits().selectRefundMinor().selectRecoveredCostMinor()
                .selectSalesLineWith(Q.salesLinesWithMinimalFields()
                        .selectQuantity().selectLineAmountMinor().selectUnitCostMinor()
                        .selectSalesOrderWith(orders).selectStockItemWith(products)
                        .limit(101).comment("Follow each credit to its sale and merchandise"))
                .orderByIdAscending().limit(101).comment("List the settled credits for the chosen sales")
                .purpose("Explain the store margin with traceable returns").executeForList(context);
        if (rows.size() > 100) throw new IllegalStateException("Credit detail limit reached");
        var result = new ArrayList<CreditDetail>();
        for (var row : rows) {
            var credit = E.returnCredit(row);
            var line = E.salesLine(credit.getSalesLine().eval());
            var order = E.salesOrder(line.getSalesOrder().eval());
            var product = E.stockItem(line.getStockItem().eval());
            result.add(new CreditDetail(credit.getCreditNumber().eval(), order.getOrderNumber().eval(),
                    E.retailStore(order.getRetailStore().eval()).getStoreCode().eval(),
                    E.productCategory(product.getProductCategory().eval()).getCategoryCode().eval(),
                    product.getSkuCode().eval(), new OriginalLine(line.getQuantity().eval(),
                            line.getLineAmountMinor().eval(), line.getUnitCostMinor().eval()),
                    credit.getReturnedUnits().eval(),
                    credit.getRefundMinor().eval(), credit.getRecoveredCostMinor().eval()));
        }
        return result;
    }
}
