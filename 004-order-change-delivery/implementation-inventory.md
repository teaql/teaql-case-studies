# Case004 implementation inventory

The complete four-entity model and existing audited three-Order graph producer
remain unchanged. This is an implementation inventory, not a working tutorial.

The delivery application reuses `CommittedOrderApp` for generated module/pool
assembly and its verified fixture graph save. Its additional business operation
loads a complete `customer_order` by the exact `order_number` field, with a bound
of two and nonempty comment/purpose, then changes only `order_note` and saves
with an audit reason. Current entity Query/Write Assist and selected-field Assist
confirm `Q.customerOrders()`, `withOrderNumberIs`, `limit`, `executeForList`,
`updateOrderNote` and `auditAs(...).save(context)`. No generated implementation
source is used for discovery or edited.

Trusted startup supplies explicit UTC, the actor, source/model/target identities
and a private deployment-owned key file. Public framework SPI and the separately
identified runtime source candidate supply `UserContext.transaction`, real
Outbox/Snapshot publishers and the authenticated model-checked SQLite receiver.
The transport is bounded local IPC between separate JVM processes using private
spool files. It is not an HTTP endpoint, TFP server, cloud transport or a claim
about another provider/runtime.

Planned fault points are before delivery and after the receiver has committed
but before the publisher records its ACK. Restart must redeliver the exact
immutable record; only the actual receiver may return its duplicate outcome.
Snapshot at a nonzero sequence must be followed by a real audited update and
tail apply. Replaying that original snapshot after tail apply must not rewind
domain state or checkpoints. An outer transaction failure must leave the
business update, Outbox and sequence uncommitted. These statements remain
requirements until the retained native commands and independent SQL checks pass.
