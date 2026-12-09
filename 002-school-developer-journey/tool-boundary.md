# Confirm a School through a trusted HTTP tool boundary

Read a committed School from SQLite, confirm its public name/capacity with an
owned loopback registry, and record that confirmation through an explicitly
allowed HTTP tool. Keep context/provider/policy configuration at startup;
accept only the business lookup field from the caller. This is a real
published TeaQL Python 0.7.0 / Linux / Python 3.10 / SQLite task with actual
HTTP sockets, not a mocked transport or a deployed remote service.

## Run the complete example

Use the [quick-start prerequisites](quick-start.md): Python 3.10 with venv/pip,
Git and cargo-teaql 2.0.14. Install the current
[TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit), set
`TEAQL_SKILL_DIR` to its absolute `skills/build-teaql-app` directory, and run
from the current agent shell. From this case directory choose an unused path:

```sh
python3 verify_tool_boundary.py --report .case-runs/tool-boundary-final.json
```

The runner copies the saved complete original [model.xml](model.xml), captures
and stamps actual caller metadata before each model call, evaluates, generates,
reads the application instructions and requests progressive domain, field,
runtime-custom and HTTP Tool API Assist. It installs public Python 0.7.0 and
matches all 92 framework modules to the immutable public wheel. All 22 original
generated files remain byte-identical. It never discovers APIs by reading the
generated domain implementation.

Five actual business/control processes share a new SQLite file: create, successful confirmation,
trusted-policy rejection, input/tool guards, and a deliberately raised
application error after an awaited SQL read and HTTP response. Each process
owns and joins its loopback HTTP fixture. Complete schema/allocator/three-table
snapshots must remain unchanged after creation. Three optimized independent
oracle processes include two damaged-copy rejections with original exit 1.
An additional native driver control deliberately repeats readiness and must be
rejected by the same strict no-SQL boundary gate. Delegating instrumentation
uses the real `sqlite3.connect`, records every statement and leaves the provider
unmocked. A missing retained SQL entry alone is not evidence of zero SQL.
Reports, original/corrupted databases, model copies and full command diagnostics
remain beside the report; disposable consumers/venvs are removed at exit.

## 1. Compose the trusted application context — TF-058

The one-time [owner](school_tool_boundary.py) uses the original
`school_app.create_context`: install the generated Runtime Module, supply the
SQLite service and attach the application audit sink. It sets the sample's
trusted context resource at startup, then explicitly awaits readiness before
the audited School save. Repeated readiness emits no additional seed event.
There are three initial Platform/SchoolType seed audits and one School audit.

Business functions receive only `context`. They do not create a provider or
accept a second provider argument. The `policy-deny` process installs a trusted
query policy that raises the application's `BoundaryPolicyDenied`. The actual
Q execution reaches that policy once and stops before any SQL or HTTP call.
Actual delegated-driver connection and statement counts are both zero. The
negative control performs real readiness DDL and is rejected by that unchanged
zero-SQL gate. This tests the application-wide hook; it does not implement authentication,
tenant row filtering, roles or row authorization. The resource name
`trusted_tenant` is an application invariant here, not a tenancy guarantee by
itself.

The lookup selects name, address and capacity, filters the configured School
name, sorts by identity and limits to two. Generated E reads the selected
values; the successful School is Riverside Primary School, capacity 800.
The application only serves its one configured synthetic fixture. A public
name is a label, not a globally unique or protected document identifier.

## 2. Accept business input and reject governance overrides — TF-073

The application adapter accepts exactly:

```json
{"school_name":"Riverside Primary School"}
```

`validate_school_lookup` first applies the recursive governance rejection
recipe from current runtime-custom Assist, then checks its own allowlist and
nonblank name bound. Direct provider/policy input and nested trusted-tenant
input are rejected. Actor, tool-grant and unknown keys are also rejected by the
application allowlist. Seven input cases stop before SQL or HTTP. These are
application adapter checks, not a claim about arbitrary JSON decoders or a TFP
endpoint. No authentication identity is accepted from this dictionary.

## 3. Grant the external-resource token explicitly — TF-071 / TF-080

Registering a provider does not grant its capability. The actual default-policy
control raises native `ToolDeniedError` for `HTTP_TOOL` with zero transport
calls. Allowing the token without a provider raises `ToolUnavailableError`.
The successful setup follows the current public HTTP Tool API:

```python
def allowed_tools(context, transport):
    return (ContextTools.builder(context).policy(ToolPolicy.allowing(HTTP_TOOL))
        .provider(HttpToolProvider(transport)).build())

```

`transport` is application-owned asynchronous I/O, configured with the exact
owned registry origin. It delegates to real HTTP through `asyncio.to_thread`;
the application allows only its three synthetic routes and GET/POST methods.
This small transport allowlist is separate from the runtime token policy.
Neither rule comes from a prompt or a caller's `allowed_tools` field.

After the bounded School read, the actual tool calls are:

```python
body = await (tools.get(HTTP_TOOL).get(origin+'/school')
    .purpose('Confirm the saved School with the synthetic registry').execute())
```

The native result is `str`, containing a real response with the persisted
School name and capacity and status `registered`. The application decodes and
checks the expected business fields. It then sends the public School label
and registration status to its owned fixture:

```python
acknowledgement = await (tools.get(HTTP_TOOL).post(origin+'/registration-checks',
    {'school_name':school['name'],'status':registry['status']})
    .audit_as('Record the synthetic School registration check').execute())
```

The native POST response is also `str` and decodes to `{"status":"accepted"}`.
The fixture independently captures the actual compact JSON request body. This
external-tool audit intent is not a new database row audit: the read/tool phase
emits zero committed database mutation events and changes no stored value.

The intent-only stage has no executable method. Blank purpose is rejected by
native `ToolError` before any transport call. The intentionally unavailable
registry route really responds HTTP 503; native `ToolError` preserves
`HTTP tool failed: 503`, rather than returning an empty successful body.
Together with input/default-policy/missing-provider controls, eleven guards
are retained. Only the deliberate 503 control performs network I/O in that
phase; it performs no SQL. No retry, TLS, arbitrary internet destination or
production HTTP-resilience guarantee is qualified by this loopback example.

### Keep the observed inventory version separate from the package

The public Tool API index in this execution still declared version 0.2.9,
while the generated workspace and installed public wheel are 0.7.0. The runner
retains that index unchanged and records its limited metadata scope. It does
not install or upgrade a package based on the stale inventory string. Actual
imports/staged calls are compiled and run against the independently verified
0.7.0 wheel. The metadata-only correction is an undeployed
[source candidate](https://github.com/teaql/teaql-code-gen/pull/364), with retained
RED and seven GREEN generator/version tests. This case does not claim that
candidate has been deployed or that its render-only version override names an
available release.

## 4. Finish the work before closing its resources — TF-059

`owned_context` retains the actual provider and telemetry handles at startup.
After awaited work, its nested `finally` waits for provider close and then for
telemetry shutdown even if provider cleanup itself raises. Each result is
printed only after the fixture server is shut down and its exact thread joined.
The ordinary successful and deliberately failed application paths both show:

```text
provider-close-start
provider-closed
telemetry-shutdown-start
telemetry-stopped
owned_server_closed = true
```

The `fail` process deliberately raises `BoundaryProbeFailure` after a real
SQLite read and real registry GET. Only that known planned application error is
handled as a control; a runtime, unexpected transport, provider-close or
telemetry-shutdown error is not swallowed. All six processes, including the driver negative control, actually close
provider and telemetry once. Telemetry is disabled in this task, so shutdown
of the no-op adapter does not qualify an exporter or a global SDK lifecycle.
The existing [async ownership tutorial](async-ownership.md) retains its separate
three-process evidence and 180-second native walkthrough.

## Evidence and boundaries

The [primary receipt](verification-2026-12-10.tool-boundary.json),
[literal reader](reader-tool-boundary-2026-12-10.json) and
[development record](development-tool-boundary-2026-12-10.json) retain exact
commands, versions, captured HTTP requests, safe error types, immutable generated
file hashes and source identities. Primary and reader refer to the same final
literal execution, not two native runs. Earlier successful pilots retain their
own source/body versions.

| Runtime | Qualification from this task |
| --- | --- |
| Python 0.7.0 / Linux / SQLite / owned HTTP fixture | Five core processes plus one real driver negative control verified |
| Java, Rust, TypeScript, Go, .NET, Swift | Not executed by this task |
| C++ | Separate profile; not executed by this task |

No PostgreSQL/MySQL/provider switch, browser/web host, real external registry,
authentication/role/row/tenant authorization, TFP endpoint, durable delivery,
plaintext-sensitive logging or other-runtime qualification follows from this
case. The public synthetic fixture contains no credentials or private payload.
