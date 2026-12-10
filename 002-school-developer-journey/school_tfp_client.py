"""Real public Python TFP client to the application-owned Java HTTP boundary."""
import asyncio
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import httpx
from teaql.provider.tfp_client import FederalQuery, TeaQLFederalClient, TfpError

PURPOSE = 'View the authorized School profile'
FIELDS = ['id', 'version', 'name', 'address']


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


async def exercise(base, private_file, identities, database, output):
    distribution = importlib.metadata.distribution('teaql')
    require(distribution.version == '0.7.0' and distribution.read_text('direct_url.json') is None,
            'Actual public Python0.7.0 required, no source override')
    principals = json.loads(Path(private_file).read_text())['principals']
    tokens = {p['actor']: token for token, p in principals.items()}
    ids = json.loads(Path(identities).read_text())
    fixture = json.loads((Path(__file__).resolve().parent / 'school-java-fixture.json').read_text())
    expected_rows = {ids['school_' + suffix]: row for suffix, row in zip(['a', 'b'], fixture['schools'])}
    before = hashlib.sha256(Path(database).read_bytes()).hexdigest()
    checks = []
    def unchanged(name):
        require(hashlib.sha256(Path(database).read_bytes()).hexdigest() == before,
                'Read or denial changed database: ' + name)
    async def query(name, actor, school, expected):
        client = TeaQLFederalClient(base, header_provider=lambda: {'Authorization': 'Bearer ' + tokens[actor]})
        try:
            rows = await client.execute_query(FederalQuery(entity='School',
                filter_condition=None if school is None else {'id': {'$eq': school}}, limit=2,
                select_items=FIELDS, comment='Load the School through the verified read boundary', purpose=PURPOSE))
            require([r['id'] for r in rows] == expected, 'Actual cross-process result mismatch: ' + name)
            require(all(set(r) == set(FIELDS) and r['version'] == 1 for r in rows), 'Exact selected public shape')
            require(all(all(r[key] == expected_rows[r['id']][key] for key in ['name', 'address']) for r in rows),
                    'Actual projected values must match the seeded fixture')
            checks.append({'scenario': name, 'status': 'PASS', 'ids': [r['id'] for r in rows]})
            unchanged(name)
        finally:
            await client.aclose()
    await query('reader-a-own-id', 'reader-a', ids['school_a'], [ids['school_a']])
    await query('reader-a-other-id', 'reader-a', ids['school_b'], [])
    await query('reader-b-own-id', 'reader-b', ids['school_b'], [ids['school_b']])
    await query('reader-b-other-id', 'reader-b', ids['school_a'], [])
    await query('reader-a-all-is-scoped', 'reader-a', None, [ids['school_a']])
    await query('reader-b-all-is-scoped', 'reader-b', None, [ids['school_b']])
    payload = {'entity': 'School', 'limitValue': 2, 'selectItems': FIELDS,
               'commentText': 'Load the School through the verified read boundary', 'purposeText': PURPOSE,
               'filterCondition': {'id': {'$eq': ids['school_a']}},
               'orderItems': [], 'groupByItems': [], 'aggregateItems': []}
    async with httpx.AsyncClient(base_url=base) as raw:
        async def denied(name, change=None, actor='reader-a', code=None, method='POST', path='/query', body=None):
            value = dict(payload)
            if change:
                value.update(change)
            headers = {'Content-Type': 'application/json'}
            if actor is not None:
                headers['Authorization'] = 'Bearer ' + (tokens.get(actor) or 'invalid-synthetic-credential')
            response = await raw.request(method, path, headers=headers,
                content=body if body is not None else json.dumps(value).encode())
            require(response.status_code in [400, 401], 'Actual HTTP rejection required: ' + name)
            data = response.json()
            require(set(data) == {'code', 'message'} and data['message'] == 'Request rejected',
                    'Safe fixed error shape required: ' + name)
            require(code is None or data['code'] == code, 'Wrong rejection category: ' + name)
            require(not any(token in response.text for token in tokens.values()), 'Credential leaked in response')
            unchanged(name)
            checks.append({'scenario': name, 'status': 'PASS', 'http_status': response.status_code, 'code': data['code']})
        await denied('missing-credential', actor=None, code='TFP_UNAUTHORIZED')
        await denied('unknown-credential', actor='missing', code='TFP_UNAUTHORIZED')
        await denied('role-denied', actor='blocked-role', code='TFP_POLICY_VIOLATION')
        await denied('hidden-field', {'selectItems': ['id', 'studentCapacity']}, code='TFP_FORBIDDEN_FIELD')
        await denied('other-entity', {'entity': 'Platform'})
        await denied('page-too-large', {'limitValue': 3}, code='TFP_POLICY_VIOLATION')
        await denied('integer-overflow-page', {'limitValue': 4294967297}, code='TFP_POLICY_VIOLATION')
        await denied('blank-comment', {'commentText': ''})
        await denied('unapproved-purpose', {'purposeText': 'A client cannot approve its own intent'}, code='TFP_POLICY_VIOLATION')
        await denied('forged-trusted-tenant', {'tenantId': ids['platform_b']})
        await denied('forged-authenticated-actor', {'authenticatedUser': 'reader-b'})
        await denied('unknown-protocol-property', {'applicationSql': 'SELECT forbidden'})
        await denied('duplicate-protocol-property', body=b'{"entity":"School","entity":"Platform"}')
        await denied('oversize-body', body=b' ' * 16385)
        await denied('query-string-denied', path='/query?tenantId=3')
        await denied('wrong-method', method='GET')
        await denied('mutation-route-denied', path='/mutate')
    # A denied request does not poison subsequent legitimate requests.
    await query('reader-a-after-denials', 'reader-a', ids['school_a'], [ids['school_a']])
    require(len(checks) == 24, 'All positive and negative scenarios must actually execute')
    result = {'status': 'PASS_CLIENT_HTTP_READ_ONLY', 'runtime_version': distribution.version,
              'direct_url': None, 'checks': checks, 'database_sha256_before_and_after': before,
              'scope': 'Public Python client to application-owned loopback Java read-only assembly and real SQLite. No mutation, production identity provider, TLS, browser or runtime parity qualification.'}
    Path(output).write_text(json.dumps(result, indent=2) + '\n')
    print('SCHOOL_TFP_CLIENT ' + json.dumps({'status': result['status'], 'scenarios': len(checks)}))


if __name__ == '__main__':
    asyncio.run(exercise(*sys.argv[1:]))
