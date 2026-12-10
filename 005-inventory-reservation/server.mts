import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { randomUUID } from "node:crypto";
import { writeFileSync } from "node:fs";
import Database from "better-sqlite3";
import { trace } from "@opentelemetry/api";
import { BatchSpanProcessor, NodeTracerProvider } from "@opentelemetry/sdk-trace-node";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-proto";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { createTeaQLTools, defineTeaQLCapability } from "@teaql/ai-sdk";
import { generateText } from "ai";
import { MockLanguageModelV4 } from "ai/test";
import { z } from "zod";
import { purchasingTerms } from "./contracts";
import { approve, availability, availabilityInput, buyerContext, prepare, Refusal,
  reserve, seed, submissionInput, withWriter, type Buyer } from "./reservations";

const collector = new URL(process.env.CASE_LANGFUSE!);
if (collector.hostname !== "127.0.0.1") throw new Error("Expected the local case collector");
const key = Buffer.from(process.env.CASE_PUBLIC_KEY + ":" + process.env.CASE_SECRET_KEY).toString("base64");
const telemetry = new NodeTracerProvider({ spanProcessors: [new BatchSpanProcessor(new OTLPTraceExporter({
  url: collector.origin + "/api/public/otel/v1/traces", headers: { Authorization: "Basic " + key },
}), { scheduledDelayMillis: 100 })] });
telemetry.register();
const actors: Record<string, Buyer & { role: "agent" | "buyer" }> = JSON.parse(process.env.CASE_ACTORS!);
type Context = ReturnType<typeof buyerContext>;
type ToolName = "checkAvailability" | "submitReservation";
const r = z.strictObject({ tool: z.enum(["checkAvailability", "submitReservation"]), input: z.unknown() });

async function invoke(context: Context, name: ToolName, input: unknown) {
  return trace.getTracer("case005.tools").startActiveSpan(name, async span => {
    const traceId = span.spanContext().traceId;
    span.setAttributes({ "langfuse.trace.name": name, "langfuse.observation.type": "tool" });
    try {
      const data = await withWriter(async () => name === "checkAvailability"
        ? availability(context, availabilityInput.parse(input))
        : reserve(context, submissionInput.parse(input)));
      span.setAttribute("langfuse.observation.output", JSON.stringify({ status: "OK" }));
      return { status: "OK", data, traceId };
    } catch (error) {
      if (!(error instanceof Refusal)) throw error;
      span.setAttribute("langfuse.observation.output", JSON.stringify({ status: error.message }));
      return { status: error.message, traceId };
    } finally { span.end(); }
  });
}

const readDescription = "Check current availability for one of the buyer's orders.";
const writeDescription = "Submit the exact reservation the buyer approved.";
const capabilities = [
  defineTeaQLCapability({ name: "checkAvailability", description: readDescription, risk: "read",
    inputSchema: availabilityInput, execute: ({ context, input }) => invoke(context, "checkAvailability", input) }),
  defineTeaQLCapability({ name: "submitReservation", description: writeDescription, risk: "write",
    inputSchema: submissionInput, execute: ({ context, input }) => invoke(context, "submitReservation", input) }),
];

async function vercel(context: Context, body: unknown) {
  const { tool, input } = r.parse(body);
  const model = new MockLanguageModelV4({ doGenerate: {
    content: [{ type: "tool-call", toolCallId: randomUUID(), toolName: tool, input: JSON.stringify(input) }],
    finishReason: { unified: "tool-calls", raw: "tool_calls" },
    usage: { inputTokens: { total: 0, noCache: 0, cacheRead: 0, cacheWrite: 0 },
      outputTokens: { total: 0, text: 0, reasoning: 0 } }, warnings: [],
  } });
  const result = await generateText({ model, tools: createTeaQLTools({ context, capabilities }),
    prompt: "Exercise the selected purchasing tool.", maxRetries: 0 });
  const call = result.toolResults[0];
  if (!call) throw new Refusal("INVALID_TOOL_CALL");
  return call.output;
}

async function mcp(context: Context, req: IncomingMessage, res: ServerResponse, body: unknown) {
  const server = new McpServer({ name: "buyer-reservations", version: "1.0.0" });
  function mcpCall(name: ToolName) {
    return async (input: unknown) => {
      const result = await invoke(context, name, input);
      return { content: [{ type: "text" as const, text: JSON.stringify(result) }], structuredContent: result };
    };
  }
  server.registerTool("checkAvailability", { description: readDescription, inputSchema: availabilityInput }, mcpCall("checkAvailability"));
  server.registerTool("submitReservation", { description: writeDescription, inputSchema: submissionInput }, mcpCall("submitReservation"));
  const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
  res.once("close", () => { void server.close(); });
  await server.connect(transport);
  await transport.handleRequest(req, res, body);
}

function reply(res: ServerResponse, status: number, data: unknown) {
  res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(data));
}

await seed();
const migrations = new Database(process.env.CASE_DB!);
migrations.exec(`
  CREATE UNIQUE INDEX reservation_submission ON stock_reservation_data(tenant_code, submission_key);
  CREATE UNIQUE INDEX proposal_submission ON reservation_proposal_data(tenant_code, submission_key);
  CREATE UNIQUE INDEX warehouse_sku ON stock_balance_data(tenant_code, sku_code);
  CREATE UNIQUE INDEX purchasing_order ON customer_order_data(tenant_code, order_number);
`);
migrations.close();

const service = createServer(async (req, res) => {
  try {
    const token = req.headers.authorization?.match(/^Bearer ([a-zA-Z0-9_-]+)$/)?.[1];
    const actor = token && Object.hasOwn(actors, token) ? actors[token] : undefined;
    if (!actor) return reply(res, 401, { status: "ACCESS_DENIED" });
    if (req.method !== "POST") return reply(res, 405, { status: "METHOD_NOT_ALLOWED" });
    const expectedRole = req.url === "/approve" ? "buyer" : "agent";
    if (actor.role !== expectedRole) return reply(res, 403, { status: "ACCESS_DENIED" });
    let payload = "";
    for await (const chunk of req) {
      payload += chunk;
      if (payload.length > 32768) return reply(res, 413, { status: "INPUT_TOO_LARGE" });
    }
    const body: unknown = JSON.parse(payload);
    const context = buyerContext({ tenant: actor.tenant, buyer: actor.buyer });
    switch (req.url) {
      case "/mcp": return await mcp(context, req, res, body);
      case "/vercel": return reply(res, 200, await vercel(context, body));
      case "/terms": return reply(res, 200, await withWriter(() => purchasingTerms(context, body)));
      case "/prepare": return reply(res, 200, await withWriter(() => prepare(context, availabilityInput.parse(body))));
      case "/approve": return reply(res, 200, await withWriter(() => approve(context, submissionInput.parse(body))));
      default: return reply(res, 404, { status: "UNKNOWN_ROUTE" });
    }
  } catch (error) {
    if (error instanceof Refusal) return reply(res, 409, { status: error.message });
    if (error instanceof z.ZodError || error instanceof SyntaxError) return reply(res, 400, { status: "INVALID_INPUT" });
    console.error(error instanceof Error ? error.message : "Unexpected request failure");
    return reply(res, 500, { status: "INTERNAL_ERROR" });
  }
});
service.listen(0, "127.0.0.1", () => {
  const address = service.address();
  if (!address || typeof address === "string") throw new Error("Missing listening address");
  writeFileSync(process.env.CASE_ADDRESS!, "http://127.0.0.1:" + address.port, { flag: "wx" });
});
process.on("SIGTERM", () => {
  service.close(async () => { await telemetry.shutdown(); });
  service.closeIdleConnections();
});
