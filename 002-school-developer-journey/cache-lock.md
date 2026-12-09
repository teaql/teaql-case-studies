# Cache a School view and verify local lock boundaries

Read the persisted School, cache a selected plain view, change its real capacity,
then decide when that cached view becomes fresh. In the same application, test
what a local lock excludes and where its process boundary ends. This task runs
published TeaQL Python 0.7.0 on Linux/Python 3.10 with file SQLite. It does not
configure a remote cache or distributed lock provider.

## Run the complete task

Use the [quick-start prerequisites](quick-start.md): Python 3.10 with venv/pip,
cargo-teaql 2.0.14, access to the public Generation Service and PyPI, and the
current [TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit). Set
`TEAQL_SKILL_DIR` to its absolute `skills/build-teaql-app` directory. From this
case directory, choose a new report path:

```sh
python3 verify_cache_lock.py --report .case-runs/cache-lock-final.json
```

The runner evaluates the complete unchanged [model.xml](model.xml), generates
the advertised application, reads its instructions and requests progressive
entity/field Assist before native work. It installs the pinned public package,
checks all 92 framework modules against the immutable wheel and retains the 22
original generated files unchanged. Four application processes and one actual
child process exercise SQLite and the real in-process cache/lock implementation;
no fake cache, lock, SQL driver or child process is substituted. The driver
instrumentation delegates connections/statements to actual SQLite.

Current public `runtime-custom` Assist lacks these cache/lock recipes. The
checked-in [model-aware candidate](cache-lock-assist-candidate.md) comes from
[generator PR 365](https://github.com/teaql/teaql-code-gen/pull/365), not the
deployed public service. Its second Python block is extracted byte-for-byte as
[cache_lock_recipe.py](cache_lock_recipe.py); the [source record](cache-lock-assist-source.json)
locks its model, candidate commit, rendered Markdown and extracted helper.
The runner still captures current public Assist and records the missing symbols.
The candidate is guidance only: the actual runtime remains public 0.7.0 with no
local override. No generated domain implementation is searched for APIs or edited.

## Compose context once, then cache a selected view — TF-060

[school_app.py](school_app.py) installs the generated module, SQLite provider and
application audit sink at trusted startup. Schema reconciliation and the three
modeled startup seeds are explicit. Business reads and saves receive only this
context, with bounded queries, non-empty comment/purpose and audited mutations.
Keep keys and TTL policy in trusted application code, outside client JSON.

### Derive the key from trusted context before a hit

The application installs `trusted_tenant` from its startup-owned synthetic
configuration, never from a request. Its adapter accepts exactly `school_id`.
`scoped_cache_key` resolves the trusted scope from context and serializes the
application namespace, scope, entity label and positive integer ID as one JSON
array, avoiding ambiguous concatenation:

```python
scope=context.require_resource('trusted_tenant')
return json.dumps([application,scope,'School',school_id],separators=(',',':'))
```

These are excerpts from the function, not a standalone top-level program.
The complete runnable source is in this case. Equal application/scope/School
identity yields the same key across contexts. A second configured campus scope
uses a different key and gets a miss, without falling back to SQL. The fixture
also deliberately reads the first key through the raw cache from the other
context: it succeeds, proving the primitive itself does not authorize tenants.
Always use the scoped adapter at this application boundary.

Five real controls reject client-supplied scope, client-supplied raw key,
Boolean/text IDs and missing trusted startup scope before SQL. School ID is a
business selector, not an authorization grant. The campus labels in this public
fixture are application invariants, not authenticated identities or a complete
row-access policy. Authenticate and authorize the selected work separately;
a cache hit must preserve the relevant trusted scope rather than bypass it.

[school_cache_lock.py](school_cache_lock.py) reuses the existing `read_school`
function. The returned dictionary contains selected scalar values: School ID,
name, address and capacity. Store that plain view under an application namespace:

```python
view=await read_school(context,fixture)
cache_key=scoped_cache_key(context,prefix,view['id'])
remember_school_view(context,cache_key,view,None)
hit=lookup_cached_school(peer,prefix,{'school_id':view['id']})
```

The executed application uses a unique `case002:` namespace. Both contexts are
inside the same process with the same configured campus scope and see the same cache key. The helper shallow-copies
this scalar dictionary when storing and returning it; changing the returned
view does not change the cached School. It does not deep-copy arbitrary graphs,
cache generated entities or establish an authorization boundary. A requested
wrong type is a cache miss, with no database fallback.

### Observe a stale cache after a real mutation

The task loads the complete School through generated Q before mutation. The
actual audited change uses the fixture's new capacity, 900:

```python
school.update_student_capacity(config['updated_capacity'])
await school.audit_as('Increase School capacity for the native cache invalidation task').save(context)
```

The original database row is version 1/capacity 800; independent inspection after
the write finds version 2/capacity 900. A real generated read returns 900 while
the cached plain view still returns 800. Saving does not automatically refresh
this application cache. Choose the freshness boundary explicitly:

```python
forget_school_view(context,cache_key)
refreshed=await read_school(context,updated)
remember_school_view(context,cache_key,refreshed,None)
```

The memory hit, type check, invalidation and TTL checks create no additional
SQLite connection or statement. The refresh is an intentional bounded database
read. Its copied view now returns 900. Invalidation is separate from the database
transaction; this example does not promise atomic cache coherence, cross-process
invalidation, crash recovery or durable change delivery.

### Verify TTL and process scope

| Setting or observation | Exact behavior in this task |
| --- | --- |
| Positive TTL | Seconds; 1 expires after the actual 1.15-second wait |
| `None`, 0, -1 | No automatic expiry configured; each remains in the tested wait window |
| Helper default | 30 seconds in the source recipe; this run times the explicit 1-second case |
| Expected type | Native mismatched type returns `None`; the adapter does not query SQLite |
| Same process, same application/scope/ID | Scoped adapter shares the value |
| Same process, other configured scope | Scoped adapter misses; the raw primitive still has no tenant authorization |
| Actual child, same key while parent retains value | Cache miss; the child independently reads persisted capacity 900 |
| Environment | No TeaQL cache/lock environment switch is used; these are trusted method arguments |

These keys are application names, not credentials or tenant policy. The public
implementation uses process-global memory and a monotonic expiry clock; the
[released framework source lock](cache-lock-source.json) is separate from the
native receipt. Source behavior without an expiry is not persistence across
restarts. Redis, remote cache providers, eviction/load behavior and other hosts
remain unqualified by this task.

## Test the actual local lock — TF-061

Use the source-rendered helpers with the same trusted context:

```python
acquired=try_school_lock(context,local_key,0,0)
```

A timeout of 0 attempts immediately; a lease of 0 does not expire automatically.
Only run guarded business work after successful acquisition, await that work,
and release in `finally` with the same context owner:

```python
release_school_lock(context,local_key)
```

The actual fixture acquires the lock in one context, reacquires in that same
context, and rejects another context. Releasing from the wrong context does not
release the owner. An 80-millisecond wait expires without granting the held lock;
this is a synchronous API, so the async fixture delegates the blocking wait with
`asyncio.to_thread`. The measured duration is retained in the receipt. A single
owner release then permits the peer context; do not infer recursive acquisition
counts from same-context reacquisition.

A separate 180-millisecond lease excludes the peer initially. After a real
220-millisecond wait, the peer becomes the new owner. The old context cannot
release that new owner. Lease expiry can still overlap unfinished old work;
there is no fencing token here. Use database transactions and optimistic version
checks for persisted work rather than treating the local lock as a replacement.

### Prove where exclusion stops

While the parent still holds a non-expiring local lock, an actual child process
acquires the exact same key in its separate memory. The parent's peer remains
excluded both before and after that child finishes. This proves the local lock
is process-scoped, not distributed. The child also reads the real updated School
and sees a cache miss for the parent's retained key. Its native read, provider
close, no-op telemetry shutdown and process exit are awaited and retained.

No `RemoteLockProvider` is configured. The task deliberately records the current
native `try_remote_lock` fallback returning `True`; that result is not evidence
of remote acquisition or exclusion. The application guard rejects this missing
configuration instead of allowing protected business work:

```python
require_remote_lock_provider(context)
```

Its exact error is `a remote lock provider is required`. A configured object
would still need separate transport, concurrency, expiry, recovery and fencing
qualification. Neither the guard nor the local fixture establishes remote cache,
Redis, distributed locks, authentication or tenant/row isolation.

## Check persistence and retain the outcome

Independent inspection verifies the complete Platform, both modeled constants,
all School values/references/version/timestamps, schema and allocator snapshots.
The local-lock phase and final new-process read leave the complete updated state
unchanged. Three actual copied databases corrupt capacity, a constant and the
optimistic version; each optimized oracle retains exit 1 and its precise error.
The original database is preserved. The task closes each actual owned provider
and no-op telemetry, reaps its child and removes its disposable consumer, and retains
all original/corrupted databases and execution diagnostics.

The [Assist regression record](cache-lock-assist-verification.json) preserves
source-render evidence separately from native runtime execution.

The [primary receipt](verification-2026-12-10.cache-lock.json),
[literal reader](reader-cache-lock-2026-12-10.json) and
[development record](development-cache-lock-2026-12-10.json) keep exact commands,
versions, sources, measured waits, independent oracles and cleanup. Primary and
reader point to one final literal execution, not two native runs. The earlier
source-render test selection mistake retains its actual one-test count; it is
not expanded into six retroactively. All validation is local, without hosted
Actions. No other runtime/provider, browser, cancellation, exporter, existing
schema migration or general distributed guarantee inherits this qualification.
