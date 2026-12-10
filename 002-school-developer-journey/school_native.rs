//! Whole School task through discovered public Rust APIs; application-owned source.
use school_management_service_core::teaql_core::Entity;
use school_management_service_core::{
    generated_json_field_naming_profile, service_runtime, AuditedSave, Platform, School,
    ServiceRuntimeConfig, TeaqlRuntime, E, Q,
};
use serde_json::{json, Value};
use std::{
    error::Error,
    path::Path,
    sync::{Arc, Mutex},
};
use teaql_runtime::{
    RawAuditEventKind, RuntimeError, SafeAuditEvent, SafeAuditEventSink, UserContext,
};
type Result<T> = std::result::Result<T, Box<dyn Error>>;
fn require(ok: bool, message: &str) -> Result<()> {
    if !ok {
        return Err(message.into());
    }
    Ok(())
}
#[derive(Clone, Default)]
struct Audit(Arc<Mutex<Vec<SafeAuditEvent>>>);
impl SafeAuditEventSink for Audit {
    fn on_safe_event(
        &self,
        _context: &UserContext,
        event: &SafeAuditEvent,
    ) -> std::result::Result<(), RuntimeError> {
        self.0.lock().expect("owned audit sink").push(event.clone());
        Ok(())
    }
}
impl Audit {
    fn mutations(&self) -> usize {
        self.0
            .lock()
            .expect("owned audit sink")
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
}
async fn platform(context: &impl TeaqlRuntime, value: &Value) -> Result<Platform> {
    let mut entity = Q::platforms()
        .comment("Create the synthetic School Platform")
        .purpose("Own the complete native School fixture")
        .new_entity(context)?;
    entity.update_name(
        value["name"]
            .as_str()
            .ok_or("Platform name required")?
            .to_owned(),
    );
    entity.update_base_url(
        value["base_url"]
            .as_str()
            .ok_or("Platform URL required")?
            .to_owned(),
    );
    Ok(entity
        .audit_as("Create the synthetic native School Platform")
        .save(context)
        .await?)
}
async fn school(context: &impl TeaqlRuntime, platform_id: u64, value: &Value) -> Result<School> {
    let mut entity = Q::schools()
        .comment("Create the complete native School")
        .purpose("Populate every business field under its explicit Platform")
        .new_entity(context)?;
    entity.update_platform_id(platform_id);
    entity.update_school_type_to_primary();
    entity.update_name(
        value["name"]
            .as_str()
            .ok_or("School name required")?
            .to_owned(),
    );
    entity.update_address(
        value["address"]
            .as_str()
            .ok_or("School address required")?
            .to_owned(),
    );
    entity.update_established_date(
        value["established_date"]
            .as_str()
            .ok_or("School date required")?
            .parse::<chrono::NaiveDate>()?,
    );
    entity.update_student_capacity(
        value["student_capacity"]
            .as_i64()
            .ok_or("School capacity required")?,
    );
    entity.update_active(value["active"].as_bool().ok_or("School active required")?);
    Ok(entity
        .audit_as("Create the whole synthetic native School")
        .save(context)
        .await?)
}
async fn find(context: &impl TeaqlRuntime, id: u64, platform_id: u64) -> Result<Option<School>> {
    Ok(Q::schools()
        .with_id_is(id)
        .with_platform_matching(Q::platforms().with_id_is(platform_id))
        .limit(2)
        .comment("Load the complete School in its explicit Platform")
        .purpose("Keep authoritative fields and original optimistic version")
        .execute_for_one(context)
        .await?)
}
fn describe(context: &UserContext, entity: &School) -> Result<Value> {
    // The public typed JSON codec exposes managed temporal carriers without
    // inventing a Timestamp accessor or substituting a NotLoaded default.
    let encoded = context.encode_entity_json(entity, generated_json_field_naming_profile())?;
    let wire: Value = serde_json::from_str(&encoded)?;
    let created = wire
        .get("createTime")
        .ok_or("Selected createTime required")?;
    let updated = wire
        .get("updateTime")
        .ok_or("Selected updateTime required")?;
    require(
        !created.is_null() && !updated.is_null(),
        "Managed timestamps cannot be null",
    )?;
    Ok(json!({
        "id": E::school(entity).get_id().eval().ok_or("School ID required")?,
        "version": E::school(entity).get_version().eval().ok_or("School version required")?,
        "name": E::school(entity).get_name().eval().ok_or("School name required")?,
        "address": E::school(entity).get_address().eval().ok_or("School address required")?,
        "established_date": E::school(entity).get_established_date().eval().ok_or("School date required")?.to_string(),
        "student_capacity": E::school(entity).get_student_capacity().eval().ok_or("School capacity required")?,
        "active": E::school(entity).get_active().eval().ok_or("School active required")?,
        "platform_id": E::school(entity).get_platform_id().eval().ok_or("School Platform required")?,
        "school_type_id": E::school(entity).get_school_type_id().eval().ok_or("SchoolType required")?,
        "create_time_wire": created, "update_time_wire": updated
    }))
}
fn sqlite_fds(database: &Path) -> Result<usize> {
    let database = database.canonicalize()?;
    let mut count = 0;
    for entry in std::fs::read_dir("/proc/self/fd")? {
        if let Ok(target) = std::fs::read_link(entry?.path()) {
            let name = target.to_string_lossy();
            let base = database.to_string_lossy();
            if name == base
                || ["-journal", "-wal", "-shm"]
                    .iter()
                    .any(|suffix| name == format!("{base}{suffix}"))
            {
                count += 1;
            }
        }
    }
    Ok(count)
}
#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    require(args.len() == 5, "Use phase database fixture identities")?;
    let phase = &args[1];
    let database = Path::new(&args[2]);
    let identities = Path::new(&args[4]);
    let fixture: Value = serde_json::from_slice(&std::fs::read(&args[3])?)?;
    let seed = phase == "seed";
    require(
        if seed {
            !database.exists() && !identities.exists()
        } else {
            database.is_file() && identities.is_file()
        },
        "Fresh seed required; preserve existing business databases",
    )?;
    let audit = Audit::default();
    let mut output;
    {
        let mut context = service_runtime(ServiceRuntimeConfig {
            database_url: format!("sqlite://{}", database.display()),
        })
        .await?;
        context.set_custom_event_sink(audit.clone());
        context.insert_named_resource("school.localOperator", format!("school-native-{phase}"));
        if seed {
            context.ensure_schema().await?;
        }
        let before = audit.mutations();
        if seed {
            let a = platform(&context, &fixture["platforms"][0]).await?;
            let b = platform(&context, &fixture["platforms"][1]).await?;
            let pa = E::platform(&a)
                .get_id()
                .eval()
                .ok_or("Platform A ID required")?;
            let pb = E::platform(&b)
                .get_id()
                .eval()
                .ok_or("Platform B ID required")?;
            let first = school(&context, pa, &fixture["schools"][0]).await?;
            let second = school(&context, pb, &fixture["schools"][1]).await?;
            let ids = json!({"platform_a":pa,"platform_b":pb,
                "school_a":E::school(&first).get_id().eval().ok_or("School A ID required")?,
                "school_b":E::school(&second).get_id().eval().ok_or("School B ID required")?});
            std::fs::write(identities, serde_json::to_vec_pretty(&ids)?)?;
        }
        let ids: Value = serde_json::from_slice(&std::fs::read(identities)?)?;
        let a = ids["platform_a"].as_u64().ok_or("Platform A ID required")?;
        let b = ids["platform_b"].as_u64().ok_or("Platform B ID required")?;
        let first = ids["school_a"].as_u64().ok_or("School A ID required")?;
        let second = ids["school_b"].as_u64().ok_or("School B ID required")?;
        require(
            find(&context, first, b).await?.is_none() && find(&context, second, a).await?.is_none(),
            "Same ID cannot cross the explicit Platform predicate",
        )?;
        if phase == "update" {
            let mut entity = find(&context, first, a)
                .await?
                .ok_or("Current School required before edit")?;
            let version = E::school(&entity)
                .get_version()
                .eval()
                .ok_or("Original version required")?;
            entity.update_address(
                fixture["schools"][0]["updated_address"]
                    .as_str()
                    .ok_or("Corrected address required")?
                    .to_owned(),
            );
            let saved = entity
                .audit_as("Correct the reviewed School address")
                .save(&context)
                .await?;
            require(
                E::school(&saved).get_version().eval() == Some(version + 1),
                "One audited save advances one version",
            )?;
        } else {
            require(seed || phase == "read", "Unknown native phase")?;
        }
        let expected = if seed {
            4
        } else if phase == "update" {
            1
        } else {
            0
        };
        require(
            audit.mutations() - before == expected,
            "Exact business mutation audit count",
        )?;
        let first = find(&context, first, a)
            .await?
            .ok_or("School A readback required")?;
        let second = find(&context, second, b)
            .await?
            .ok_or("School B readback required")?;
        output = json!({"phase":phase,"schools":[describe(&context,&first)?,describe(&context,&second)?],
            "ids":ids,"bootstrap_mutations_observed":before,"business_mutation_events":expected,
            "sqlite_fds_before_drop":sqlite_fds(database)?});
        require(
            sqlite_fds(database)? > 0,
            "Observe an actual owned SQLite handle before context drop",
        )?;
    }
    for _ in 0..100 {
        if sqlite_fds(database)? == 0 {
            break;
        }
        tokio::time::sleep(std::time::Duration::from_millis(20)).await;
    }
    let after = sqlite_fds(database)?;
    require(
        after == 0,
        "All owned SQLite handles must close after the runtime scope ends",
    )?;
    output["sqlite_fds_after_drop"] = json!(after);
    output["status"] = json!("PASS_NATIVE_ONLY");
    println!("SCHOOL_RUST_RESULT {}", serde_json::to_string(&output)?);
    Ok(())
}
