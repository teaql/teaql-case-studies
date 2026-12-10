package com.example.schoolmanagementservice;

import com.example.schoolmanagementservice.platform.Platform;
import com.example.schoolmanagementservice.school.School;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import io.teaql.core.meta.SimpleEntityMetaFactory;
import io.teaql.core.GeneratedSchemaBootstrap;
import io.teaql.core.sql.portable.IdSpaceIdGenerator;
import io.teaql.core.sqlite.SqliteDataServiceExecutor;
import io.teaql.provider.jdbc.JdbcSqlExecutor;
import io.teaql.runtime.AppAuditEventSink;
import io.teaql.runtime.DefaultUserContext;
import io.teaql.runtime.TeaQLRuntime;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Complete published-package School task; application-owned business code. */
public final class SchoolNativeApp {
    static final ObjectMapper JSON = new ObjectMapper();
    static final String ACTOR = "school.case.authenticatedActor";
    static void require(boolean ok, String message) {
        if (!ok) throw new IllegalStateException(message);
    }
    static final class Owner implements AutoCloseable {
        final HikariDataSource pool;
        final SqliteDataServiceExecutor provider;
        final TeaQLRuntime runtime;
        final DefaultUserContext context;
        final List<Map<String, Object>> audits = new ArrayList<>();
        final List<String> cleanup = new ArrayList<>();
        Owner(Path database, boolean initialize, String actor) {
            HikariConfig config = new HikariConfig();
            config.setJdbcUrl("jdbc:sqlite:" + database.toAbsolutePath());
            config.setDriverClassName("org.sqlite.JDBC");
            config.setMaximumPoolSize(2);
            pool = new HikariDataSource(config);
            TeaQLRuntime acquired = null;
            try {
            var sql = new JdbcSqlExecutor(pool);
            provider = new SqliteDataServiceExecutor("sqlite", sql, pool);
            runtime = TeaQLRuntime.builder().metadata(new SimpleEntityMetaFactory())
                .dataService("default", provider).dataService("sqlite", provider)
                .idGenerationService(new IdSpaceIdGenerator(new WorkspaceTeaQLDatabase(sql, pool)))
                .executionLogging(false).build().install(GeneratedRuntimeModule.module());
            acquired = runtime;
            context = new DefaultUserContext(runtime);
            context.putAttribute(ACTOR, actor);
            context.putAttribute(AppAuditEventSink.class.getName(), (AppAuditEventSink) (trusted, event) -> {
                var record = new LinkedHashMap<String, Object>();
                String bootstrap = trusted.getAttribute(GeneratedSchemaBootstrap.AUDIT_ACTOR_ATTRIBUTE, String.class);
                record.put("actor", bootstrap == null ? trusted.getAttribute(ACTOR, String.class) : bootstrap);
                record.put("category", bootstrap == null ? "business" : "runtime-bootstrap");
                record.put("entity", event.entityType());
                record.put("id", event.entityId());
                record.put("kind", event.kind().toString());
                audits.add(record);
            });
            if (initialize) context.ensureSchema();
            } catch (RuntimeException | Error failure) {
                try { if (acquired != null) acquired.close(); }
                finally { pool.close(); }
                throw failure;
            }
        }
        @Override public void close() {
            try { runtime.close(); cleanup.add("runtime-closed"); }
            finally { pool.close(); cleanup.add("pool-closed"); }
            require(pool.isClosed(), "Actual owned JDBC pool must be closed");
        }
    }
    static Platform platform(Owner owner, JsonNode input) {
        var entity = Q.platforms().comment("Initialize the synthetic School platform")
            .purpose("Create the trusted platform fixture").newEntity(owner.context);
        entity.updateName(input.path("name").asText());
        entity.updateBaseUrl(input.path("base_url").asText());
        entity.auditAs("Create a synthetic platform for native School verification").save(owner.context);
        return entity;
    }
    static School school(Owner owner, Platform platform, JsonNode input) {
        var entity = Q.schools().comment("Initialize the complete synthetic School")
            .purpose("Create the School under its supplied trusted Platform").newEntity(owner.context);
        entity.updatePlatform(platform);
        entity.updateSchoolTypeToPrimary();
        entity.updateName(input.path("name").asText());
        entity.updateAddress(input.path("address").asText());
        entity.updateEstablishedDate(LocalDate.parse(input.path("established_date").asText()));
        entity.updateStudentCapacity(input.path("student_capacity").asInt());
        entity.updateActive(input.path("active").asBoolean());
        entity.auditAs("Create the complete synthetic School fixture").save(owner.context);
        return entity;
    }
    static School find(Owner owner, long id, long platform) {
        var rows = Q.schools().withIdIs(id).filterByPlatform(platform)
            .selectPlatform().selectSchoolType().limit(2)
            .comment("Load the complete School within its trusted platform")
            .purpose("Preserve all business fields and optimistic version").executeForList(owner.context);
        require(rows.size() <= 1, "A bounded School identity cannot return duplicates");
        return rows.isEmpty() ? null : rows.get(0);
    }
    static Map<String, Object> view(School entity) {
        require(entity != null, "Expected complete School row");
        var value = new LinkedHashMap<String, Object>();
        value.put("id", E.school(entity).getId().eval());
        value.put("version", E.school(entity).getVersion().eval());
        value.put("name", E.school(entity).getName().eval());
        value.put("address", E.school(entity).getAddress().eval());
        value.put("established_date", E.school(entity).getEstablishedDate().eval().toString());
        value.put("student_capacity", E.school(entity).getStudentCapacity().eval());
        value.put("active", E.school(entity).isActive().eval());
        value.put("platform_id", E.school(entity).getPlatform().eval().getId());
        value.put("school_type_id", E.school(entity).getSchoolType().eval().getId());
        value.put("create_time", E.school(entity).getCreateTime().eval().toString());
        value.put("update_time", E.school(entity).getUpdateTime().eval().toString());
        return value;
    }
    public static void main(String[] args) throws Exception {
        require(args.length == 4, "Use phase database fixture identity-file");
        String phase = args[0];
        Path database = Path.of(args[1]), identities = Path.of(args[3]);
        JsonNode fixture = JSON.readTree(Files.readAllBytes(Path.of(args[2])));
        boolean seed = phase.equals("seed");
        require(seed ? !Files.exists(database) && !Files.exists(identities) : Files.isRegularFile(database),
            "Use a fresh seed path and preserve prior databases");
        var result = new LinkedHashMap<String, Object>();
        var owner = new Owner(database, seed, "school-native-" + phase);
        try (owner) {
            if (seed) {
                Platform a = platform(owner, fixture.path("platforms").get(0));
                Platform b = platform(owner, fixture.path("platforms").get(1));
                School first = school(owner, a, fixture.path("schools").get(0));
                School second = school(owner, b, fixture.path("schools").get(1));
                var ids = Map.of("platform_a", a.getId(), "platform_b", b.getId(),
                    "school_a", first.getId(), "school_b", second.getId());
                Files.write(identities, JSON.writeValueAsBytes(ids));
            }
            JsonNode ids = JSON.readTree(Files.readAllBytes(identities));
            long a = ids.path("platform_a").asLong(), b = ids.path("platform_b").asLong();
            long first = ids.path("school_a").asLong(), second = ids.path("school_b").asLong();
            require(find(owner, first, b) == null && find(owner, second, a) == null,
                "The same requested identity must not cross the explicit platform filter");
            if (phase.equals("update")) {
                School entity = find(owner, first, a);
                require(entity != null, "Current School required before audited update");
                long before = entity.getVersion();
                entity.updateAddress(fixture.path("schools").get(0).path("updated_address").asText());
                entity.auditAs("Correct the authorized School address after review").save(owner.context);
                require(entity.getVersion() == before + 1, "Audited update must advance one version");
            } else require(seed || phase.equals("read"), "Unknown native phase");
            result.put("schools", List.of(view(find(owner, first, a)), view(find(owner, second, b))));
            result.put("ids", ids);
        }
        result.put("status", "PASS");
        result.put("phase", phase);
        result.put("audits", owner.audits);
        result.put("cleanup", owner.cleanup);
        System.out.println("SCHOOL_JAVA_RESULT " + JSON.writeValueAsString(result));
    }
}
