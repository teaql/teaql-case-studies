<!-- ephemeral -->

# Python Assist — Query `School`

Use the exact generated `Q.schools_minimal()` entry
point. Trusted runtime and policy state comes only from the context.

```python
from Q import Q
from models.school import School
from teaql.core.list import SmartList


async def query_school_by_id(context, entity_id: int) -> SmartList[School]:
    return await (
        Q.schools_minimal()
        .with_id_is(entity_id)
        .order_by_id_ascending()
        .limit(20)
        .comment("what: load the requested School row")
        .purpose("why: serve the authorized School view")
        .execute_for_list(context)
    )
```

Compile and execute this source unchanged. Use only generated projection,
predicate, ordering, and relation-selection APIs. Missing or blank intent,
unknown fields, unbounded reads, and trusted-context inputs must fail. Use generated
relation loading rather than handwritten child-query loops; never guess a plural.

## Explicit Boolean groups

Chaining generated field predicates adds AND conditions. To express parentheses,
build each branch with the field-specific generated predicates, then combine its
filter expression through the Python runtime protocol:

```python
from copy import deepcopy
from teaql.core.expr import Expr


def group_schools(left, right, operator):
    if operator == "or":
        group = Expr.new_or(left.query.filter_expr, right.query.filter_expr)
    elif operator == "and":
        group = Expr.new_and(left.query.filter_expr, right.query.filter_expr)
    else:
        raise ValueError("operator must be 'and' or 'or'")
    request = Q.schools_minimal()
    request.query.and_filter(deepcopy(group))
    return request
```

Both branches must be fresh requests for this same entity, populated only with
generated predicates (or another group returned by this helper).
Only the branch predicates are copied; branch projection, ordering, pagination, Facets and intent
are not merged. Configure those on the returned request, including an explicit
limit, non-empty comment and purpose, then execute with the trusted context.
The copy prevents later branch edits from changing an already-built group.

`group_schools(group_schools(a, b, "or"), c, "and")`
means `(a OR b) AND c`;
`group_schools(a, group_schools(b, c, "and"), "or")`
means `a OR (b AND c)`. These can return different rows.

The helper ANDs the group into a fresh generated request, preserving its default
live-row predicate. Never OR a condition directly into the whole request filter:
that can broaden the default predicate. This is application composition, not a
permission boundary; runtime policy still comes from the execution context.
Do not read or modify generated library source to discover a branch predicate.

## Result shapes

After configuring a bounded request with non-empty comment and purpose, pass
exactly one context to the selected execution method:

| Operation | Result |
| --- | --- |
| execute_for_list(context) | Typed entity SmartList, with facets and total_count |
| execute_for_one(context) | One typed entity or None |
| execute_for_rows(context) | Raw row dictionaries; selected aggregate aliases remain keys, including None |
| execute_for_result(context) | Native query result with rows, facets and provider metadata |

For raw aggregates, test alias presence separately from its nullable value.
Do not replace a selected null SUM with zero unless the caller explicitly
requests a fallback. An entity document is not a query-result envelope.

## Facet results

Configure a Facet target request with `count_as(alias)` to expose its outer
membership count, then pass it to the field-specific `facet_by_..._as` API.
Read `result.facet(name)` (or `result.facets[name]`); every Facet is a SmartList
and can contain nested Facets. Missing count aliases are not zero.
`include_all_facets=True` includes target candidates with zero membership.
Counts use the full active filter, not the visible page's offset or limit.



## Field-specific Query Assist

Use the canonical KSML field name from this list. Do not substitute a language member name, JSON name, or database column.

| KSML field | Type | Field help |
| --- | --- | --- |
| `id` | `id` | `python-assist-query/school.id` |
| `platform` | `relation<platform>` | `python-assist-query/school.platform` |
| `school_type` | `relation<school_type>` | `python-assist-query/school.school_type` |
| `name` | `string` | `python-assist-query/school.name` |
| `address` | `string` | `python-assist-query/school.address` |
| `established_date` | `date` | `python-assist-query/school.established_date` |
| `student_capacity` | `integer` | `python-assist-query/school.student_capacity` |
| `active` | `bool` | `python-assist-query/school.active` |
| `create_time` | `createTime` | `python-assist-query/school.create_time` |
| `update_time` | `updateTime` | `python-assist-query/school.update_time` |
| `website` | `string` | `python-assist-query/school.website` |
| `annual_budget` | `number` | `python-assist-query/school.annual_budget` |
| `campus_code` | `string` | `python-assist-query/school.campus_code` |
| `version` | `version` | `python-assist-query/school.version` |


---

## TeaQL seven-language assist contract

Apply the verified Rust semantic ceiling while using only the exact PYTHON generated and
runtime APIs. Discover APIs through the generated application AGENTS.md and progressive
model-aware Assist. Do not inspect generated domain-library source.

- Do not create plurals by appending `s` or `es`; use the centralized generated plural.
- Human and non-human entities use different generated predicate vocabularies. Preserve
  forms such as “who are active” and “whose email is”; never infer them from English.
- Configure filters, projection, paging, and other query options before `purpose(...)`.
  Comment may appear anywhere in the chain. Purpose enters the executable stage; execution
  requires both values, but comment does not have to immediately precede purpose.
- Every execute/list/stream and every save accepts exactly one context argument:
  `UserContext`. Name that argument `context`, never `runtime`; data services and global
  policy are injected when the context is built. Reserve `runtime` for process-level
  runtime ownership, provider/pool setup, and module assembly.
- Tenant, merchant, identity, permissions, request policy, purpose policy, hard limit,
  and continuous-page cursor policy come only from trusted context, never dynamic JSON or TFP.
- If the required operation is absent after current entity/action and required field
  Assist, stop that path and report MISSING_ASSIST. Do not guess an API or search the
  generated library as a fallback.
- Create each application-owned source file once. After its first compile attempt,
  repair only the smallest block identified by the exact compiler or test diagnostic.
  Preserve unrelated code; do not rewrite the complete file as an error-recovery loop.
- Before a repair that would replace more than 25% of an existing application file,
  stop and report LARGE_REWRITE_REQUEST with the file, exact diagnostic, reason, and
  estimated scope. Initial creation and model-driven regeneration are not repairs.

Capability: `query`.

- Use generated projection, relation, predicate, sort, and aggregate APIs; never
  concatenate application SQL or silently ignore an unsupported filter.
- Rows, record count, facets, and aggregates must share the same active filter.
- Add negative tests for missing purpose/comment and forbidden dynamic fields.

### Optional per-parent Top-N optimization

- Configure `top_n_probe_parent_threshold(threshold)` on the nested child request before its intent/execution
  stage. Use the field-specific relation Assist for the exact generated selector.
- Give the child a per-parent limit and deterministic ordering with an ID tie-breaker;
  bound the parent query separately. A single-parent detail query is not batch Top-N.
- Server providers default to a window query (`threshold = 0`). A positive threshold
  permits bounded probes only when the already-loaded parent count is at or below it;
  above it, use the window plan. SQLite uses its internal AlwaysProbe policy by default.
- Measure before opting in. Do not infer a threshold from table size or execute COUNT
  or statistics queries to choose a plan. Keep an index on foreign key + sort + ID.
- Inspect selected-plan, parent-count, per-parent-limit and probe-count telemetry.
  Runtime-managed probes are not application-owned N+1 loops; neither strategy changes
  authorization, loaded-state semantics or the required comment/purpose.
