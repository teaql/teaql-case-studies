import { Pool } from "pg";
import { z } from "zod";
import { availability, buyerContext, type Buyer } from "./reservations";

const terms = new Pool({ connectionString: process.env.CASE_TERMS_PG, max: 2 });
const search = z.strictObject({ order: z.string().min(1).max(64),
  vector: z.tuple([z.number(), z.number(), z.number()]).refine(v => v.some(n => n !== 0)) });

export async function purchasingTerms(context: ReturnType<typeof buyerContext>, body: unknown) {
  const input = search.parse(body);
  const buyer = context.requireResource<Buyer>("buyer");
  const order = await availability(context, { order: input.order });
  const result = await terms.query(`
    SELECT p.contract, p.revision, p.passage, p.body
      FROM passage p JOIN contract_reader r USING (tenant, contract, revision)
     WHERE p.tenant = $1 AND r.buyer = $2 AND p.sku = $3
     ORDER BY p.embedding <=> $4::vector, p.contract, p.passage
     LIMIT 1`, [buyer.tenant, buyer.buyer, order.sku, JSON.stringify(input.vector)]);
  return { citations: result.rows };
}
