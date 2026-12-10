# 005 — Inventory reservation with buyer approval

Two buyers see five widgets available. Each needs four. One reservation can succeed. If that buyer loses the reply, they can recover the same receipt.

## Problem and source

The synthetic stock fixture supplies the quantities and competing orders. This case adds two Agent clients and a buyer who can leave during approval and resume later. Both buyers need an answer that agrees with the warehouse ledger. [Original stock fixture](https://github.com/teaql/teaql-documentation-examples-and-evidence/blob/21f0773fa3ea79d26dc75a44902ea15e51462086/static/examples/order/p2-stock/fixture.json)

## Design

1. **Check the order.** An authenticated call to `checkAvailability` loads the buyer's order and its tenant's stock balance. The Vercel AI SDK and the Python LangChain MCP client call the same TypeScript handler. Its TeaQL `UserContext` gets the tenant and buyer from the server's credential map. [Tool adapters](server.mts) · [Business operations](reservations.ts)
2. **Wait for the buyer.** Before the LangGraph interrupt, the service assigns a submission UUID and saves the buyer, tenant, order ID, SKU, quantity and order revision. The buyer sees that snapshot. Only the separate buyer credential can approve it. The graph checkpoints in PostgreSQL with the inventory transaction already closed. A fresh Python process can resume the thread. [Workflow](workflow.py) · [Domain model](model.xml)
3. **Reserve or replay.** `submitReservation` rechecks order access and compares the input with the stored proposal. An authorized retry receives the committed receipt. Changed input with the same submission ID yields `SUBMISSION_CONFLICT`. A new allocation also requires current approval, the reviewed order revision and enough stock. The stock update and receipt insert use the same transaction-bound `UserContext`. The reservation table enforces a unique tenant/submission pair for this operation. [Reservation transaction](reservations.ts)
4. **Check the outcome.** The tool exports an OpenTelemetry span to local Langfuse. The TeaQL SQL execution sink supplies child observations for the queries and saves. The evaluator reads SQLite through a separate connection, checks tool outcomes and SQL children against the committed rows, then reads back the three dataset items, their trace associations and scores. [Evaluator](evaluation.py)
5. **Find the purchasing terms.** A separate PostgreSQL database holds passages and grants for specific contract revisions. The service authorizes the order, binds the authenticated tenant and buyer and the order's SKU, and ranks readable passages by cosine distance. The result carries the contract, revision, passage and quoted text. [Retrieval](contracts.ts) · [Synthetic passages and grants](terms.sql)

## Run

Use Linux, Git, Node.js 24 with npm, Python 3.12 with `venv` and pip, Bash, Docker with Compose, and `cargo-teaql` 2.0.14. Install the CLI with `cargo install cargo-teaql --version 2.0.14 --locked` if needed. The run uses the public generator, package indexes and container images. A deterministic model issues Vercel tool calls, so the case runs without a model-provider account.

```bash
git clone https://github.com/teaql/teaql-case-studies.git
cd teaql-case-studies/005-inventory-reservation
bash run.sh "$PWD/my-reservation-run.json"
```

Supply a new receipt path for each run. Set `CASE_PYTHON` to the Python 3.12 executable if it has another name. The runner snapshots the case inputs, evaluates the model, checks the generated source against the qualified digest, installs locked dependencies, type-checks the application and runs all four profiles. Its services use random credentials, a fresh Compose project and loopback ports. It removes the test databases, containers, volumes and temporary dependencies after the run. Docker's shared image cache follows the host's retention policy. [Runner](run.sh) · [Service definitions](compose.yaml)

## Verification results

On 2026-12-10, `PO-42` reserved four units and `PO-41` received `OUT_OF_STOCK`. An independent SQLite read found one unit left and a single receipt belonging to `PO-42`. The receipt includes the source and package versions, generated source digest, warehouse rows, trace IDs, dataset item IDs and scores. [Execution receipt](verification-2026-12-10.inventory.json)

| Profile | Observed result |
| --- | --- |
| Vercel and MCP tools | Both clients read 5 available and 4 requested. Both denied reads and submissions from the other tenant. Another buyer in the same tenant also received an access denial. |
| Approval, restart and replay | Fresh processes reopened both paused threads. An edited order returned `STALE_APPROVAL` and a reassigned order returned `ACCESS_DENIED`. Two simultaneous submissions produced one four-unit receipt and one remaining unit. A bridge dropped the winner's HTTP reply after commit. Recovery through MCP returned that receipt. Forcing the receipt insert to fail left all 5 units and zero receipts. |
| OpenTelemetry and Langfuse | The evaluator read back three scored items for the competing orders and the winner's retry. The winning trace contained a stock update and a receipt insert. The losing and replay traces contained reads only. |
| pgvector terms | Buyer A received contract `C-17`, revision 3, passage `p2`. A nearer passage from another tenant, another buyer's contract, the superseded revision and a different SKU were excluded. Buyer B received their own contract `C-99`. |

## Scope and limitations

The run covers one TypeScript service process and one SQLite writer. PostgreSQL stores workflow checkpoints and, in a separate database, contract passages. The two Python workflow processes compete through the service. The synthetic fixture uses one SKU and fixed three-dimensional vectors so the permission and ranking checks are repeatable. Either approved order can win the race. The durable JSON receipt captures the observations before the local Langfuse instance is removed.

Related cases cover the underlying seven-runtime stock fixture, a parent's independent confirmation, Agent tool grants and transaction outcomes. [Seven-runtime stock evidence](https://github.com/teaql/teaql-documentation-examples-and-evidence/blob/21f0773fa3ea79d26dc75a44902ea15e51462086/static/examples/order/p2-stock/evidence/native-sqlite-2026-10-28.json) · [Case 001 approval](../001-parent-confirmed-rsvp/verification-2026-12-07.json) · [Case 002 tools](../002-school-developer-journey/tool-boundary.md) · [Case 003 transactions](../003-order-processing/transaction-outcomes.md)
