import { randomUUID } from "node:crypto";
import { z } from "zod";
import { trace } from "@opentelemetry/api";
import { UserContext } from "./teaql-ts";
import { SQLiteTeaQLClient } from "./teaql-node-sqlite";
import { Q } from "./generated/Q";
import { E } from "./generated/E";

export type Buyer = { tenant: string; buyer: string };
export const availabilityInput = z.strictObject({ order: z.string().min(1).max(64) });
export const submissionInput = z.strictObject({
  order: z.string().min(1).max(64), submission: z.uuid(), sku: z.string().min(1),
  quantity: z.number().int().positive(), revision: z.number().int().positive(),
});
type Review = z.infer<typeof submissionInput>;
export class Refusal extends Error {}

const provider = new SQLiteTeaQLClient(process.env.CASE_DB!);
provider.setRuntimeTelemetrySink({ record(info) {
  if (!trace.getActiveSpan()) return;
  const span = trace.getTracer("case005.sqlite").startSpan("teaql." + info.operation);
  span.setAttributes({ "db.system.name": "sqlite", "teaql.operation": info.operation,
    "teaql.outcome": info.executionOutcome ?? "success" });
  span.end();
} });
export function buyerContext(buyer: Buyer) {
  const context = new UserContext().insertResource("dataService", provider)
    .insertResource("buyer", buyer).insertResource("trustedTenant", buyer.tenant);
  context.userIdentifier = buyer.buyer;
  return context.withActiveRoot({ entity: "CommercePlatform", id: "1" });
}

// This service owns one SQLite writer. Queue complete operations so overlapping
// HTTP requests never use another request's transaction-bound connection.
let writer = Promise.resolve();
export function withWriter<T>(work: () => Promise<T>): Promise<T> {
  const current = writer.then(work);
  writer = current.then(() => {}, () => {});
  return current;
}

export async function seed() {
  const context = buyerContext({ tenant: "CEDAR", buyer: "fixture-loader" });
  await context.ensureSchema();
  const root = await Q.commercePlatforms().withIdIs("1").limit(1)
    .comment("Load the warehouse domain root").purpose("Seed the five-unit stock fixture").executeForOne(context);
  if (!root) throw new Error("Missing bootstrap warehouse");
  await context.transaction(async tx => {
    for (const [buyer, number] of [["BUYER-A", "PO-41"], ["BUYER-B", "PO-42"]]) {
      const order = await Q.customerOrders().comment("Open a purchasing order")
        .purpose("Prepare two competing four-unit requests").newEntity(tx);
      order.updateCommercePlatform("1");
      order.updateTenantCode("CEDAR");
      order.updateBuyerReference(buyer);
      order.updateOrderNumber(number);
      order.updateSkuCode("SKU-WIDGET");
      order.updateRequestedQuantity(4);
      await order.auditAs("Open the buyer's four-unit order").save(tx);
    }
    const stock = await Q.stockBalances().comment("Open the warehouse balance")
      .purpose("Supply the two competing orders").newEntity(tx);
    stock.updateCommercePlatform("1");
    stock.updateTenantCode("CEDAR");
    stock.updateSkuCode("SKU-WIDGET");
    stock.updateAvailableQuantity(5);
    await stock.auditAs("Receive five units at the warehouse").save(tx);
  });
}

async function readOrder(context: UserContext, number: string) {
  const actor = context.requireResource<Buyer>("buyer");
  const row = await Q.customerOrders().withTenantCodeIs(actor.tenant).withBuyerReferenceIs(actor.buyer)
    .withOrderNumberIs(number).limit(1).comment("Read the buyer's current order")
    .purpose("Authorize a reservation on this order").executeForOne(context);
  if (!row) throw new Refusal("ACCESS_DENIED");
  const order = E.customerOrder(row);
  return { id: String(order.id().eval()), sku: order.skuCode().eval()!,
    quantity: Number(order.requestedQuantity().eval()), revision: Number(order.version().eval()) };
}

async function readStock(context: UserContext, sku: string) {
  const actor = context.requireResource<Buyer>("buyer");
  const stock = await Q.stockBalances().withTenantCodeIs(actor.tenant).withSkuCodeIs(sku)
    .limit(1).comment("Read inventory for the authorized SKU").purpose("Check units available to reserve")
    .executeForOne(context);
  if (!stock) throw new Refusal("OUT_OF_STOCK");
  return stock;
}

export async function availability(context: UserContext, input: { order: string }) {
  const order = await readOrder(context, input.order);
  const stock = await readStock(context, order.sku);
  return { order: input.order, sku: order.sku, quantity: order.quantity, revision: order.revision,
    available: Number(E.stockBalance(stock).availableQuantity().eval()) };
}

export async function prepare(context: UserContext, input: { order: string }): Promise<Review> {
  return context.transaction(async tx => {
    const actor = tx.requireResource<Buyer>("buyer");
    const order = await readOrder(tx, input.order);
    const submission = randomUUID();
    const proposal = await Q.reservationProposals().comment("Allocate a business submission")
      .purpose("Persist exactly what the buyer will review").newEntity(tx);
    proposal.updateCustomerOrder(order.id);
    proposal.updateTenantCode(actor.tenant);
    proposal.updateBuyerReference(actor.buyer);
    proposal.updateSubmissionKey(submission);
    proposal.updateSkuCode(order.sku);
    proposal.updateRequestedQuantity(order.quantity);
    proposal.updateOrderRevision(order.revision);
    proposal.updateBuyerApproved(false);
    await proposal.auditAs("Present this order revision for buyer approval").save(tx);
    return { submission, order: input.order, sku: order.sku, revision: order.revision, quantity: order.quantity };
  });
}

async function review(context: UserContext, input: Review) {
  const actor = context.requireResource<Buyer>("buyer");
  const order = await readOrder(context, input.order);
  const row = await Q.reservationProposals().withSubmissionKeyIs(input.submission)
    .withTenantCodeIs(actor.tenant).withBuyerReferenceIs(actor.buyer).limit(1)
    .comment("Read this buyer's durable proposal").purpose("Bind the submitted payload to the reviewed snapshot")
    .executeForOne(context);
  if (!row) throw new Refusal("ACCESS_DENIED");
  const proposal = E.reservationProposal(row);
  if (String(proposal.customerOrderId().eval()) !== order.id || proposal.skuCode().eval() !== input.sku
      || Number(proposal.orderRevision().eval()) !== input.revision
      || Number(proposal.requestedQuantity().eval()) !== input.quantity) throw new Refusal("SUBMISSION_CONFLICT");
  return { row, proposal, order, actor };
}

function checkCurrent(order: { revision: number; sku: string; quantity: number }, input: Review) {
  if (order.revision !== input.revision || order.sku !== input.sku || order.quantity !== input.quantity)
    throw new Refusal("STALE_APPROVAL");
}

export async function approve(context: UserContext, input: Review) {
  return context.transaction(async tx => {
    const { row, proposal, order } = await review(tx, input);
    checkCurrent(order, input);
    if (!proposal.buyerApproved().eval()) {
      row.updateBuyerApproved(true);
      await row.auditAs("Buyer confirmed the exact reservation snapshot").save(tx);
    }
    return { approved: true };
  });
}

export async function reserve(context: UserContext, input: Review) {
  return context.transaction(async tx => {
    const { proposal, order, actor } = await review(tx, input);
    if (!proposal.buyerApproved().eval()) throw new Refusal("APPROVAL_REQUIRED");
    const receipt = await Q.stockReservations().withTenantCodeIs(actor.tenant).withSubmissionKeyIs(input.submission)
      .limit(1).comment("Find a committed reservation receipt").purpose("Replay a previously acknowledged or lost response")
      .executeForOne(tx);
    if (receipt) {
      const old = E.stockReservation(receipt);
      return { receipt: String(old.id().eval()), remaining: Number(old.remainingQuantity().eval()), order: input.order };
    }
    checkCurrent(order, input);
    const stock = await readStock(tx, input.sku);
    const available = Number(E.stockBalance(stock).availableQuantity().eval());
    if (available < input.quantity) throw new Refusal("OUT_OF_STOCK");
    const remaining = available - input.quantity;
    stock.updateAvailableQuantity(remaining);
    await stock.auditAs("Allocate the buyer's approved quantity").save(tx);
    const saved = await Q.stockReservations().comment("Issue a reservation receipt")
      .purpose("Commit the submission and inventory allocation together").newEntity(tx);
    saved.updateReservationProposal(String(proposal.id().eval()));
    saved.updateTenantCode(actor.tenant);
    saved.updateSubmissionKey(input.submission);
    saved.updateRemainingQuantity(remaining);
    await saved.auditAs("Issue the durable receipt for this allocation").save(tx);
    return { receipt: String(E.stockReservation(saved).id().eval()), remaining, order: input.order };
  });
}
