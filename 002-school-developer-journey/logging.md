# Read School runtime logs as JSON or human text

Choose the presentation and destination once at application startup, then run
the same bounded School query. This case verifies the published Python 0.7.0
runtime on Linux/Python 3.10/SQLite. Start with [the diagnostic School task](diagnostics.md)
and its explicitly private address profile. The logger is an application-owned
resource, separate from optional OpenTelemetry export.

## Run the task

Use Python 3.10 with venv support, cargo-teaql 2.0.14 and the current
[TeaQL Agent Kit](https://github.com/teaql/teaql-agent-kit). Set `TEAQL_SKILL_DIR`
to its absolute `skills/build-teaql-app` directory and run from the actual agent
shell. From this case directory choose an unused report path:

```sh
python3 verify_logging.py --report .case-runs/logging-first.json
```

The runner evaluates the saved complete diagnostic model, generates an isolated
consumer, reads its instructions and obtains progressive Assist before executing
the application. It matches all 92 installed framework modules to the immutable
public wheel and verifies all 22 original generated files stay byte-identical.
A real audited School save seeds the business fixture. Nine fresh successful
query processes then read that same record with different logging settings.
Fourteen invalid-settings processes must retain exit 1 and the exact safe startup
error event. Independent read-only database snapshots verify that each query or
rejected configuration leaves every domain value, schema and allocator unchanged.
Two separate real-file probes verify size/day rotation with zero or two closed
archives. All consumers/venvs are removed on exit; logs and evidence remain.

## One-time application setup

[school_logging.py](school_logging.py) creates `RuntimeLogger` once, then supplies
it to `UserContext.new(runtime_logger=logger)` before installing the generated
Runtime Module and the SQLite service. It passes only trusted startup settings.
It then calls the same `private_lookup(context, address)` used by the diagnostic
case; the query carries a limit, comment and purpose. The application does not
add per-query logger configuration or initialize an OpenTelemetry SDK.

```python
logger = RuntimeLogger(
    log_name=options.log_name,
    model_names=('school-management-service',),
    working_directory=options.log_root,
    log_format=options.app_format)
context = UserContext.new(runtime_logger=logger).install(
    GENERATED_RUNTIME_MODULE)
```

The exact published [framework source lock](diagnostics-framework-source.json)
contains the matching runtime parser and renderer bytes. The application provides
one model name; it does not infer a log name from a query/entity at runtime.

## Python/Linux startup configuration

| Setting | Accepted value and purpose | Unset / empty / invalid | Precedence and observed scope |
| --- | --- | --- | --- |
| `TEAQL_DOMAIN` | Filesystem-safe log name; also shown in each event | Unset or empty: sole supplied model name, otherwise `teaql`; invalid/reserved filename: `invalid_log_name` | Explicit application `log_name` wins; then this variable; then supplied model/fallback. Explicit/environment/model precedence executed |
| `TEAQL_LOG_FORMAT` | Exact `json` or `human`; presentation only | Unset: `json`; empty, uppercase, surrounding spaces or unknown value: `invalid_log_format` | Explicit application `log_format` wins over environment; JSON default and human override executed |
| `TEAQL_LOG_ENDPOINT` | Local path, `file:` URI, `stdout`, `-` or `stderr` | Unset/empty: `./logs/<log_name>.log`; unsupported URI: `invalid_log_endpoint`; unwritable destination fails initialization | Paths resolve against supplied working directory, or process cwd; default/absolute/file URI and all stream aliases executed |
| `TEAQL_LOG_MAX_SIZE` | Positive byte count, optionally K/KB, M/MB, G/GB (1024 multipliers); surrounding whitespace/case normalized | Unset: `50M` = 52,428,800 bytes; empty, zero, negative, malformed or overflow: `invalid_log_max_size` | Environment controls file rotation; default and actual 256-byte rotation probes executed; every accepted suffix/overflow boundary not separately executed |
| `TEAQL_LOG_MAX_FILES` | Nonnegative decimal count of closed archives, at most 2,147,483,647 | Unset: `7` closed files plus active; `0`: active only; empty/negative/malformed/overflow: `invalid_log_max_files` | Default, zero and two-archive behavior executed; overflow boundary source-checked, not separately executed |

These are host process settings; this case does not qualify browser environment
variables. RuntimeLogger's explicit application options above cover name,
presentation and working directory; the script deliberately supplies none for
name/format unless requested, so environment/default behavior remains observable.
Invalid settings emit a fixed `logging.failure` with `error_code` and fail startup
before the business query. No invalid raw setting or private binding appears in
that diagnostic. This run uses distinct files for different formats. Source
rejects an incompatible append to a nonempty existing file; that append transition
was not exercised here, so choose a new destination when switching presentation.

The special `TEAQL_ALLOW_SENSITIVE_PLAINTEXT_LOGS` debugging variable is explicitly
unset by this runner. Its source-defined exact acknowledgement is
`I_UNDERSTAND_SENSITIVE_DATA_MAY_BE_WRITTEN_TO_DISK`; unset/empty/other values leave
that opt-in off. Enabling it, its warnings and its interaction with each sink
are not qualified by this case. The observed default keeps the declared address
masked. It does not encrypt storage.

## Compare real output from the same query — TF-051

The retained successful development execution returned one School in both
presentations. Here is its captured JSON operation event, copied from the actual
[JSON file](logging-json-2026-12-10.log):

```json
{
  "category": "PROVIDER",
  "operation": "DatabaseKind.Sqlite.query",
  "outcome": "success",
  "timestamp": "2026-12-09T20:31:35.732Z",
  "level": "INFO",
  "log_name": "school-management-service",
  "runtime": "python",
  "event": "operation.success",
  "message": "TeaQL operation success"
}
```

The same operation appears in the actual [human file](logging-human-2026-12-10.log):

```text
2026-12-09T20:31:36.378Z [TeaQL][school-env][INFO] operation.success runtime=python
  TeaQL operation success
  category="PROVIDER"
  operation="DatabaseKind.Sqlite.query"
  outcome="success"
```

The full files also retain the real SQL diagnostics and the private-binding
mask marker. The application checks actual file bytes and captured stream output
for absence of both complete synthetic canaries. JSON records retain structured
fields; human text is a presentation of the same kind of event. Timestamps and
durations are observations from that run, not stable expected output. The
application's final `LOGGING_RESULT` summary is stdout and is not the runtime
file sink.

## Rotate owned files and retain evidence

The file probes write real records beyond a configured 256-byte threshold and
observe the active file plus the configured zero/two closed archives. They also
set only their owned active file's mtime to an earlier UTC day and write another
record to exercise date rotation. `MAX_FILES` counts closed archives; it does
not include the active file. A single record may exceed the threshold. The
probes do not prune shared logs, use another process's files, or qualify concurrent
writers, network filesystems or another operating system.

The [primary receipt](verification-2026-12-10.logging.json),
[literal reader receipt](reader-logging-2026-12-10.json) and
[development record](development-logging-2026-12-10.json) retain exact commands,
versions, source hashes, observed effective settings, safe errors and cleanup.
The primary/reader pair describes one final execution, not two runs. Public
Python0.7.0/SQLite is the only qualified path here. Java, Rust, TypeScript, Go,
.NET, Swift and C++ were not executed by this logging case; no historical
seven-runtime receipt is extended. Other providers/hosts, durable audit delivery,
exporters and plaintext-debug operation remain separate verification tasks.
