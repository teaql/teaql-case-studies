package com.example.retailinsightservice;

import com.example.retailinsightservice.memberaccount.MemberAccount;
import com.example.retailinsightservice.productcategory.ProductCategory;
import com.example.retailinsightservice.retailgroup.RetailGroup;
import com.example.retailinsightservice.retailstore.RetailStore;
import com.example.retailinsightservice.salesline.SalesLine;
import com.example.retailinsightservice.salesregion.SalesRegion;
import com.example.retailinsightservice.stockitem.StockItem;
import io.teaql.core.UserContext;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Synthetic retail history for a fresh database after ensureSchema(). All amounts are minor units. */
final class RetailSeed {
    private enum Channel { ONLINE, COUNTER }
    private enum Status { DRAFT, CONFIRMED, PAID, CANCELLED }
    private enum Refund { REQUESTED, SETTLED }

    private final UserContext context;

    private RetailSeed(UserContext context) {
        this.context = context;
    }

    static void seed(UserContext context) {
        new RetailSeed(context).populate();
    }

    private void populate() {
        var group = retailGroup();
        var east = region(group, "EAST", "East District");
        var west = region(group, "WEST", "West District");
        var e1 = store(east, "E1", "Riverside", 800);
        var e2 = store(east, "E2", "City Center", 800);
        store(east, "E3", "Harbor", 800);
        store(east, "E4", "South Station", 800);
        var w1 = store(west, "W1", "Hilltop", 100);
        var a = member(group, "A");
        var b = member(group, "B");
        var export = member(group, "BUYER-EXPORT");
        var control = member(group, "BUYER-CONTROL");

        var gear = category(group, "GEAR", "Outdoor Gear");
        var clothing = category(group, "APPAREL", "Apparel");
        var catalog = new Catalog(
                item(gear, "SKU-001", "Water Bottle"),
                item(clothing, "SKU-002", "Hiking Cap"),
                item(clothing, "SKU-003", "Trail Shirt"),
                item(gear, "SKU-004", "Travel Flask"),
                item(gear, "SKU-005", "Day Pack"));
        september(category(group, "STATIONERY", "Stationery"), e1, a, b);
        october(catalog, e1, e2, w1, a, b);
        november(catalog.pack(), e1, export, control);
    }

    private record Catalog(StockItem bottle, StockItem cap, StockItem shirt,
                           StockItem flask, StockItem pack) {}

    private RetailGroup retailGroup() {
        var roots = Q.retailGroupsWithMinimalFields().orderByIdAscending().limit(2)
                .comment("Find the retail group initialized by the schema")
                .purpose("Attach the sample network to a single retail group")
                .executeForList(context);
        RetailGroup existing = null;
        for (var root : roots) {
            if (existing != null) throw new IllegalStateException("Ambiguous retail group");
            existing = root;
        }
        if (existing != null) return existing;
        var group = Q.retailGroups().comment("Initialize the missing retail group")
                .purpose("Provide the owner of the sample network").newEntity(context);
        group.updateName("Summit Retail");
        group.auditAs("Create the sample network root").save(context);
        return group;
    }

    private SalesRegion region(RetailGroup group, String code, String name) {
        var region = Q.salesRegions().comment("Create a sales region")
                .purpose("Group stores for regional reporting").newEntity(context);
        region.updateRetailGroup(group);
        region.updateRegionCode(code);
        region.updateName(name);
        region.auditAs("Register a reporting region").save(context);
        return region;
    }

    private RetailStore store(SalesRegion region, String code, String name, int area) {
        var store = Q.retailStores().comment("Create a retail store")
                .purpose("Include every store in floor area comparisons").newEntity(context);
        store.updateSalesRegion(region);
        store.updateStoreCode(code);
        store.updateName(name);
        store.updateFloorSqm(area);
        store.auditAs("Register store floor area").save(context);
        return store;
    }

    private MemberAccount member(RetailGroup group, String code) {
        var member = Q.memberAccounts().comment("Create a synthetic member account")
                .purpose("Identify one buyer across multiple stores").newEntity(context);
        member.updateRetailGroup(group);
        member.updateMemberCode(code);
        member.auditAs("Register a sample buyer").save(context);
        return member;
    }

    private ProductCategory category(RetailGroup group, String code, String name) {
        var category = Q.productCategories().comment("Create a product category")
                .purpose("Classify items for merchandise analysis").newEntity(context);
        category.updateRetailGroup(group);
        category.updateCategoryCode(code);
        category.updateName(name);
        category.auditAs("Register a merchandise category").save(context);
        return category;
    }

    private StockItem item(ProductCategory category, String code, String name) {
        var item = Q.stockItems().comment("Create a stock item")
                .purpose("Link sale lines to reusable products").newEntity(context);
        item.updateProductCategory(category);
        item.updateSkuCode(code);
        item.updateName(name);
        item.auditAs("Register a catalog item").save(context);
        return item;
    }

    // Prices and costs are snapshots. The discount applies once to the whole line.
    private record Line(StockItem item, int units, int price, int unitCost, int discount) {
        Line(StockItem item, int units, int price, int unitCost) {
            this(item, units, price, unitCost, 0);
        }

        int amount() {
            return Math.subtractExact(Math.multiplyExact(units, price), discount);
        }

        int cost() {
            return Math.multiplyExact(units, unitCost);
        }
    }

    private List<SalesLine> order(String number, LocalDate date, String currency,
                                  RetailStore store, MemberAccount member,
                                  Channel channel, Status status, Line... basket) {
        var order = Q.salesOrders().comment("Create a sales order")
                .purpose("Reconcile order totals with the original basket").newEntity(context);
        order.updateOrderNumber(number);
        order.updateBusinessDate(date);
        order.updateCurrencyCode(currency);
        order.updateRetailStore(store);
        order.updateMemberAccount(member);
        switch (channel) {
            case ONLINE -> order.updateSalesChannelToOnline();
            case COUNTER -> order.updateSalesChannelToCounter();
        }
        switch (status) {
            case DRAFT -> order.updateOrderStatusToDraft();
            case CONFIRMED -> order.updateOrderStatusToConfirmed();
            case PAID -> order.updateOrderStatusToPaid();
            case CANCELLED -> order.updateOrderStatusToCancelled();
        }

        int total = 0;
        int cost = 0;
        var lines = new ArrayList<SalesLine>();
        for (var input : basket) {
            var line = Q.salesLines().comment("Create a sales line")
                    .purpose("Record prices, discounts and costs at sale time").newEntity(context);
            line.updateStockItem(input.item());
            line.updateQuantity(input.units());
            line.updateUnitPriceMinor(input.price());
            line.updateDiscountMinor(input.discount());
            line.updateLineAmountMinor(input.amount());
            line.updateUnitCostMinor(input.unitCost());
            order.addSalesLine(line);
            lines.add(line);
            total = Math.addExact(total, input.amount());
            cost = Math.addExact(cost, input.cost());
        }
        order.updateTotalMinor(total);
        order.updateCostMinor(cost);
        order.auditAs("Record a sample order and its sales lines").save(context);
        return lines;
    }

    private void credit(String number, LocalDate date, SalesLine line, Refund status,
                        int units, int refund, int recoveredCost) {
        var credit = Q.returnCredits().comment("Create a return credit for one sales line")
                .purpose("Separate pending claims, refunds and cost recoveries").newEntity(context);
        credit.updateSalesLine(line);
        credit.updateCreditNumber(number);
        credit.updateCreditDate(date);
        credit.updateReturnedUnits(units);
        credit.updateRefundMinor(refund);
        credit.updateRecoveredCostMinor(recoveredCost);
        switch (status) {
            case REQUESTED -> credit.updateRefundStatusToRequested();
            case SETTLED -> credit.updateRefundStatusToSettled();
        }
        credit.auditAs("Record the disposition of returned merchandise").save(context);
    }

    private void september(ProductCategory stationery, RetailStore store, MemberAccount a, MemberAccount b) {
        var notebook = item(stationery, "NOTEBOOK", "Notebook");
        var pen = item(stationery, "PEN", "Pen");
        var sample = item(stationery, "SAMPLE", "Complimentary Sample");
        for (int day = 1; day <= 3; day++) {
            order("ORD-100" + day, LocalDate.of(2026, 9, day), "CNY", store, day == 3 ? b : a,
                    Channel.ONLINE, Status.DRAFT,
                    new Line(notebook, 2, 1250, 750), new Line(pen, 3, 450, 270));
        }
        order("ORD-1004", LocalDate.of(2026, 9, 4), "CNY", store, b, Channel.ONLINE, Status.DRAFT);
        order("ORD-1005", LocalDate.of(2026, 9, 5), "CNY", store, a, Channel.ONLINE, Status.DRAFT,
                new Line(sample, 1, 0, 100));
    }

    private void october(Catalog items, RetailStore e1, RetailStore e2, RetailStore w1,
                         MemberAccount a, MemberAccount b) {
        order("SO-001", LocalDate.of(2026, 10, 1), "CNY", e1, a, Channel.ONLINE, Status.DRAFT,
                new Line(items.pack(), 2, 5000, 3000));
        var online = order("SO-002", LocalDate.of(2026, 10, 2), "CNY", e1, a, Channel.ONLINE, Status.PAID,
                new Line(items.bottle(), 3, 1200, 600, 600),
                new Line(items.cap(), 1, 2000, 1200),
                new Line(items.shirt(), 2, 3000, 1800),
                new Line(items.flask(), 1, 4000, 2400),
                new Line(items.pack(), 1, 5000, 3000));
        order("SO-003", LocalDate.of(2026, 10, 3), "CNY", e2, b, Channel.ONLINE, Status.PAID,
                new Line(items.bottle(), 2, 1000, 600),
                new Line(items.cap(), 2, 2000, 1200),
                new Line(items.shirt(), 2, 3000, 1800),
                new Line(items.flask(), 2, 4000, 2400),
                new Line(items.pack(), 2, 5000, 3000));
        var counter = order("SO-004", LocalDate.of(2026, 10, 4), "CNY", e2, a, Channel.COUNTER, Status.PAID,
                new Line(items.pack(), 18, 5000, 4800));
        order("SO-005", LocalDate.of(2026, 10, 5), "CNY", w1, a, Channel.COUNTER, Status.PAID,
                new Line(items.pack(), 8, 5000, 3000));

        // The two shirts are returned in separate months. The six damaged packs cannot be resold.
        var shirts = online.get(2);
        credit("RC-0001", LocalDate.of(2026, 10, 15), shirts, Refund.SETTLED, 1, 3000, 1800);
        credit("RC-0002", LocalDate.of(2026, 10, 16), online.get(1), Refund.REQUESTED, 1, 2000, 0);
        credit("RC-0003", LocalDate.of(2026, 10, 20), counter.get(0), Refund.SETTLED, 6, 30000, 0);
        credit("RC-0004", LocalDate.of(2026, 11, 5), shirts, Refund.SETTLED, 1, 3000, 1800);
    }

    private void november(StockItem pack, RetailStore store, MemberAccount export, MemberAccount control) {
        for (int day = 1; day <= 10; day++) {
            var status = switch (day) {
                case 3, 4, 6 -> Status.CONFIRMED;
                case 7, 8, 9 -> Status.CANCELLED;
                default -> Status.DRAFT;
            };
            int price = day == 3 || day == 6 || day == 9 ? 5200 : 3950;
            order(String.format(Locale.ROOT, "ORD-EXPORT-%04d", day), LocalDate.of(2026, 11, day),
                    day == 10 ? "EUR" : "USD", store, day == 4 ? control : export,
                    Channel.ONLINE, status, new Line(pack, 1, price, 3000));
        }
    }
}
