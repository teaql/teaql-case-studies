# Follow the School task into a local Collector

Run the same audited School creation and two bounded Q/E reads with the optional
standard telemetry module. Receive actual traces, logs and metrics, then match
the School query's SQL log to its received span. The application business
functions remain in [school_app.py](school_app.py); this lesson adds startup
configuration and observes the completed task.

The executed profile is TeaQL Python **0.7.0**, Python **3.10.12**, Linux x86_64,
file SQLite and the pinned Collector Contrib **0.159.0** image. SDK dependencies
are locked in [telemetry-dependencies.txt](telemetry-dependencies.txt). Other
runtime, provider, browser or exporter paths require separate evidence.

## Run the complete case

Install the same Python/client prerequisites as the [quick start](quick-start.md),
plus Docker with a working local daemon. From this case directory:

```sh
python3 verify_telemetry.py --report .case-runs/telemetry-first-run.json
```

For an agent run, set `TEAQL_SKILL_DIR` to the current Agent Kit's
`skills/build-teaql-app` directory, or pass `--skill-dir` explicitly. The runner
evaluates the model before public console generation, obtains current Assist,
installs the pinned public runtime with its `telemetry` extra and compiles the
application. It starts one owned Collector on a dynamically allocated loopback
port, then exercises eight real configuration/business paths.

The runner removes its own container and temporary consumer on exit. Its report
and sibling evidence directory keep received JSONL, application diagnostics and
the independent SQLite databases. Earlier receipt paths are never overwritten;
no shared Docker service, image or cache is removed. Hosted Actions are unnecessary.

## Configure once at application startup

The optional dependency is `teaql[telemetry]==0.7.0`, installed with the generated
application. Configure the following **trusted process variables before creating
context**, rather than adding them to query JSON or per-method business code:

| Variable | Meaning and accepted value | Unset or empty | Invalid value |
| --- | --- | --- | --- |
| `TEAQL_TELEMETRY_ENABLED` | `true` enables the module; `false` disables it. Leading/trailing whitespace is trimmed and case is ignored. These are the only accepted boolean words. | Disabled; other two values are not required | Disabled with fixed `invalid-enable` diagnostic |
| `TEAQL_TELEMETRY_SERVICE_NAME` | When enabled, 1–120 ASCII letters/digits/underscore/dot/hyphen after trimming; preserved as `service.name` | Enabled configuration is rejected as `invalid-service`; no default application name | Disabled with fixed `invalid-service` diagnostic |
| `TEAQL_TELEMETRY_OTLP_ENDPOINT` | HTTP(S) base URI with a host and valid port, without userinfo, query, fragment or whitespace. Trailing slashes are removed. The module appends `/v1/traces`, `/v1/logs` and `/v1/metrics`. Units: URI, not milliseconds. | Enabled configuration is rejected as `invalid-endpoint` | Disabled with fixed `invalid-endpoint` diagnostic |

For a Collector listening on your chosen local port, the startup shape is:

```sh
export TEAQL_TELEMETRY_ENABLED=true
export TEAQL_TELEMETRY_SERVICE_NAME=teaql-case-002-video
export TEAQL_TELEMETRY_OTLP_ENDPOINT=http://127.0.0.1:4318
```

Use the actual published port of your Collector, not an unrelated service. The
standalone runner obtains that port from its own container automatically.

This example uses the default context assembly, which reads these TeaQL
variables. It supplies no separate application-configuration override or
customer-owned SDK. Change settings before context assembly; an existing context
is not reconfigured by editing a query or changing the environment later.
These are Python backend module rules, not universal host/browser settings.

The module config parser was checked against the exact public 0.7.0 wheel.
The actual case covers unset, explicit false, empty enablement, invalid enablement,
invalid service and invalid endpoint, as well as enabled and unreachable export.
Missing optional-dependency handling is implemented in that wheel but is not
an additional executed case here. Avoid treating a startup banner as delivery proof.

## Keep the business operation ordinary

[school_telemetry.py](school_telemetry.py) calls the same trusted assembly,
`create_school` and `read_school` functions as the first tutorial. It explicitly
ensures schema, saves one School, performs two reads, then flushes and closes
the owned pipeline. It does not add per-method spans or replace a global SDK.

Module activation does not reconcile schema. The application retains that
explicit startup step. Ordinary SQL retention stays disabled; the telemetry
SQL diagnostic is a separate masked, non-replayable export path. This synthetic
model has no declared secret fields; do not infer that all business strings are
automatically anonymous or that masking is encryption.

## Inspect what the Collector received

[collector.yaml](collector.yaml) configures OTLP/HTTP and three file exporters.
After the run, replay the received-data checks without an SDK or backend account:

```sh
python3 inspect_telemetry.py \
  --directory .case-runs/telemetry-first-run.evidence/capture \
  --service teaql-case-002-video
```

The checker requires all three signals in `io.teaql.runtime`, unique span
identities and a received span partner for every SQL log. It specifically selects
the real School query whose comment is `Read the school saved by this quick start`;
bootstrap traffic alone cannot satisfy that check. Metrics must contain operation
count/duration without free-form intent, SQL or identity dimensions.

The retained run received **38 spans, 55 logs, 17 SQL logs and five metric names**.
Five names is not a claim about time-series cardinality. The received School SQL
contains the actual selected fields, name predicate, identity ordering and limit
of two. Its comment and purpose match the application, and its trace/span IDs
match an actual received span.

## Exercise exporter failure independently of business success

The unreachable-endpoint control still saves and reads the same School, with
independent database checks. Export loss is reported separately; it does not
turn a committed business result into failure. Full recording does not promise
lossless delivery through bounded queues or a failed exporter.

The [verification receipt](verification-2026-12-09.telemetry.json) records exact
dependencies, configuration cases, hashes, actual received identities, source
scope and cleanup. It supplements the original seven-test first-task receipt;
it does not rewrite that earlier result or qualify another runtime.
