package com.example.retailinsightservice;

import io.teaql.core.UserContext;
import java.time.LocalDate;
import java.time.YearMonth;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/** Executable examples, with checks enabled even without the JVM -ea flag. */
final class ReportChecks {
    private static final YearMonth OCTOBER = YearMonth.of(2026, 10);

    static void run(UserContext context) {
        var reports = new RetailReports(context);
        var page = reports.onlinePage(OCTOBER, 1, 3);
        System.out.println("01 Online orders (fen) " + page);
        equal(page.number(), "SO-002");
        equal(page.amount(), 20000);
        equal(page.matching(), 3L);
        equal(page.lines(), 5L);
        equal(page.preview(), 3);
        equal(page.byStatus(), Map.of(
                "DRAFT", new RetailReports.Totals(1, 10000L),
                "PAID", new RetailReports.Totals(2, 50000L),
                "CANCELLED", new RetailReports.Totals(0, null),
                "CONFIRMED", new RetailReports.Totals(0, null)));
        var other = reports.onlinePage(OCTOBER, 0, 1);
        equal(other.number(), "SO-003");
        equal(other.preview(), 1);
        equal(other.byStatus(), page.byStatus());
        // Repeating header amounts on each line would overstate paid sales fivefold.
        equal(page.amount() * page.lines() + other.amount() * other.lines(), 250000L);
        areas(reports);
        baskets(reports);
        reconcile(reports);
        performance(reports);
    }

    private static void performance(RetailReports reports) {
        var close = reports.performance(OCTOBER, "CNY", OCTOBER.atEndOfMonth());
        System.out.println("05 October sales (fen) " + close);
        equal(close.activeStores(), Map.of(
                "E1", new RetailReports.Margin(20000, 12000, 3000, 1800, 1),
                "E2", new RetailReports.Margin(120000, 104400, 30000, 0, 2),
                "W1", new RetailReports.Margin(40000, 24000, 0, 0, 1)));
        equal(close.distinctBuyers(), 2L);
        equal(close.activeStores().values().stream().mapToLong(RetailReports.Margin::buyers).sum(), 4L);
        equal(close.netSales(), 147000L);
        equal(close.grossProfit(), 8400L);
        equal(close.activeStores().get("E2").grossProfit(), -14400L);
        close.activeStores().forEach((code, store) -> System.out.printf(
                "%s net sales = %d fen, gross profit = %d fen%n", code, store.netSales(), store.grossProfit()));
        var details = reports.settledDetails(OCTOBER, "CNY", OCTOBER.atEndOfMonth());
        System.out.println("05 Settled returns (fen) " + details);
        var shirts = new RetailReports.OriginalLine(2, 6000, 1800);
        var packs = new RetailReports.OriginalLine(18, 90000, 4800);
        equal(details, List.of(
                new RetailReports.CreditDetail("RC-0001", "SO-002", "E1", "APPAREL", "SKU-003", shirts, 1, 3000, 1800),
                new RetailReports.CreditDetail("RC-0003", "SO-004", "E2", "GEAR", "SKU-005", packs, 6, 30000, 0)));
        equal(details.get(1).original().originalMargin(), 3600L);
        equal(details.get(1).original().originalMargin() - details.get(1).marginReduction(), -26400L);
        equal(details.get(1).marginReduction(), 30000L);
        var e2 = close.activeStores().get("E2");
        equal(e2.sales() - e2.originalCost(), 15600L);
        equal(e2.sales() - e2.originalCost() - details.get(1).marginReduction(), e2.grossProfit());
        var later = reports.performance(OCTOBER, "CNY", LocalDate.of(2026, 11, 5));
        equal(later.grossProfit(), 7200L);
        equal(later.netSales(), 144000L);
        equal(later.activeStores().get("E1").grossProfit(), 5600L);
        var updated = reports.settledDetails(OCTOBER, "CNY", LocalDate.of(2026, 11, 5));
        equal(updated.size(), 3);
        equal(updated.get(2), new RetailReports.CreditDetail("RC-0004", "SO-002", "E1", "APPAREL",
                "SKU-003", shirts, 1, 3000, 1800));
        var november = YearMonth.of(2026, 11);
        equal(reports.performance(november, "USD", november.atEndOfMonth()),
                new RetailReports.Performance(Map.of(), 0L));
        equal(reports.settledDetails(november, "CNY", november.atEndOfMonth()), List.of());
        System.out.printf("October gross profit (fen)  Oct 31 = %d  Nov 5 = %d%n", close.grossProfit(), later.grossProfit());
    }

    private static void areas(RetailReports reports) {
        var size = reports.storeSize();
        System.out.println("02 Store area (square meters) " + size);
        equal(size.regions(), Map.of("EAST", new RetailReports.RegionSize(4, 3200, 800),
                "WEST", new RetailReports.RegionSize(1, 100, 100)));
        equal(size.perRegion(), 450.0);
        equal(size.perStore(), 660.0);
        long count = size.regions().values().stream().mapToLong(RetailReports.RegionSize::stores).sum();
        equal((size.perStore() - size.perRegion()) * count, 1050.0);
        equal(size.populationVariance(), 78400.0);
        equal(size.sampleVariance(), 98000.0);
        equal(size.populationDeviation(), 280.0);
        equal(Math.abs(size.sampleDeviation() - Math.sqrt(98000)) < 1e-9, true);
    }

    private static void baskets(RetailReports reports) {
        var baskets = reports.baskets(YearMonth.of(2026, 9), 3);
        System.out.println("03 Empty orders, gifts and bulk purchases (fen) " + baskets);
        var ordinary = new RetailReports.Basket(2, 3850L, 1, 1350L);
        equal(baskets, Map.of("ORD-1001", ordinary, "ORD-1002", ordinary, "ORD-1003", ordinary,
                "ORD-1004", new RetailReports.Basket(0, null, 0, null),
                "ORD-1005", new RetailReports.Basket(1, 0L, 0, null)));
    }

    private static void reconcile(RetailReports reports) {
        var month = YearMonth.of(2026, 11);
        var full = reports.reconcile(month, "BUYER-EXPORT", "USD", 0, true);
        System.out.println("04 USD orders (cents) " + full);
        equal(full.total(), new RetailReports.Totals(8, 35350L));
        equal(full.grouped(), Map.of("DRAFT", new RetailReports.Totals(3, 11850L),
                "CONFIRMED", new RetailReports.Totals(2, 10400L),
                "CANCELLED", new RetailReports.Totals(3, 13100L)));
        equal(full.firstPage(), List.of("ORD-EXPORT-0001", "ORD-EXPORT-0002", "ORD-EXPORT-0003"));
        equal(full.pageAmount(), 13100L);
        equal(full.cancelled(), List.of("ORD-EXPORT-0007", "ORD-EXPORT-0008", "ORD-EXPORT-0009"));
        var threshold = reports.reconcile(month, "BUYER-EXPORT", "USD", 5000, true);
        equal(threshold.total(), new RetailReports.Totals(3, 15600L));
        equal(threshold.grouped(), Map.of("CONFIRMED", new RetailReports.Totals(2, 10400L),
                "CANCELLED", new RetailReports.Totals(1, 5200L)));
        equal(threshold.facets(), Map.of("PAID", 0L, "DRAFT", 0L, "CANCELLED", 1L, "CONFIRMED", 2L));
        equal(reports.reconcile(month, "BUYER-EXPORT", "USD", 5000, false).facets(),
                Map.of("CANCELLED", 1L, "CONFIRMED", 2L));
        var empty = reports.reconcile(month, "ABSENT", "USD", 0, true);
        equal(empty.total(), new RetailReports.Totals(0, null));
        equal(empty.grouped(), Map.of());
        equal(empty.facets(), Map.of("PAID", 0L, "DRAFT", 0L, "CANCELLED", 0L, "CONFIRMED", 0L));
        equal(reports.reconcile(month, "BUYER-EXPORT", "USD", 5201, true), empty);
        equal(reports.reconcile(month, "BUYER-EXPORT", "EUR", 0, true).total(),
                new RetailReports.Totals(1, 3950L));
        equal(reports.reconcile(month, "BUYER-CONTROL", "USD", 0, true).total(),
                new RetailReports.Totals(1, 3950L));
    }

    private static void equal(Object actual, Object expected) {
        if (!Objects.equals(actual, expected)) {
            throw new AssertionError("Expected " + expected + ", got " + actual);
        }
    }
}
