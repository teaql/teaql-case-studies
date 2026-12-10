package com.example.orderchangedeliveryservice;

import com.fasterxml.jackson.databind.JsonNode;
import io.teaql.core.GeneratedSchemaBootstrap;
import io.teaql.core.UserContext;
import io.teaql.core.sqlite.SqliteCommittedEventStore;
import io.teaql.core.sqlite.SqliteCommittedMutationRecorder;
import io.teaql.core.sqlite.SqliteCommittedOutboxPublisher;
import io.teaql.core.sqlite.SqliteCommittedReceiver;
import io.teaql.core.sqlite.SqliteCommittedSnapshot;
import io.teaql.core.sqlite.SqliteCommittedSnapshotPublisher;
import io.teaql.provider.jdbc.JdbcSqlExecutor;
import io.teaql.runtime.DefaultUserContext;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import static com.example.orderchangedeliveryservice.CommittedOrderApp.*;

/** Development application: actual publishers and receiver, separate native JVMs. */
public final class CommittedDeliveryApp {
    private static final String KEY_ID = "case004-local-key";
    private static final SqliteCommittedSnapshot.Limits LIMITS = SqliteCommittedSnapshot.Limits.defaults();
    private record Config(Path file, Path source, Path target, Path fixture, Path key, Path spool,
                          String model, String targetId, String snapshotId) {
        static Config load(Path file) throws Exception {
            JsonNode value = JSON.readTree(readBounded(file, 8192));
            String lane = value.path("lane").asText();
            require(lane.equals("primary") || lane.equals("recovery"), "Unknown trusted target lane");
            String model = value.path("modelHash").asText();
            require(model.matches("sha256:[0-9a-f]{64}"), "Exact accepted model identity required");
            return new Config(file.toAbsolutePath(), Path.of(value.path("sourceDatabase").asText()),
                Path.of(value.path("targetDatabase").asText()), Path.of(value.path("fixture").asText()),
                Path.of(value.path("keyFile").asText()), Path.of(value.path("spoolDirectory").asText()),
                model, "case004-" + lane + "-target", "case004-" + lane + "-snapshot");
        }
    }
    private static byte[] readBounded(Path file, long max) throws Exception {
        require(Files.isRegularFile(file) && Files.size(file) <= max, "Bounded regular local input required");
        return Files.readAllBytes(file);
    }
    private static void writePrivate(Path file, Object value) throws Exception {
        Files.createFile(file, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
        Files.write(file, JSON.writeValueAsBytes(value));
    }
    private static DefaultUserContext context(io.teaql.runtime.TeaQLRuntime runtime) {
        var context = new DefaultUserContext(runtime);
        context.putAttribute("teaql.business.zone", ZoneOffset.UTC);
        context.putAttribute(GeneratedSchemaBootstrap.AUDIT_ACTOR_ATTRIBUTE, "case004-reviewer");
        return context;
    }
    private static byte[] key(Config config) throws Exception {
        require(Files.getPosixFilePermissions(config.key()).equals(PosixFilePermissions.fromString("rw-------")),
            "Deployment key must be private mode0600");
        byte[] bytes = readBounded(config.key(), 32);
        require(bytes.length == 32, "Expected deployment-owned32-byte key");
        return bytes;
    }
    private static JsonNode transfer(Config config, String kind, Object delivery, boolean crash) throws Exception {
        Path job = config.spool().resolve(UUID.randomUUID().toString());
        Files.createDirectory(job, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
        writePrivate(job.resolve("delivery.json"), delivery);
        var command = new ArrayList<String>();
        command.add(Path.of(System.getProperty("java.home"), "bin", "java").toString());
        command.add("-Djava.io.tmpdir=" + System.getProperty("java.io.tmpdir"));
        command.addAll(java.util.List.of("-cp", System.getProperty("java.class.path"),
            CommittedDeliveryApp.class.getName(), "receive-" + kind, config.file().toString(), job.toString()));
        Process child = new ProcessBuilder(command).redirectOutput(job.resolve("receiver.stdout").toFile())
            .redirectError(job.resolve("receiver.stderr").toFile()).start();
        boolean ended = child.waitFor(45, TimeUnit.SECONDS);
        if (!ended) { child.destroyForcibly(); child.waitFor(); }
        writePrivate(job.resolve("process.json"), Map.of("pid", child.pid(), "originalExitCode", child.exitValue(),
            "timedOut", !ended, "kind", kind));
        require(ended && child.exitValue() == 0, "Receiver process failed; private diagnostics retained");
        JsonNode ack = JSON.readTree(readBounded(job.resolve("ack.json"), 8192));
        // This is an actual publisher-process crash, after a separate receiver
        // process commits. No source transaction is held across the transport.
        if (crash) Runtime.getRuntime().halt(73);
        return ack;
    }
    private static void receive(Config config, String kind, Path job) throws Exception {
        require(Files.isRegularFile(config.target()), "Explicit target bootstrap required before receive");
        try (var pool = pool(config.target())) {
            var sql = new JdbcSqlExecutor(pool);
            try (var runtime = runtime(pool, sql, null)) {
                var context = context(runtime);
                var receiver = new SqliteCommittedReceiver(sql, SOURCE, config.targetId(), config.model(),
                    Map.of(KEY_ID, key(config)), LIMITS, SqliteCommittedSnapshot.ImportMode.REPLACE_UNINITIALIZED);
                receiver.ensureSchema(context);
                byte[] bytes = readBounded(job.resolve("delivery.json"), 32L * 1024 * 1024);
                Object ack;
                if (kind.equals("snapshot")) {
                    ack = receiver.receiveSnapshot(context, JSON.readValue(bytes, SqliteCommittedReceiver.SnapshotDelivery.class));
                } else {
                    require(kind.equals("event"), "Unsupported local transport kind");
                    ack = receiver.receive(context, JSON.readValue(bytes, SqliteCommittedReceiver.Delivery.class));
                }
                writePrivate(job.resolve("ack.json"), ack);
                System.out.println("CASE004_RECEIVER_COMMITTED kind=" + kind);
            }
        }
    }
    private static void changeNote(UserContext context, Config config, String note) throws Exception {
        String number = JSON.readTree(readBounded(config.fixture(), 65536)).path("orders").get(0).path("order_number").asText();
        var orders = Q.customerOrders().withOrderNumberIs(number).limit(2)
            .comment("Load the complete synthetic Order before the governed delivery update")
            .purpose("Keep the original optimistic version and validate all scalar fields")
            .executeForList(context);
        require(orders.size() == 1, "Exactly one synthetic Order required for note change");
        orders.get(0).updateOrderNote(note);
        orders.get(0).auditAs("Change the synthetic Order note to verify committed delivery and recovery").save(context);
    }
    private static final class PlannedRollback extends RuntimeException { }
    private static final class PlannedDeliveryFailure extends RuntimeException { }
    private static final class ReadOnlyRejection extends RuntimeException { }

    private static void execute(String mode, Config config) throws Exception {
        if (mode.equals("init-source") || mode.equals("init-target")) {
            Path database = mode.equals("init-source") ? config.source() : config.target();
            require(!Files.exists(database), "Preserve existing database; choose a fresh owned path");
            try (var pool = pool(database)) {
                var sql = new JdbcSqlExecutor(pool);
                try (var runtime = runtime(pool, sql, null)) { context(runtime).ensureSchema(); }
                // Infrastructure only: startup constants must not become source events.
                new SqliteCommittedEventStore(sql).ensureSchema();
            }
            System.out.println("CASE004_BOOTSTRAP_PASS mode=" + mode);
            return;
        }
        if (mode.equals("target-write-denied")) {
            try (var pool = pool(config.target())) {
                var sql = new JdbcSqlExecutor(pool);
                try (var runtime = runtime(pool, sql, null)) {
                    var context = context(runtime);
                    new SqliteCommittedReceiver(sql, SOURCE, config.targetId(), config.model(),
                        Map.of(KEY_ID, key(config))).ensureSchema(context);
                    try { changeNote(context, config, "READ_ONLY_SENTINEL_NOT_COMMITTED"); }
                    catch (io.teaql.core.TeaQLRuntimeException failure) {
                        if (failure.getMessage().contains("READ_ONLY_TARGET")) throw new ReadOnlyRejection();
                        throw failure;
                    }
                    throw new IllegalStateException("Target ordinary mutation unexpectedly accepted");
                }
            }
        }
        require(Files.isRegularFile(config.source()), "Explicit source bootstrap required");
        try (var pool = pool(config.source())) {
            var sql = new JdbcSqlExecutor(pool);
            var recorder = new SqliteCommittedMutationRecorder(sql, SOURCE, config.model());
            try (var runtime = runtime(pool, sql, recorder)) {
                var context = context(runtime);
                if (mode.equals("seed")) {
                    seed(context, JSON.readTree(readBounded(config.fixture(), 65536)));
                    System.out.println("CASE004_SOURCE_SAVE_PASS orders=3 lines=6");
                } else if (mode.equals("update")) {
                    changeNote(context, config, "Delivered after snapshot boundary");
                    System.out.println("CASE004_SOURCE_UPDATE_PASS");
                } else if (mode.equals("rollback")) {
                    context.transaction(transaction -> {
                        try { changeNote(transaction, config, "ROLLBACK_SENTINEL_NOT_COMMITTED"); }
                        catch (Exception error) { throw new IllegalStateException(error); }
                        throw new PlannedRollback();
                    });
                    throw new IllegalStateException("Expected outer transaction failure");
                } else if (mode.equals("prepare") || mode.equals("snapshot") || mode.equals("snapshot-crash")
                        || mode.equals("snapshot-replay")) {
                    var snapshots = new SqliteCommittedSnapshotPublisher(sql, SOURCE, config.targetId(), config.model());
                    var prepared = snapshots.prepare(context, config.snapshotId(), "Copy actual committed Order state",
                        "Initialize the trusted target at one immutable snapshot boundary", LIMITS);
                    if (mode.equals("prepare")) {
                        System.out.println("CASE004_SNAPSHOT_PREPARED sequence=" + prepared.snapshot().sourceSequence());
                    } else if (mode.equals("snapshot-replay")) {
                        JsonNode ack = transfer(config, "snapshot",
                            SqliteCommittedReceiver.signSnapshot(KEY_ID, config.targetId(), key(config), prepared.snapshot()), false);
                        require(ack.path("duplicate").asBoolean(), "Actual receiver must acknowledge the original snapshot duplicate");
                        System.out.println("CASE004_SNAPSHOT_REPLAY_PASS sequence=" + ack.path("sourceSequence").asLong());
                    } else {
                        var result = snapshots.publish(context, config.snapshotId(), LIMITS, record -> {
                            try {
                                JsonNode ack = transfer(config, "snapshot", SqliteCommittedReceiver.signSnapshot(
                                    KEY_ID, config.targetId(), key(config), record), mode.equals("snapshot-crash"));
                                return JSON.treeToValue(ack, SqliteCommittedSnapshotPublisher.Receipt.class);
                            } catch (Exception error) { throw new IllegalStateException("Snapshot transport failed", error); }
                        });
                        require(result.acknowledged(), "Actual source snapshot acknowledgement required");
                        System.out.println("CASE004_SNAPSHOT_ACK_PASS sequence=" + result.snapshot().sourceSequence());
                    }
                } else if (mode.equals("publish") || mode.equals("publish-crash") || mode.equals("publish-fail")) {
                    var publisher = new SqliteCommittedOutboxPublisher(sql, SOURCE, config.targetId(), config.model());
                    int[] duplicates = {0};
                    var result = publisher.publishBatch(10, record -> {
                        if (mode.equals("publish-fail")) throw new PlannedDeliveryFailure();
                        try {
                            JsonNode ack = transfer(config, "event", SqliteCommittedReceiver.sign(
                                KEY_ID, config.targetId(), key(config), record), mode.equals("publish-crash"));
                            var outcome = JSON.treeToValue(ack, SqliteCommittedEventStore.InboxOutcome.class);
                            if (outcome.duplicate()) duplicates[0]++;
                            return outcome;
                        } catch (Exception error) { throw new IllegalStateException("Event transport failed", error); }
                    });
                    System.out.println("CASE004_PUBLISH_PASS acknowledged=" + result.acknowledged()
                        + " duplicate=" + duplicates[0] + " cursor=" + result.status().ackedSequence()
                        + " backlog=" + result.status().backlog());
                } else if (mode.equals("bad-signature")) {
                    var record = recorder.eventStore().outboxAfter(SOURCE, 0, 1).get(0);
                    var signed = SqliteCommittedReceiver.sign(KEY_ID, config.targetId(), key(config), record);
                    byte[] signature = signed.signature(); signature[0] ^= 1;
                    transfer(config, "event", new SqliteCommittedReceiver.Delivery(record, KEY_ID, config.targetId(), signature), false);
                    throw new IllegalStateException("Invalid signature unexpectedly accepted");
                } else {
                    throw new IllegalArgumentException("Unsupported trusted local command");
                }
            }
        }
    }
    public static void main(String[] args) {
        try {
            require(args.length == 2 || args.length == 3, "Expected command and trusted local configuration");
            Config config = Config.load(Path.of(args[1]));
            if (args[0].startsWith("receive-")) {
                require(args.length == 3, "Owned transport job directory required");
                receive(config, args[0].substring("receive-".length()), Path.of(args[2]));
            } else execute(args[0], config);
        } catch (PlannedRollback expected) {
            System.err.println("CASE004_PLANNED_ROLLBACK"); System.exit(17);
        } catch (PlannedDeliveryFailure expected) {
            System.err.println("CASE004_PLANNED_DELIVERY_FAILURE"); System.exit(18);
        } catch (ReadOnlyRejection expected) {
            System.err.println("CASE004_READ_ONLY_TARGET_REJECTED"); System.exit(19);
        } catch (SqliteCommittedReceiver.ReceiverException failure) {
            System.err.println("CASE004_RECEIVER_REJECTED code=" + failure.code()); System.exit(21);
        } catch (Exception failure) {
            failure.printStackTrace(System.err); System.exit(1);
        }
    }
}
