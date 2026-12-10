# 005 — Inventory reservation with buyer approval

**Status: proposal.** The integration and acceptance checks below are planned.

## Problem and source

Two orders each need four units of the same item. Five units remain. A buyer
asks an assistant to check availability and reserve the stock. The buyer can
step away during approval, and the client can lose the reply after a successful
reservation. On return, the buyer needs to know which order holds the stock and
whether the request has already been processed.

The quantities and competing orders come from the public
[synthetic stock fixture](https://github.com/teaql/teaql-documentation-examples-and-evidence/blob/main/static/examples/order/p2-stock/fixture.json).
The approval and Agent clients are proposed additions.

## Design

Start with two application operations, check availability and submit a
reservation. The application explicitly selects its tools and input fields.
For each call, the service authenticates the caller and builds a TeaQL
`UserContext` to enforce tenant and buyer access. Both clients use the same
handlers backed by the generated Order APIs.

| Scenario | Integration | Acceptance target |
| --- | --- | --- |
| Share tools across Agent clients | Use the existing [TeaQL Vercel AI SDK adapter](https://github.com/teaql/teaql-ai-sdk) and the official [MCP TypeScript SDK](https://modelcontextprotocol.io/docs/sdk) for one TypeScript service. Connect a [Python LangChain MCP client](https://docs.langchain.com/oss/python/langchain/mcp). | Both clients see the same authorized availability result. A request from another tenant cannot read the order or reserve its stock. |
| Resume a reservation after approval | Use [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) with a persistent [checkpointer](https://docs.langchain.com/oss/python/langgraph/checkpointers). | Restart while waiting for approval. Recheck the actor's authority and the approved order, quantity and version on resume. An edited order requires fresh approval. |
| Trace a tool call and check its business result | Join the tool call to the TeaQL query or save with OpenTelemetry. Use [Langfuse OTLP tracing](https://langfuse.com/integrations/native/opentelemetry) and a [dataset](https://langfuse.com/docs/evaluation/experiments/datasets) for the competing-order and retry inputs. | A trace identifies the operation and outcome. An independent database read checks the winning order, one reservation receipt and one remaining unit. |
| Find the purchasing terms applicable to an order (optional) | Use [pgvector](https://github.com/pgvector/pgvector) in a separate PostgreSQL profile. Bind the search to the buyer's authorized documents. | The result cites the readable contract, revision and passage. A more similar passage from another tenant stays outside the result. |

Before requesting approval, the application allocates a business submission ID.
The approval identifies the buyer, tenant, order, quantity and version they
reviewed. Waiting for approval holds no database transaction. On submission,
the application authorizes access and checks for a receipt keyed by tenant,
operation and submission ID. A matching authorized retry returns the committed
result even if the previous reply was lost. Reusing the ID with different
inputs returns a conflict. For a new submission, check the approved version
and available stock, then persist the reservation and receipt in one
transaction.

## Run

The first milestone is a case-local, version-pinned TypeScript/SQLite runner
using the generated library, the Vercel client and the Python MCP client.
Its planned checks use the public five-unit fixture, submit the two different
orders and replay the winning submission after losing its response. The
LangGraph restart, Langfuse and PostgreSQL retrieval profiles each need their
own setup and execution results.

For a runnable approval example today, follow [Case 001's standalone run](../001-parent-confirmed-rsvp/README.md#run).

## Verification results

Case 005 is awaiting implementation and its first execution receipt. Related
runs already have scoped evidence:

- The [stock reservation receipt](https://github.com/teaql/teaql-documentation-examples-and-evidence/blob/21f0773fa3ea79d26dc75a44902ea15e51462086/static/examples/order/p2-stock/evidence/native-sqlite-2026-10-28.json) covers seven SQLite runtimes, 42 concurrency rounds and 392 database checks. It records the original inventory scenario.
- The [Case 001 Python/SQLite receipt](../001-parent-confirmed-rsvp/verification-2026-12-07.json) covers ten parent-confirmation scenarios, including changed approval contents and repeated queue preparation.
- [Case 002's trusted tool boundary](../002-school-developer-journey/tool-boundary.md) and [Case 003's transaction outcomes](../003-order-processing/transaction-outcomes.md) provide existing examples of tool grants and uncertain commit acknowledgement.

## Scope and limitations

Initial acceptance covers one SKU, one tenant-scoped reservation operation
and one transactional data source. The case distinguishes the workflow
checkpoint, the business receipt and the diagnostic trace. Inventory ownership
is established by the committed business rows. Document retrieval has its own
optional acceptance target.
