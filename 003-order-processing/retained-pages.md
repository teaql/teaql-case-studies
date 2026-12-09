# Jump between Order pages using retained identities

Browse a fixed matching Order ID population in any page order, expire or
invalidate it deliberately, and observe what happens when an Order changes.
The example uses the original Order model and a fresh five-Order/seven-item
fixture. It retains identities, then fetches current values for each page.

**Release boundary:** public Python 0.7.0 returns the correct rows and total in
this example, but fails the capacity-observation assertion: an independent
COUNT overwrites the row plan and count accuracy. The complete strict example
passes only with the explicitly locked **unpublished runtime source candidate**.
The bundled retained-page Assist recipe is also a source-rendered candidate,
not deployed public Assist. Neither result establishes another runtime,
provider, authorization policy, row snapshot or distributed cache.

## Run the example with an explicit dependency choice

Install Git, Python **3.10** with venv/pip and cargo-teaql **2.0.14**, and use the
[current Agent Kit](https://github.com/teaql/teaql-agent-kit). For an agent run,
set `TEAQL_SKILL_DIR` to its `skills/build-teaql-app` directory. From a clone of
this repository, enter `003-order-processing`. Use fresh output paths:

```sh
python3 build_retained_runtime.py --output .case-runs/retained-runtime-first
python3 verify_retained_pages.py \
  --runtime-wheel .case-runs/retained-runtime-first/teaql-0.7.0-py3-none-any.whl \
  --report .case-runs/order-retained-source-first.json
```

The builder fetches the exact committed source in
[retained-runtime-source.json](retained-runtime-source.json), uses pinned build
tools and commit time, checks the wheel hash, and removes its private checkout,
build tree and venv after its children finish. The wheel and compact build
record remain. It does not publish a runtime. A different wheel is rejected.
The static metadata still says 0.7.0; `runtime_mode`, source revision, wheel
hash and local dependency origin identify the candidate.

The verifier evaluates a stamped working copy of the unchanged model before
public workspace generation, reads application instructions, obtains current
entity/action/used-field Assist, installs pinned public dependencies, then
replaces **only the runtime** with the locked wheel before business execution.
It leaves generated library files unchanged. Seed plus eight phases run in
nine real processes, with all feature phases under `python -O`. The final
source result must be PASS with `scratch_removed: true`.

To reproduce the **public release failure**, omit the override:

```sh
python3 verify_retained_pages.py --report .case-runs/order-retained-public-first.json
```

That command currently exits **1**, retaining all eight phase results and the
precise capacity diagnostic. It is not a successful public-package tutorial.
Databases, model/evaluation, Assist, original logs and independent state
snapshots remain in each report's `.evidence/` directory; disposable consumers
and venvs are removed. The [public receipt](verification-2026-12-10.retained-public.json),
[source receipt](verification-2026-12-10.retained-source.json) and
[literal reader record](reader-retained-2026-12-10.json) keep these identities separate.

## Assemble the application once

[order_app.py](order_app.py) owns the trusted module/provider/audit context and
[order_retained_pages.py](order_retained_pages.py) awaits schema readiness.
The [rendered recipe](retained-assist-customer-order.md) supplies the explicit
setup in [retained_setup.py](retained_setup.py):

```python
from teaql.runtime.context import InMemoryIdSetStore
store = InMemoryIdSetStore(max_entries=16, max_bytes=1048576)
install_customer_order_id_store(context, 'reader-a', store)
```

`reader-a` is a trusted fixture actor, not a caller-selected identity. Install a
store once at the application's chosen owner/lifetime; recreating it for every
page loses retention. This example's store has 16 entries and a 1 MiB cap.
[retained_store.py](retained_store.py) wraps that actual store to observe calls,
without manufacturing IDs. The owned provider and telemetry close in `finally`.
A new process creates a new in-memory store and must build again.

## Request a bounded page

The business request selects the values the UI needs, filters USD Orders,
orders total ascending with an ID tie-breaker and configures retention:

```python
request = (Q.customer_orders_minimal()
    .select_order_number().select_total_minor().select_order_note()
    .with_currency_code_is('USD')
    .order_by_total_minor_ascending().order_by_id_ascending()
    .offset(offset).limit(2)
    .optimize_pagination_with_id_set_config('order-browser', 300, 20))
page = await (request.count()
    .comment('Read one bounded Order page with retained ID membership')
    .purpose('Verify explicit page jumps, cache lifetime and the limits of retained identities')
    .execute_for_list(context))
retained_count, accuracy = context.id_set_count()
plan = context.id_set_plan()
```

The helper accepts nonnegative integer offsets, limits 1–10000, a nonblank
namespace, and positive integer TTL seconds/max IDs. Eight invalid configurations
are rejected by the application helper before SQL or store calls. These are
application input controls, not automatic authorization.

## Jump directly and inspect the real plan

The captured ordered IDs are `[4, 5, 1, 2, 3]`. The two zero-value Orders come
first; equal 3850-cent Orders are ordered by ID. Actual results are:

| Offset | IDs returned | Plan | Retained count / accuracy |
| --- | --- | --- | --- |
| 0 | 4, 5 | ID_SET_BUILD | 5 / EXACT |
| 4 | 3 | ID_SET_HIT | 5 / EXACT |
| 2 | 1, 2 | ID_SET_HIT | 5 / EXACT |
| 0 | 4, 5 | ID_SET_HIT | 5 / EXACT |
| 6 | empty | ID_SET_HIT | 5 / EXACT |

The first scan retains **all five matching IDs**, not just the first page.
Hits use the chosen IDs to fetch current rows. No independent COUNT is issued
for these exact sets; `.count()` uses their size. The out-of-range hit and a
separately retained empty population issue no row fetch. There is no timing or
large-dataset speed claim here.

## Bound lifetime, capacity and key scope

The expiry task sets a one-second TTL, really waits at least 1.1 seconds, then
observes BUILD again under the same hashed key and a later expiration. The main
example uses 300 seconds. Explicit invalidation also causes a rebuild.

With `max_ids=3`, the provider observes a fourth sentinel identity and does not
store an overflowing set. It falls back to the ordinary page plus an exact
COUNT. The source candidate keeps **LOWER_BOUND 4** distinct from the exact
page total **5**. Public 0.7.0 instead reports UNKNOWN/zero and an unsupported
shape plan after COUNT; that original diagnostic is retained. The source fix
preserves the row observation even when COUNT raises or fails validation.
See [runtime source review](https://github.com/teaql/teaql-python/pull/81) and
[Assist source review](https://github.com/teaql/teaql-code-gen/pull/361).

The native actor-A → actor-B → actor-A sequence is BUILD → BUILD → HIT.
Changing the buyer predicate builds a third key; returning to the original
predicate hits its prior set. Keys also bind runtime context/provider/resource
and query identity. Namespace, actor-key separation and TTL do not grant access
or invalidate revoked permissions; production policy requires its own tests.

## Keep membership separate from current values

The consistency task retains offset 2 as IDs `[1, 2]` with total 5. It then
commits a real audited note edit and inserts Order 6. The old set still yields
`[1, 2]` and total 5, but Order 1's **new note and version 2 are visible**.
A fresh namespace includes the insertion: offset 2 becomes `[6, 1]`, total 6.
Invalidating the original key produces the same rebuilt population.

The independent SQLite oracle compares every column in all four domain tables,
allows exactly the expected note/version/timestamp edit and one insertion,
and rejects a deliberately corrupted note. Read-only phases preserve storage.
Restart proves the in-memory lifetime boundary. These checks establish this
specific Linux/Python/SQLite path; they do not establish row-value snapshots,
deletion/revocation behavior, durable retention or cross-runtime parity.
