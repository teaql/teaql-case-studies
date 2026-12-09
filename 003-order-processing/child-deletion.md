# Does removing an item from an Order list delete it?

No deletion is implied by changing a loaded collection in this verified path.
Record deletion intent on the child, then save the composed graph with a
business audit reason. [order_child_deletion.py](order_child_deletion.py)
compares those operations on the same synthetic Order in separate processes.
This is the complete child-list scenario for TF-036.

The recorded profile is **public TeaQL Python 0.7.0, Python 3.10.12, Linux and
file SQLite**. Prerequisites and the initial fixture are in
[the Order workflow](workflow.md). [Root deletion](deletion.md) is a separate
continuation; neither example qualifies recovery or another runtime/provider.

## Run the comparison

From this case directory, with Python/venv and cargo-teaql 2.0.14 installed:

```sh
python3 verify_child_deletion.py --report .case-runs/child-deletion-first.json
```

Choose a fresh report name. The runner evaluates before generation, reads the
generated application instructions, requests current entity/action and field
Assist, then installs the pinned public dependencies. It performs bootstrap,
fixture seed and four comparison phases in six native processes. Business
phases run with `python -O`; independent SQL checks remain active. The owned
consumer, venv and bytecode are removed on success/failure. Its sibling evidence
directory retains the model, SQLite and complete diagnostics. Agents set
`TEAQL_SKILL_DIR` as described in the workflow to stamp provenance before each
model-aware request. The case UUID is preserved.

## Load the complete current graph

`load_order(context)` in [order_app.py](order_app.py) explicitly selects the
ordered child relation, bounds the parent and children, supplies a nonempty
comment/purpose, and refuses a truncated population. This fixture contains
Notebook and Pen. The trusted context supplies the provider, module and audit
sink; those resources do not come from business input.

```python
order = await load_order(context)
items = order.order_item_list()
target = next(v for v in items if E.order_item(v).sku_code().eval() == "SKU-NOTEBOOK")
```

Keep the generated library unchanged. The collection accessor and graph save
come from current Assist; `remove` is the native collection operation, not a
physical-delete command.

## Compare removal, marking and saving

First remove Notebook from the in-memory list and save the unmodified root:

```python
items.remove(target)
await order.audit_as("Verify list membership alone does not request deletion").save(context)
```

The in-memory list now has one member, but the actual mutation log and committed
audit count are both zero. Independent SQLite still has both live lines and
every original value. Collection membership alone did not create delete intent.

Next, in another process, load the complete graph and call only:

```python
target.mark_for_deletion()
```

With no save, there is again no mutation SQL or committed audit. Independent SQL
is identical to the initial fixture. Marking records pending intent only.

Finally load a fresh complete graph, retain the target in that graph, mark it,
and save the composed root once:

```python
target.mark_for_deletion()
await order.audit_as("Remove the abandoned Notebook line through the composed Order graph").save(context)
```

The actual native statement is a version-guarded child UPDATE affecting one row:

```sql
UPDATE order_item_data SET version = ? WHERE id = ? AND version = ?
```

A committed audit is emitted. There is no physical `DELETE`. The marked child's
original identity, relation and business values remain in storage with a
negative version; the parent and every other row stay unchanged. This example
isolates deletion mechanics: a production order-edit policy may also require
recomputing totals or rejecting deletion based on order status. Those business
rules are not supplied by changing list membership.

## Verify through another process and independent storage

A new process loads the explicit live relation and finds only Pen. A bounded
`Q.order_items().deleted_rows_only().with_sku_code_is('SKU-NOTEBOOK')` request,
with comment and purpose, finds the one retained child tombstone in this
synthetic fixture. It is inspection, not recovery or replacement creation.

The [native receipt](verification-2026-12-09.child-deletion.json) and
[captured output](child-deletion-diagnostics-2026-12-09.log) retain all four
phases. The independent checker compares all rows/columns of the four business
tables after every phase: remove-only and mark-only must match the initial
snapshot exactly; after the saved deletion only the selected child's version
may change to negative. Physical row counts and schema stay identical. All 24
original generated files retain their bytes, and scratch cleanup is confirmed.

Do not infer automatic orphan deletion, recursive cascade, recovery, physical
retention policy or other-runtime parity from these results. Generated-default
mutation-policy warnings remain visible; application authorization and business
invariants require their own setup and tests.
