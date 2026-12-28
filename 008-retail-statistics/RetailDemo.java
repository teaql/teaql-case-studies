package com.example.retailinsightservice;

import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import io.teaql.core.meta.SimpleEntityMetaFactory;
import io.teaql.core.sql.portable.IdSpaceIdGenerator;
import io.teaql.core.sqlite.SqliteDataServiceExecutor;
import io.teaql.provider.jdbc.JdbcSqlExecutor;
import io.teaql.runtime.AppAuditEventSink;
import io.teaql.runtime.TeaQLRuntime;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicInteger;

/** Two invocations, so all reports read the database after the writer has closed. */
public final class RetailDemo {
    public static void main(String[] args) throws Exception {
        if (args.length != 2 || !(args[0].equals("seed") || args[0].equals("report"))) {
            throw new IllegalArgumentException("Usage: RetailDemo seed|report <sqlite-file>");
        }
        boolean seed = args[0].equals("seed");
        Path database = Path.of(args[1]).toAbsolutePath();
        if (seed) Files.createFile(database);
        else if (!Files.isRegularFile(database)) throw new IllegalArgumentException("Missing store");

        HikariConfig config = new HikariConfig();
        config.setJdbcUrl("jdbc:sqlite:" + database);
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
                var events = new AtomicInteger();
                context.putAttribute(AppAuditEventSink.class.getName(),
                        (AppAuditEventSink) (caller, event) -> events.incrementAndGet());
                context.ensureSchema();
                int initial = events.get();
                if (seed) {
                    RetailSeed.seed(context);
                    if (events.get() == initial) throw new IllegalStateException("Missing audit events");
                    System.out.printf("Retail seed completed: %d business audit events%n", events.get() - initial);
                } else {
                    ReportChecks.run(context);
                    if (events.get() != 0) throw new IllegalStateException("Unexpected writes on restart");
                }
            }
        }
    }
}
