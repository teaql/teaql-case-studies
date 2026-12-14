# 007 — TraceChain and the three-row order preview

《崔思倩，这条 SQL 能删吗？》配套案例。运行 `python3 verify.py` 核对四组订单结果。运行 `node build-waterfall.cjs` 后打开 `waterfall.html`，切换 C 和 D 两组，查看消失的明细计数。每一行都能展开查看原始查询链和脱敏 SQL。

## Problem and source

Can the length of a three-row preview replace a separate count of **all** order lines? Start with a synthetic paid order, CUI-002. Append Box 1 through Box 5, refreshing the list after the third, fourth and fifth inserts. Refresh once more without requesting the line count. No customer records are needed.

[Application](orders.ts) · [Model](model.xml) · [OpenObserve search](openobserve.sql) · [Verification receipt](verification-2026-12-14.json)

## Design

The generated `Q` request selects one order, its status, a three-row preview, order totals and status facets. `countAs('totalOrders')` counts matching orders. `countOrderItemsAs('itemCount')` counts all lines on each order. The application chooses what to display. In D it deliberately substitutes `preview.length`. The generated `E` expressions read the preview, and a second read-only SQLite connection independently checks all lines.

The article and this case use the same [orders.ts](orders.ts) bytes. The [model and generated fixture origin](https://github.com/teaql/teaql-ts/tree/1e1f50e7a54f2f47753a24cdd988e53fbde78180/examples/browser-sqlite) also contains the application guide and the order query, relation and expression Assist records. [domain.zip](domain.zip) contains only the 17 unchanged TypeScript source files from `orders-lib/src`. The runner checks the [upstream hashes](generated-hashes.json) before compilation. See the [TeaQL source license](LICENSE-TeaQL.txt).

## Run

Use Node.js 22.22.1, npm and Python 3.10 or later. Run from this directory. The first install needs the npm registry and a working better-sqlite3 native installation for your platform.

```sh
python3 verify.py
```

This installs the [locked packages](package-lock.json) into a temporary directory with `npm ci`, compiles TypeScript, runs the SQLite scenario and tests the archived chart and tree mappings. The temporary workspace, dependencies and database are removed on exit. No sibling checkout or generator is required. To retain a new HTML replay and a separate verification receipt, supply unused paths.

```sh
python3 verify.py --output .case-runs/local --receipt verification.local.json
```

For a quick replay using only Node, run `node build-waterfall.cjs` and open the resulting `waterfall.html`. The [renderer](build-waterfall.cjs) uses the article's [archived synthetic results](article.json), including the SQL timings. It refuses to overwrite existing output.

### Live OpenObserve

The optional live profile expects a local OTLP HTTP receiver at 127.0.0.1 port 4318 forwarding logs, traces and metrics to OpenObserve on port 5080, organization `default`. The tested versions were Collector Contrib 0.159.0 and OpenObserve 0.92.2. Use the default logs and traces streams and the `teaql_runtime_operation_count` metrics stream. Put only the base64 encoding of the local Basic credentials (user, colon, password) in `CES_OBSERVE_AUTH` in a private env file outside this repository.

```sh
python3 verify.py --live-env "$HOME/.config/teaql/observe.env" --output .case-runs/live
```

[Readback](readback.cjs) prints four local trace URLs. Open `.case-runs/live/live.html` for the new trace data and `article.html` for the historical capture. In OpenObserve Logs, replace the trace ID in [the search](openobserve.sql) with the new C or D ID and include the run time in the search range. Credentials are never embedded in the output.

The [semantic waterfall](intent-waterfall.mjs) joins each masked SQL event to its exact trace and span. Its header carries the purpose and root comment. Each branch shows the generated operation and nested comments. [Native tree labels](native-order-tree.mjs) use the direct query parent and preserve the original timeline. The native renderer is an optional integration for the 0.92.2 demo UI. The runner tests its mapping and generates standalone HTML. It does not modify your server or install a browser extension.

## Verification results

| Case | SQLite lines | Preview | Displayed | List SQL | Spans |
| --- | ---: | ---: | ---: | ---: | ---: |
| A · Three lines | 3 | 3 | 3 | 8 | 19 |
| B · Append Box 4 | 4 | 3 | 4 | 8 | 19 |
| C · Append Box 5 | 5 | 3 | 5 | 8 | 19 |
| D · Omit line count | 5 | 3 | 3 | 7 | 17 |

The [2026-12-14 live run](verification-2026-12-14.json) used `python3 verify.py --live-env <private-env> --receipt verification-2026-12-14.json` with published `@teaql/teaql@0.7.0` and better-sqlite3 13.2.0. All 31 list SQL events matched their SQLite spans and request roots. The other seven masked statements were identical in C and D. D passes only when the intended discrepancy is reproduced. The count query returns **one row containing five**. The preview returns **three rows**.

## Scope and limitations

The article's earlier capture used a pinned source build and better-sqlite3 12.11.1. It has different trace IDs. Its data is replayed separately from the published-package run. The model was evaluated unchanged with cargo-teaql 2.0.14 on 2026-12-14 (zero errors, zero warnings, two suggestions about status progress and customer name masking). The existing generated library was reused. All business queries carry purpose and comment, and each application save has an audit reason. The synthetic fixture uses generated default mutation policy. This exercise covers query behavior, not production access controls or performance. SQL diagnostics are masked and unsuitable for direct replay.
