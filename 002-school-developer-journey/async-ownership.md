# Own the awaited Python School task

Create a School, read it in another process, then deliberately fail an
application task after its awaited read. In both paths, wait for the actual
SQLite service close and telemetry shutdown before the process reports its
result. This is the case tutorial for the 180-second Python native walkthrough;
a shorter feature overview does not replace that task.

The executed profile is public TeaQL Python **0.7.0**, Python **3.10.12**,
Linux x86_64 and file SQLite. It uses the original [model.xml](model.xml), with
Platform, School Type constants and School. This is independent of the additive
value-state/directory model and its application policies.

## Run the full example

Use the [quick-start prerequisites](quick-start.md#get-the-complete-example),
then run from this case directory with a fresh report name:

```sh
python3 verify_async_owned.py --report .case-runs/python-async-first.json
```

For agent work, load the current TeaQL Agent Kit and set `TEAQL_SKILL_DIR`.
The verifier stamps a working model immediately before evaluation, generation
and every model-aware Assist request. It requires zero errors, warnings and
suggestions, reads the generated console instructions, installs the pinned
public runtime and compiles the editable application. It then runs three real
processes, `create`, `read` and `fail`, against the same new database.

The runner retains databases, full diagnostics and structured results beside
its report in `.evidence/`. The generated consumer and its virtual environment
are owned temporary outputs and removed at exit; the model, application and
fixtures remain editable in this case. Do not reuse a previous report name or
erase an existing database to repeat creation.

## Make application setup the resource owner

[school_app.py](school_app.py) contains the trusted `create_context` factory.
It installs the generated runtime module, configures a file SQLite service and
attaches the application's audit sink. Business functions receive the trusted
context; they do not create another provider or accept one from input.

[school_async_owned.py](school_async_owned.py) calls that factory once and
retains the actual service and telemetry handles. Its `run_owned` coroutine
owns their lifetime. Importing the model library alone does not complete schema
readiness or create a business School.

The [consumer helper](async_consumer.py) records the current public generation,
entity/action and used-field Assist commands. API discovery does not inspect or
modify generated domain-library implementation. The exact workspace metadata
and dependency origin remain in each execution report.

## Await readiness before business work

The actual application begins its protected work with:

```python
await context.ensure_schema()
```

The event `schema-ready` is appended only after that await returns. This
establishes readiness for the recorded model/provider profile. It is not a
claim that any arbitrary migration, web host or connection pool is ready.

## Await the save and bounded read

In the `create` process, `await create_school(context, fixture)` uses the
original verified application function. It loads the seeded Platform, creates
a School through generated Q, uses the discovered field updaters and saves
with a business audit reason. The owner then awaits `read_school`.

The business read selects name, address and capacity, filters the fixture's
name, sorts by ID and limits the result to two rows. Nonblank comment and
purpose describe that bounded operation; execution takes the trusted context.
Generated E reads only its selected values. The stored School is Riverside
Primary School, capacity 800, ID 1 in this fresh database.

`business-complete` is appended after the native read returns. An owner cannot
close the service immediately after merely constructing a coroutine and still
claim that the query was awaited.

The `read` process starts its own context and provider and reads the same
persisted School. Its independent SQL snapshot equals the creation snapshot in
every row and column across Platform, School Type and School.

## Finish both owned cleanup operations

The real application uses this `finally` structure:

```python
finally:
    try:
        events.append('provider-close-start')
        await service.close()
        events.append('provider-close-finished')
    finally:
        events.append('telemetry-shutdown-start')
        await asyncio.to_thread(telemetry.shutdown)
        events.append('telemetry-shutdown-finished')
```

The event markers observe actual calls; no provider, query, close or telemetry
shutdown is mocked. Each finished marker is recorded after the corresponding
await completes. The nested `finally` keeps the owned telemetry shutdown path
present even if provider close raises; unexpected cleanup errors propagate and
fail verification.

`asyncio.run` owns the application coroutine. The process prints its structured
result only after that call completes or the explicit expected application
error has propagated through cleanup. The harness requires exactly one
provider-close call and one telemetry-shutdown call for each process.

## Exercise an application failure

The `fail` process first performs the same awaited read, then raises the
application-owned `TaskProbeFailure`. Its owner executes the actual cleanup
before that error leaves `run_owned`.

The outer harness catches only this exact control error and only for the
explicit `fail` phase. Its result says `taskOutcome: expected-application-error`
and retains the type/message. A generated/runtime/cleanup error is not
converted into that control result. The failure process runs under `python -O`;
all critical checks still use explicit runtime guards.

The ordered tail of every actual process is:

```text
provider-close-start
provider-close-finished
telemetry-shutdown-start
telemetry-shutdown-finished
```

The failing task also retains `planned-business-failure` immediately before
that cleanup tail. The independent three-table snapshot stays equal to the
creation snapshot, proving that read/error/cleanup do not change stored data.
A separate deliberately corrupted School database must fail the independent
oracle rather than being accepted as a good result.

## Read the scope correctly

The [primary receipt](verification-2026-12-09.async-owned.json) and
[literal tutorial execution](reader-async-owned-2026-12-09.json) identify the same
final run. The receipt records three native process results, actual cleanup event order,
exact source/model/dependency identities, all unchanged original generated
files and exit cleanup of the disposable consumer. The literal tutorial run
is identified separately from earlier development runs without double-counting
one execution.

These controls verify awaited application ownership under normal work and the
specific application-error path. They do not test forced task cancellation,
shutdown timeouts, a FastAPI/browser host, another provider, OTLP exporter
shutdown or a native C++ resource. The base generated mutation-policy warnings
remain in the captured diagnostics; this learning run approves no production
policy. Other runtimes keep their own native walkthroughs and evidence.
