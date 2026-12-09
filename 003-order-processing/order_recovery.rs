//! A published-Rust consumer: recover the retained Order, never create a replacement.
use order_processing_service_core::teaql_core::Entity;
use order_processing_service_core::{
    service_runtime, AuditedSave, CustomerOrder, ServiceRuntimeConfig, TeaqlRuntime, E, Q,
};
use serde_json::{json, Value};
use std::error::Error;
use std::sync::{Arc, Mutex};
use teaql_runtime::{
    RawAuditEventKind, RuntimeError, SafeAuditEvent, SafeAuditEventSink, SqlLogOptions, UserContext,
};

const NUMBER: &str = "ORD-RECOVERY-1001";
const ORIGINAL: &str = "Retain this original Order";
const RECOVERED: &str = "Recovered original Order";
type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn require(ok: bool, message: &str) -> Result<()> {
    if !ok {
        return Err(message.into());
    }
    Ok(())
}

#[derive(Clone, Default)]
struct AuditSink(Arc<Mutex<Vec<SafeAuditEvent>>>);
impl AuditSink {
    fn count(&self) -> usize {
        self.0
            .lock()
            .expect("owned audit sink lock")
            .iter()
            .filter(|event| {
                matches!(
                    event.kind,
                    RawAuditEventKind::Created
                        | RawAuditEventKind::Updated
                        | RawAuditEventKind::Deleted
                        | RawAuditEventKind::Recovered
                )
            })
            .count()
    }
    fn total(&self) -> usize {
        self.0.lock().expect("owned audit sink lock").len()
    }
    fn only_schema_verified_since(&self, offset: usize) -> bool {
        self.0.lock().expect("owned audit sink lock")[offset..]
            .iter()
            .all(|event| event.kind == RawAuditEventKind::SchemaVerified)
    }
    fn kinds(&self) -> Vec<String> {
        self.0
            .lock()
            .expect("owned audit sink lock")
            .iter()
            .map(|event| format!("{:?}", event.kind))
            .collect()
    }
}
impl SafeAuditEventSink for AuditSink {
    fn on_safe_event(
        &self,
        _context: &UserContext,
        event: &SafeAuditEvent,
    ) -> std::result::Result<(), RuntimeError> {
        self.0
            .lock()
            .expect("owned audit sink lock")
            .push(event.clone());
        Ok(())
    }
}

async fn lookup(context: &impl TeaqlRuntime, deleted: bool) -> Result<Option<CustomerOrder>> {
    let query = Q::customer_orders()
        .with_order_number_is(NUMBER.to_owned())
        .limit(2);
    let query = if deleted {
        query.deleted_rows_only()
    } else {
        query
    };
    Ok(query
        .comment("Load the complete retained or live recovery-fixture Order")
        .purpose("Preserve authoritative identity and original version before mutation")
        .execute_for_one(context)
        .await?)
}

fn describe(order: &CustomerOrder) -> Result<Value> {
    Ok(json!({
        "id": E::customer_order(order).get_id().eval().ok_or("missing Order ID")?.to_string(),
        "version": E::customer_order(order).get_version().eval().ok_or("missing Order version")?,
        "number": E::customer_order(order).get_order_number().eval(),
        "note": E::customer_order(order).get_order_note().eval(),
        "totalMinor": E::customer_order(order).get_total_minor().eval()
    }))
}

fn safe_sql(context: &UserContext) -> Value {
    json!(context.sql_logs().iter().map(|entry| json!({
        "sql": entry.sql, "parameterCount":entry.params.len(), "affectedRows":entry.affected_rows
    })).collect::<Vec<_>>())
}

async fn recover_loaded(context: &impl TeaqlRuntime, id: u64) -> Result<Option<CustomerOrder>> {
    let Some(mut entity) = Q::customer_orders()
        .with_id_is(id)
        .deleted_rows_only()
        .limit(1)
        .comment("Load the complete tombstone for recovery")
        .purpose("Use its loaded negative version and the audited mutation ledger")
        .execute_for_one(context)
        .await?
    else {
        return Ok(None);
    };
    entity.mark_to_recover();
    entity.update_order_note(Some(RECOVERED.to_owned()));
    Ok(Some(
        entity
            .audit_as("Recover the original synthetic Order and annotate the recovery")
            .save(context)
            .await?,
    ))
}

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    require(
        args.len() == 3,
        "Usage: case003-order-recovery <database-path> <seed|delete|mark-only|recover|restart>",
    )?;
    let mut context = service_runtime(ServiceRuntimeConfig {
        database_url: format!("sqlite://{}", args[1]),
    })
    .await?;
    let audit = AuditSink::default();
    context.set_custom_event_sink(audit.clone());
    context.set_sql_log_options(SqlLogOptions::mutation_only());
    context.clear_sql_logs();
    context.ensure_schema().await?;
    let seeded = audit.count();
    let seeded_total = audit.total();
    context.clear_sql_logs();
    context.ensure_schema().await?;
    println!(
        "ORDER_RUST_READINESS_RESULT {}",
        json!({
            "firstMutationAudits":seeded,"secondMutationAudits":audit.count(),
            "allEventKinds":audit.kinds(),"secondEnsureSql":safe_sql(&context)
        })
    );
    require(
        audit.count() == seeded,
        "Repeated readiness duplicated a seed audit",
    )?;
    require(
        context.sql_logs().is_empty(),
        "Repeated readiness executed mutation SQL",
    )?;
    require(
        audit.only_schema_verified_since(seeded_total),
        "Repeated readiness emitted a non-verification event",
    )?;
    context.disable_sql_log();
    let value = match args[2].as_str() {
        "seed" => {
            require(
                lookup(&context, false).await?.is_none(),
                "Fresh fixture must have no Order",
            )?;
            let root = Q::commerce_platforms_minimal()
                .limit(2)
                .comment("Load the explicitly initialized commerce root ID")
                .purpose("Associate the recovery fixture with its trusted application root")
                .execute_for_one(&context)
                .await?
                .ok_or("missing commerce root")?;
            let root_id = E::commerce_platform(&root)
                .get_id()
                .eval()
                .ok_or("missing root ID")?;
            let mut order = Q::customer_orders()
                .comment("Initialize the synthetic recovery Order")
                .purpose("Verify recovery of this identity instead of replacement creation")
                .new_entity(&context)?;
            order.update_commerce_platform_id(root_id);
            order.update_order_status_to_draft();
            order.update_order_number(NUMBER.to_owned());
            order.update_buyer_reference("BUYER-RECOVERY".to_owned());
            order.update_currency_code("USD".to_owned());
            order.update_total_minor(0);
            order.update_order_note(Some(ORIGINAL.to_owned()));
            let reserved = E::customer_order(&order)
                .get_id()
                .eval()
                .ok_or("ID was not reserved before save")?;
            let persisted = order
                .audit_as("Create the single synthetic Order for the recovery comparison")
                .save(&context)
                .await?;
            require(
                E::customer_order(&persisted).get_id().eval() == Some(reserved),
                "Save replaced the reserved identity",
            )?;
            describe(&persisted)?
        }
        "delete" => {
            let mut order = lookup(&context, false)
                .await?
                .ok_or("missing live fixture")?;
            order.mark_for_deletion();
            order
                .audit_as("Soft delete the recovery-fixture Order")
                .save(&context)
                .await?;
            require(
                lookup(&context, false).await?.is_none(),
                "Deleted Order remains live",
            )?;
            let retained = lookup(&context, true)
                .await?
                .ok_or("missing retained tombstone")?;
            require(
                E::customer_order(&retained)
                    .get_version()
                    .eval()
                    .ok_or("missing version")?
                    < 0,
                "Tombstone version must be negative",
            )?;
            describe(&retained)?
        }
        "mark-only" => {
            let mut order = lookup(&context, true).await?.ok_or("missing tombstone")?;
            context.set_sql_log_options(SqlLogOptions::mutation_only());
            context.clear_sql_logs();
            let count = audit.count();
            order.mark_to_recover();
            require(
                context.sql_logs().is_empty() && audit.count() == count,
                "Mark-only recovery performed I/O or audit",
            )?;
            describe(&order)?
        }
        "recover" => {
            let mut stale = lookup(&context, true)
                .await?
                .ok_or("missing stale tombstone")?;
            let id = E::customer_order(&stale)
                .get_id()
                .eval()
                .ok_or("missing tombstone ID")?;
            let negative = E::customer_order(&stale)
                .get_version()
                .eval()
                .ok_or("missing negative version")?;
            let expected = negative
                .checked_abs()
                .and_then(|n| n.checked_add(1))
                .ok_or("version overflow")?;
            context.set_sql_log_options(SqlLogOptions::mutation_only());
            context.clear_sql_logs();
            let count = audit.count();
            let recovered = recover_loaded(&context, id)
                .await?
                .ok_or("recovery did not find the retained Order")?;
            require(
                E::customer_order(&recovered).get_id().eval() == Some(id),
                "Recovery created a replacement identity",
            )?;
            require(
                E::customer_order(&recovered).get_version().eval() == Some(expected),
                "Recovery must advance the root version once",
            )?;
            require(
                audit.count() == count + 1,
                "Recovery must emit one actual committed audit",
            )?;
            let recovery_sql = safe_sql(&context);
            require(
                context.sql_logs().iter().any(|e| {
                    e.affected_rows == Some(1)
                        && e.sql
                            .trim_start()
                            .to_ascii_uppercase()
                            .starts_with("UPDATE")
                        && e.sql.contains("version")
                }),
                "Require an actual version-guarded recovery UPDATE",
            )?;
            require(
                lookup(&context, true).await?.is_none(),
                "Recovered row remains in deleted population",
            )?;
            context.clear_sql_logs();
            let count = audit.count();
            stale.mark_to_recover();
            let rejected = stale
                .audit_as("Reject an independently loaded stale tombstone")
                .save(&context)
                .await;
            require(
                rejected.is_err(),
                "A stale tombstone was silently recovered again",
            )?;
            require(
                context
                    .sql_logs()
                    .iter()
                    .any(|e| e.affected_rows == Some(0) && e.sql.contains("version")),
                "Require real zero-row version SQL, not an unrelated error",
            )?;
            require(
                audit.count() == count,
                "Stale recovery emitted a committed audit",
            )?;
            let stale_sql = safe_sql(&context);
            let error = rejected.err().ok_or("missing conflict error")?.to_string();
            require(
                recover_loaded(&context, id).await?.is_none(),
                "A live row must not enter recovery",
            )?;
            require(
                recover_loaded(&context, id.checked_add(1).ok_or("ID overflow")?)
                    .await?
                    .is_none(),
                "Missing row must not create a replacement",
            )?;
            json!({"recovered":describe(&recovered)?,"recoverySql":recovery_sql,"staleSql":stale_sql,"staleError":error,"committedRecoveryAudits":1,"liveAndMissingNotRecovered":true})
        }
        "restart" => {
            let order = lookup(&context, false)
                .await?
                .ok_or("Recovery did not survive a new process")?;
            require(
                lookup(&context, true).await?.is_none(),
                "New process found a tombstone after recovery",
            )?;
            require(
                E::customer_order(&order).get_order_note().eval()
                    == Some(Some(RECOVERED.to_owned())),
                "Recovered note is missing",
            )?;
            describe(&order)?
        }
        _ => return Err("Unknown phase".into()),
    };
    println!(
        "ORDER_RUST_RECOVERY_RESULT {}",
        json!({"status":"PASS","phase":args[2],"value":value})
    );
    Ok(())
}
