package com.example.orderchangedeliveryservice;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import io.teaql.core.GeneratedSchemaBootstrap;
import io.teaql.core.meta.SimpleEntityMetaFactory;
import io.teaql.core.sql.portable.IdSpaceIdGenerator;
import io.teaql.core.sqlite.SqliteCommittedMutationRecorder;
import io.teaql.core.sqlite.SqliteDataServiceExecutor;
import io.teaql.provider.jdbc.JdbcSqlExecutor;
import io.teaql.runtime.DefaultUserContext;
import io.teaql.runtime.TeaQLRuntime;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.ZoneOffset;

/** First real public-package Order producer; delivery/recovery is added separately. */
public final class CommittedOrderApp {
    static final String SOURCE = "case004-java-order-source";
    static final ObjectMapper JSON = new ObjectMapper();

    static void require(boolean value, String message) {
        if (!value) throw new IllegalStateException(message);
    }

    static TeaQLRuntime runtime(HikariDataSource pool, JdbcSqlExecutor sql,
            SqliteCommittedMutationRecorder recorder) {
        var provider = new SqliteDataServiceExecutor("sqlite", sql, pool);
        var builder = TeaQLRuntime.builder().metadata(new SimpleEntityMetaFactory())
            .dataService("default", provider).dataService("sqlite", provider)
            .idGenerationService(new IdSpaceIdGenerator(new WorkspaceTeaQLDatabase(sql, pool)))
            .executionLogging(false);
        if (recorder != null) builder.committedMutationRecorder(recorder);
        return builder.build().install(GeneratedRuntimeModule.module());
    }

    static HikariDataSource pool(Path database) {
        var config = new HikariConfig();
        config.setJdbcUrl("jdbc:sqlite:" + database.toAbsolutePath());
        config.setDriverClassName("org.sqlite.JDBC");
        config.setMaximumPoolSize(2);
        config.setMinimumIdle(0);
        config.setConnectionTimeout(5000);
        return new HikariDataSource(config);
    }

    static void seed(DefaultUserContext context, JsonNode fixture) {
        var roots = Q.commercePlatforms().limit(2)
            .comment("Load the initialized commerce root for the committed Order task")
            .purpose("Associate the complete synthetic Order graph with trusted startup")
            .executeForList(context);
        require(roots.size() == 1, "Exactly one initialized commerce root required");
        require(fixture.path("orders").size() == 3, "Complete three-Order fixture required");
        for (var input : fixture.path("orders")) {
            require("DRAFT".equals(input.path("order_status").asText()), "Fixture state must be DRAFT");
            var order = Q.customerOrders().comment("Initialize one complete synthetic Order")
                .purpose("Persist actual audited business changes for durable native capture")
                .newEntity(context);
            order.updateCommercePlatform(roots.get(0));
            order.updateOrderStatusToDraft();
            order.updateOrderNumber(input.path("order_number").asText());
            order.updateBuyerReference(input.path("buyer_reference").asText());
            order.updateCurrencyCode(input.path("currency_code").asText());
            order.updateOrderNote(input.path("order_note").isNull() ? null : input.path("order_note").asText());
            int total = 0;
            require(input.path("items").size() == 2, "Complete two-line Order required");
            for (var line : input.path("items")) {
                require(line.path("quantity").canConvertToInt() && line.path("unit_price_minor").canConvertToInt(),
                    "Native modeled integer quantities/prices required");
                int quantity = line.path("quantity").intValue();
                int price = line.path("unit_price_minor").intValue();
                require(quantity > 0 && quantity <= fixture.path("limits").path("maxQuantity").intValue()
                    && price >= 0 && price <= fixture.path("limits").path("maxUnitPriceMinor").intValue(),
                    "Fixture quantity or price outside application bounds");
                int amount = Math.multiplyExact(quantity, price);
                require(amount == line.path("line_total_minor").intValue(), "Fixture line arithmetic differs");
                var child = Q.orderItems().comment("Initialize an item in the pending Order graph")
                    .purpose("Commit Order and lines together rather than saving children separately")
                    .newEntity(context);
                child.updateCustomerOrder(order);
                child.updateSkuCode(line.path("sku_code").asText());
                child.updateProductName(line.path("product_name").asText());
                child.updateQuantity(quantity);
                child.updateUnitPriceMinor(price);
                child.updateLineTotalMinor(amount);
                order.addOrderItem(child);
                total = Math.addExact(total, amount);
            }
            require(total == input.path("total_minor").intValue(), "Fixture Order arithmetic differs");
            order.updateTotalMinor(total);
            order.auditAs("Create the complete synthetic Order and lines with transactional committed capture")
                .save(context);
        }
    }

    public static void main(String[] args) throws Exception {
        require(args.length == 4 && "seed".equals(args[0]), "Expected trusted seed/database/fixture/model-hash inputs");
        Path database = Path.of(args[1]);
        require(!Files.exists(database), "Preserve existing source database; choose a new path");
        require(args[3].matches("sha256:[0-9a-f]{64}"), "Exact submitted model fingerprint required");
        JsonNode fixture = JSON.readTree(Files.readAllBytes(Path.of(args[2])));
        try (var pool = pool(database)) {
            var sql = new JdbcSqlExecutor(pool);
            // Explicit bootstrap precedes capture: keep startup seeds out of this stream.
            try (var bootstrap = runtime(pool, sql, null)) {
                var bootstrapContext = new DefaultUserContext(bootstrap);
                bootstrapContext.putAttribute("teaql.business.zone", ZoneOffset.UTC);
                bootstrapContext.ensureSchema();
            }
            var recorder = new SqliteCommittedMutationRecorder(sql, SOURCE, args[3]);
            try (var runtime = runtime(pool, sql, recorder)) {
                var context = new DefaultUserContext(runtime);
                context.putAttribute("teaql.business.zone", ZoneOffset.UTC);
                context.ensureSchema();
                context.putAttribute(GeneratedSchemaBootstrap.AUDIT_ACTOR_ATTRIBUTE, "case004-reviewer");
                seed(context, fixture);
                var events = recorder.eventStore().outboxAfter(SOURCE, 0, 10);
                require(events.size() == 3, "One durable committed set per audited Order graph required");
                for (int i = 0; i < events.size(); i++) {
                    require(events.get(i).sourceSequence() == i + 1L, "Strictly ordered native source sequence required");
                    var payload = JSON.readTree(events.get(i).payloadJson());
                    require(payload.path("mutations").size() == 3, "Root and both lines must share one committed set");
                    require("case004-reviewer".equals(payload.path("audit").path("actor_ref").asText()),
                        "Committed attribution must come from trusted context");
                    for (var mutation : payload.path("mutations")) {
                        require(mutation.path("entity_type").asText().matches("[a-z][a-z0-9]*(?:_[a-z0-9]+)*"),
                            "Committed entity names must use canonical KSML naming");
                        require(java.util.Set.of("customer_order", "order_item").contains(mutation.path("entity_type").asText()),
                            "Committed entity must match the complete Order KSML model");
                        for (var value : mutation.path("fields")) {
                            if (value.has("entity_type")) require(java.util.Set.of(
                                "commerce_platform", "order_status", "customer_order").contains(value.path("entity_type").asText()),
                                "Committed references must preserve exact KSML identities");
                        }
                    }
                }
                System.out.println("CASE004_REAL_AUDITED_CAPTURE_PASS orders=3 lines=6 outbox=3; DELIVERY_AND_RECOVERY_STILL_REQUIRED");
            }
        }
    }
}
