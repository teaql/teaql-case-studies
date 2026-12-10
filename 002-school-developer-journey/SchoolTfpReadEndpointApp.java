package com.example.schoolmanagementservice;

import com.fasterxml.jackson.core.JsonParser;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import io.teaql.core.Entity;
import io.teaql.runtime.AppAuditEventSink;
import io.teaql.runtime.DefaultUserContext;
import io.teaql.tfp.TfpEndpointException;
import io.teaql.tfp.TfpEndpointHandler;
import io.teaql.tfp.TrustedFederalContext;
import java.net.InetSocketAddress;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Development read-only TFP assembly. Not a generated or internet-facing server. */
public final class SchoolTfpReadEndpointApp {
    private static final ObjectMapper JSON = new ObjectMapper().enable(JsonParser.Feature.STRICT_DUPLICATE_DETECTION);
    private static final Set<String> FIELDS = Set.of("id", "version", "name", "address");
    private static final String PURPOSE = "View the authorized School profile";
    private final SchoolNativeApp.Owner owner;
    private final TfpEndpointHandler endpoint;
    private final JsonNode credentials;
    private final List<Map<String, Object>> observations = java.util.Collections.synchronizedList(new ArrayList<>());

    private SchoolTfpReadEndpointApp(SchoolNativeApp.Owner owner, JsonNode credentials) {
        this.owner = owner;
        this.credentials = credentials;
        this.endpoint = new TfpEndpointHandler(owner.provider, JSON);
    }
    private JsonNode authenticate(HttpExchange exchange) {
        var headers = exchange.getRequestHeaders().get("Authorization");
        if (headers == null || headers.size() != 1 || !headers.get(0).startsWith("Bearer "))
            throw new TfpEndpointException("TFP_UNAUTHORIZED", "Request rejected");
        String token = headers.get(0).substring(7);
        if (token.length() > 128 || !credentials.path("principals").has(token))
            throw new TfpEndpointException("TFP_UNAUTHORIZED", "Request rejected");
        JsonNode principal = credentials.path("principals").get(token);
        if (!principal.path("role").asText().equals("reader"))
            throw new TfpEndpointException("TFP_POLICY_VIOLATION", "Request rejected");
        return principal;
    }
    private Map<String, Object> query(HttpExchange exchange) throws Exception {
        JsonNode principal = authenticate(exchange);
        byte[] bytes = exchange.getRequestBody().readNBytes(16385);
        if (bytes.length > 16384) throw new TfpEndpointException("TFP_INVALID_REQUEST", "Request rejected");
        JsonNode request = JSON.readTree(bytes);
        if (request == null || !request.isObject() || !request.path("limitValue").isIntegralNumber()
                || !request.path("limitValue").canConvertToInt()
                || request.path("limitValue").asInt() < 1 || request.path("limitValue").asInt() > 2
                || !request.path("purposeText").asText().equals(PURPOSE)
                || !request.path("selectItems").isArray() || request.path("selectItems").isEmpty())
            throw new TfpEndpointException("TFP_POLICY_VIOLATION", "Request rejected");
        var selected = new java.util.LinkedHashSet<String>();
        for (JsonNode item : request.path("selectItems")) {
            if (!item.isTextual() || !FIELDS.contains(item.asText()) || !selected.add(item.asText()))
                throw new TfpEndpointException("TFP_FORBIDDEN_FIELD", "Request rejected");
        }
        long platform = principal.path("platformId").asLong();
        SchoolNativeApp.require(platform > 0, "Private deployment platform required");
        var context = new DefaultUserContext(owner.runtime);
        context.putAttribute(SchoolNativeApp.ACTOR, principal.path("actor").asText());
        context.putAttribute(AppAuditEventSink.class.getName(), owner.context.getAttribute(
            AppAuditEventSink.class.getName(), AppAuditEventSink.class));
        var readable = Map.of("id", "id", "version", "version", "name", "name", "address", "address");
        var trusted = new TrustedFederalContext("platform", platform, principal.path("actor").asText(), PURPOSE,
            Set.of("School"), Map.of("School", readable), Map.of(), Map.of(), 2);
        Map<String, Object> response = endpoint.handleQuery(context, trusted, bytes);
        // HTTP serialization is application-owned: emit only approved selected
        // scalar values, not arbitrary JavaBean getters or protected runtime state.
        var data = new ArrayList<Map<String, Object>>();
        for (Object value : (Iterable<?>) response.get("data")) {
            if (!(value instanceof Entity entity)) throw new IllegalStateException("Expected actual native entity rows");
            var row = new LinkedHashMap<String, Object>();
            for (String name : selected) row.put(name, entity.getProperty(name));
            data.add(row);
        }
        observations.add(Map.of("actor", principal.path("actor").asText(), "operation", "query", "rows", data.size()));
        return Map.of("data", data, "facets", response.getOrDefault("facets", Map.of()));
    }
    private void handle(HttpExchange exchange) {
        int status = 200;
        Object response;
        try {
            if (!exchange.getRequestURI().getPath().equals("/query") || exchange.getRequestURI().getRawQuery() != null
                    || !exchange.getRequestMethod().equals("POST"))
                throw new TfpEndpointException("TFP_INVALID_REQUEST", "Request rejected");
            response = query(exchange);
        } catch (TfpEndpointException error) {
            status = error.getCode().equals("TFP_UNAUTHORIZED") ? 401 : 400;
            response = Map.of("code", error.getCode(), "message", "Request rejected");
        } catch (com.fasterxml.jackson.core.JsonProcessingException error) {
            status = 400;
            response = Map.of("code", "TFP_INVALID_REQUEST", "message", "Request rejected");
        } catch (Exception error) {
            status = 500;
            response = Map.of("code", "TFP_EXECUTION_FAILED", "message", "TFP request failed");
        }
        try {
            byte[] body = JSON.writeValueAsBytes(response);
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, body.length);
            exchange.getResponseBody().write(body);
        } catch (Exception ignored) {
            // The owning probe checks actual client responses and process outcomes.
        } finally { exchange.close(); }
    }
    public static void main(String[] args) throws Exception {
        SchoolNativeApp.require(args.length == 4, "Use database private-credentials ready-file result-file");
        Path database = Path.of(args[0]), ready = Path.of(args[2]), result = Path.of(args[3]);
        SchoolNativeApp.require(Files.isRegularFile(database) && !Files.exists(ready) && !Files.exists(result),
            "Preserve existing evidence and use a seeded native database");
        JsonNode credentials = JSON.readTree(Files.readAllBytes(Path.of(args[1])));
        var workers = Executors.newFixedThreadPool(2);
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var outcome = new LinkedHashMap<String, Object>();
        try (var owner = new SchoolNativeApp.Owner(database, false, "school-server-startup")) {
            var app = new SchoolTfpReadEndpointApp(owner, credentials);
            server.createContext("/", app::handle);
            server.setExecutor(workers);
            server.start();
            Files.write(ready, JSON.writeValueAsBytes(Map.of("baseUrl", "http://127.0.0.1:" + server.getAddress().getPort())));
            System.out.println("SCHOOL_TFP_READY");
            System.out.flush();
            try { System.in.read(); }
            finally {
                server.stop(0);
                workers.shutdown();
                if (!workers.awaitTermination(5, TimeUnit.SECONDS)) {
                    workers.shutdownNow();
                    SchoolNativeApp.require(workers.awaitTermination(5, TimeUnit.SECONDS), "Owned HTTP workers must finish");
                }
            }
            outcome.put("requests", app.observations);
            outcome.put("mutation_audits", owner.audits);
            outcome.put("server_stopped", true);
            outcome.put("workers_terminated", workers.isTerminated());
        } finally {
            server.stop(0);
            workers.shutdownNow();
        }
        outcome.put("cleanup", java.util.List.of("runtime-closed", "pool-closed"));
        outcome.put("status", "PASS_PROCESS_LIFECYCLE_ONLY");
        Files.write(result, JSON.writeValueAsBytes(outcome));
    }
}
