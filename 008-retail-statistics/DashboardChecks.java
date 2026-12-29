package com.example.retailinsightservice;

import com.example.retailinsightservice.retailstore.RetailStore;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import io.teaql.core.meta.SimpleEntityMetaFactory;
import io.teaql.core.sql.portable.IdSpaceIdGenerator;
import io.teaql.core.sqlite.SqliteDataServiceExecutor;
import io.teaql.provider.jdbc.JdbcSqlExecutor;
import io.teaql.runtime.AppAuditEventSink;
import io.teaql.runtime.TeaQLRuntime;

import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.YearMonth;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** Read the seeded database in another JVM and check a single store-list execution. */
public final class DashboardChecks {
    private record Totals(long orders, long amount) {}
    private record View(String alias, String relation, String dimension) {
        String key(Map<?, ?> row, boolean rollup) {
            // rollUpTo keeps the KSML relation name and nests the selected code under it.
            if (rollup && relation != null) {
                if (!(row.get(relation) instanceof Map<?, ?> parent)
                        || !(parent.get(dimension) instanceof String code) || code.isBlank()) {
                    throw new AssertionError("Missing code at " + relation + "." + dimension);
                }
                return code;
            }
            if (row.get(dimension) == null) throw new AssertionError("Missing dimension " + dimension);
            return row.get(dimension).toString();
        }
    }
    private static final List<View> VIEWS = List.of(
            new View("byStatus", "order_status", "status"),
            new View("byChannel", "sales_channel", "channel"),
            new View("byMember", "member_account", "member"),
            new View("byDay", null, "day"));

    public static void main(String[] args) throws Exception {
        boolean rollup = args.length == 2 && "--rollup".equals(args[1]);
        if ((!rollup && args.length != 1) || !Files.isRegularFile(Path.of(args[0]))) {
            throw new IllegalArgumentException("Expected a seeded SQLite database and optional --rollup");
        }
        var config = new HikariConfig();
        config.setJdbcUrl("jdbc:sqlite:" + Path.of(args[0]).toAbsolutePath());
        config.setDriverClassName("org.sqlite.JDBC");
        config.setMaximumPoolSize(2);
        try (var pool = new HikariDataSource(config)) {
            var sql = new JdbcSqlExecutor(pool);
            var provider = new SqliteDataServiceExecutor("sqlite", sql, pool);
            var ids = new IdSpaceIdGenerator(new WorkspaceTeaQLDatabase(sql, pool));
            try (var runtime = TeaQLRuntime.builder().metadata(new SimpleEntityMetaFactory())
                    .dataService("default", provider).dataService("sqlite", provider)
                    .idGenerationService(ids).executionLogging(false).build()
                    .install(GeneratedRuntimeModule.module())) {
                var context = new CustomUserContext(runtime);
                context.putAttribute(AppAuditEventSink.class.getName(), (AppAuditEventSink) (caller, event) -> {
                    throw new AssertionError("Unexpected write during dashboard read");
                });
                context.ensureSchema();
                var month = YearMonth.of(2026, 10);
                var stores = rollup ? NestedStoreDashboard.load(context, month, "CNY")
                        : StoreDashboard.load(context, month, "CNY");
                check(stores, rollup);
            }
        }
    }

    private static void check(Iterable<RetailStore> stores, boolean rollup) {
        var paid = Map.of("E1", new Totals(1, 20000), "E2", new Totals(2, 120000),
                "W1", new Totals(1, 40000));
        var seen = new java.util.TreeSet<String>();
        int groups = 0;
        for (var store : stores) {
            String code = E.retailStore(store).getStoreCode().eval();
            require(seen.add(code), "Duplicate store " + code);
            System.out.println("STORE\t" + code);
            for (var view : VIEWS) {
                if (code.equals("E3") || code.equals("E4")) {
                    require(!store.hasDynamicProperty(view.alias()), code + " unexpectedly has " + view.alias());
                    continue;
                }
                var buckets = read(store, view, rollup);
                groups += buckets.size();
                long count = 0, amount = 0;
                for (var entry : buckets.entrySet()) {
                    var totals = entry.getValue();
                    count += totals.orders();
                    amount += totals.amount();
                    System.out.printf(java.util.Locale.ROOT, "BUCKET\t%s\t%s\t%s\t%d\t%d%n",
                            code, view.alias(), entry.getKey(), totals.orders(), totals.amount());
                }
                var expected = code.equals("E1") && view.alias().equals("byStatus")
                        ? new Totals(2, 30000) : paid.get(code);
                require(new Totals(count, amount).equals(expected), code + " " + view.alias());
            }
        }
        require(seen.equals(java.util.Set.of("E1", "E2", "E3", "E4", "W1")), "Wrong store set");
        require(groups == 16, "Wrong number of groups");
        System.out.println("PASS Java dashboard: 5 stores, 4 independent breakdowns, 16 groups "
                + (rollup ? "(rollUpTo codes)" : "(direct IDs)"));
    }

    private static Map<String, Totals> read(RetailStore store, View view, boolean rollup) {
        require(store.hasDynamicProperty(view.alias()), "Missing " + view.alias());
        Object value = store.getDynamicProperty(view.alias());
        if (!(value instanceof List<?> rows)) throw new AssertionError("Expected a grouped list");
        var buckets = new TreeMap<String, Totals>();
        for (var item : rows) {
            if (!(item instanceof Map<?, ?> row)) throw new AssertionError("Expected a grouped row");
            var totals = new Totals(integer(row.get("orders")), integer(row.get("amount")));
            String key = view.key(row, rollup);
            require(buckets.put(key, totals) == null, "Duplicate group " + key);
        }
        return buckets;
    }

    private static long integer(Object value) {
        if (!(value instanceof Number number)) throw new AssertionError("Missing measure " + value);
        return new BigDecimal(number.toString()).longValueExact();
    }

    private static void require(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }
}
