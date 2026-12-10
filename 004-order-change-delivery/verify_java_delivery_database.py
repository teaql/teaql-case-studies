#!/usr/bin/env python3
"""Independent final SQL oracle for the complete local source-candidate delivery scenario."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from verify_java_capture_database import FIELDS, REFERENCES, millis as fixed_millis, require, sha

CASE = Path(__file__).resolve().parent
SOURCE = 'case004-java-order-source'
NOTE = 'Delivered after snapshot boundary'


def millis(value):
    require(type(value) is str and re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{1,3}', value),
            'Invalid JDBC millisecond text shape')
    prefix, fraction = value.rsplit('.', 1)
    require(len(fraction) == 1 or not fraction.endswith('0'), 'Noncanonical JDBC fraction spelling')
    return fixed_millis(prefix + '.' + fraction.ljust(3, '0'))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def read_database(path):
    before = sha(path)
    connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA query_only=ON')
    try:
        require(connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'SQLite integrity differs')
        require(not connection.execute('PRAGMA foreign_key_check').fetchall(), 'SQLite foreign key failure')
        tables = [r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        data = {t: [dict(r) for r in connection.execute('SELECT * FROM "' + t + '" ORDER BY 1,2')] for t in tables}
        for entity, fields in FIELDS.items():
            columns = {r['name'] for r in connection.execute('PRAGMA table_info("' + entity + '_data")')}
            require(columns == fields | {'id', 'version'}, 'Complete physical model schema differs')
        return data, before
    finally:
        connection.close()
        require(sha(path) == before, 'Read-only verifier changed database bytes')


def business(data):
    return {entity: {r['id']: r for r in data[entity + '_data']} for entity in FIELDS}


def projected(entity, row):
    result = {}
    for field in FIELDS[entity]:
        value = row[field]
        if field in REFERENCES:
            result[field] = {'entity_type': REFERENCES[field], 'entity_id': str(value)}
        elif field.endswith('_time'):
            result[field] = millis(value)
        else:
            result[field] = str(value) if type(value) is int else value
    return result


def verify(source, primary, recovery, model_hash, fixture_path, receipt_path):
    receipt = json.loads(receipt_path.read_text())
    require(receipt['status'] == 'PASS' and receipt['runtime_origin'] == 'source'
            and receipt['generator_origin'] == 'source' and receipt['current_host_matches_all_model_operations']
            and receipt['generated_library_unchanged'], 'Exact actual source development receipt required')
    observations = {r['label']: r for r in receipt['observations']}
    def history(label):
        path = receipt_path.with_suffix('.evidence') / (label + '-state.json')
        require(sha(path) == observations[label]['sha256'], 'Historical actual SQL observation bytes differ')
        return json.loads(path.read_text())
    captured = history('seed-three-order-graphs')['source']
    original = {e: {r['id']: r for r in [dict(zip(captured[e + '_data']['columns'], row))
                for row in captured[e + '_data']['rows']]} for e in FIELDS}
    paths = {'source': source, 'primary': primary, 'recovery': recovery}
    loaded = {name: read_database(path) for name, path in paths.items()}
    data = {name: item[0] for name, item in loaded.items()}
    domains = {name: business(value) for name, value in data.items()}
    require(domains['source'] == domains['primary'] == domains['recovery'], 'Full source and both replica domains differ')
    domain = domains['source']
    require({e: len(r) for e, r in domain.items()} == {'commerce_platform': 1, 'order_status': 3,
                'customer_order': 3, 'order_item': 6}, 'Complete business counts differ')
    fixture = json.loads(fixture_path.read_text())
    model = ET.parse(CASE / 'model.xml').getroot()
    root_id, root = next(iter(domain['commerce_platform'].items()))
    require(root['name'] == fixture['platform']['name'] == model.find('commerce_platform').get('name'), 'Root model/fixture differs')
    statuses = {r['code']: r for r in domain['order_status'].values()}
    constants = model.find('order_status').findall('_value')
    require(set(statuses) == {r.get('code') for r in constants}, 'Full constant catalog differs')
    for constant in constants:
        row = statuses[constant.get('code')]
        require(row['id'] == int(constant.get('id')) and row['commerce_platform'] == root_id, 'Constant identity or reference differs')
        for field in ['name', 'color']:
            require(row[field] == constant.get(field), 'Constant label differs')
        for field in ['display_order', 'progress']:
            require(type(row[field]) is str and Decimal(row[field]) == Decimal(constant.get(field)), 'Exact Decimal constant differs')
    orders = {r['order_number']: r for r in domain['customer_order'].values()}
    require(set(orders) == {r['order_number'] for r in fixture['orders']}, 'Order identity set differs')
    first = fixture['orders'][0]['order_number']
    initial_orders = {r['order_number']: r for r in original['customer_order'].values()}
    require(set(initial_orders) == set(orders), 'Historical initial Order identity set differs')
    for expected in fixture['orders']:
        row = orders[expected['order_number']]
        initial = initial_orders[expected['order_number']]
        require(initial['version'] == 1, 'Historical initial optimistic version differs')
        for field in ['order_number', 'buyer_reference', 'currency_code', 'total_minor', 'order_note']:
            require(initial[field] == expected[field] and type(initial[field]) is type(expected[field]),
                    'Historical initial Order differs from actual complete fixture')
        for field in row:
            if expected['order_number'] == first and field in ['version', 'order_note', 'update_time']:
                continue
            require(row[field] == initial[field] and type(row[field]) is type(initial[field]),
                    'Update changed an unrelated original Order field')
        require(row['commerce_platform'] == root_id and row['order_status'] == statuses[expected['order_status']]['id'], 'Order reference differs')
        for field in ['order_number', 'buyer_reference', 'currency_code', 'total_minor', 'order_note']:
            value = NOTE if field == 'order_note' and expected['order_number'] == first else expected[field]
            require(row[field] == value and type(row[field]) is type(value), 'Order scalar/null/empty/type differs')
        require(row['version'] == (2 if expected['order_number'] == first else 1), 'Order optimistic version differs')
        lines = {r['sku_code']: r for r in domain['order_item'].values() if r['customer_order'] == row['id']}
        require(set(lines) == {r['sku_code'] for r in expected['items']}, 'Full Order line set differs')
        for item in expected['items']:
            for field in ['sku_code', 'product_name', 'quantity', 'unit_price_minor', 'line_total_minor']:
                require(lines[item['sku_code']][field] == item[field]
                        and type(lines[item['sku_code']][field]) is type(item[field]), 'Line scalar/type differs')
        require(sum(r['quantity'] * r['unit_price_minor'] for r in lines.values()) == row['total_minor'], 'Integer business arithmetic differs')
    for entity, rows in domain.items():
        if entity != 'customer_order':
            require(rows == original[entity], 'Update changed another entity or original timestamp')
        for row in rows.values():
            require(type(row['id']) is int and row['id'] > 0 and type(row['version']) is int, 'Native ID/version storage differs')
            if entity != 'customer_order':
                require(row['version'] == 1, 'Unmodified domain version differs')
            for field in FIELDS[entity]:
                if field in REFERENCES:
                    require(type(row[field]) is int and row[field] in domain[REFERENCES[field]], 'Dangling or untyped reference')
                elif field.endswith('_time'):
                    millis(row[field])
    floors = {r['type_name']: r['current_level'] for r in data['source']['teaql_id_space']}
    mapping = {'CommercePlatform': 'commerce_platform', 'OrderStatus': 'order_status', 'CustomerOrder': 'customer_order', 'OrderItem': 'order_item'}
    require(set(floors) == set(mapping), 'Source allocator catalog differs')
    require(all(type(floors[k]) is int and floors[k] >= max(domain[e]) for k, e in mapping.items()), 'Source allocator floor differs')

    events = data['source']['teaql_event_outbox']
    require(len(events) == 4, 'Source must retain exactly three creates and one committed update')
    replay = {}
    baseline = None
    for index, event in enumerate(events, 1):
        require(event['source_runtime_id'] == SOURCE and event['source_sequence'] == index
                and event['model_hash'] == model_hash and digest(event['payload_json']) == event['payload_sha256'], 'Immutable Outbox identity/hash differs')
        payload = json.loads(event['payload_json'])
        require(payload['protocol_version'] == 1 and payload['source_runtime_id'] == SOURCE
                and payload['source_sequence'] == str(index) and payload['source_model_hash'] == model_hash
                and payload['change_set_id'] == event['change_set_id'], 'Immutable envelope differs')
        require(payload['audit']['actor_ref'] == 'case004-reviewer' and payload['audit']['comment'].strip()
                and payload['audit']['purpose'].strip(), 'Original source audit differs')
        require(len(payload['mutations']) == (3 if index <= 3 else 1), 'Committed graph fact count differs')
        graph_order, children = None, []
        for mutation in payload['mutations']:
            entity, identity = mutation['entity_type'], mutation['entity_id']
            require(entity in ['customer_order', 'order_item'] and type(identity) is str
                    and re.fullmatch(r'[1-9][0-9]*', identity), 'Canonical entity/textual ID differs')
            key = entity, int(identity)
            require(key[1] in domain[entity], 'Unknown captured domain identity')
            require(type(mutation['trace_chain']) is list and mutation['trace_chain'], 'Original trace chain missing')
            if index <= 3:
                require(key not in replay and mutation['operation'] == 'create' and mutation['base_version'] is None
                        and mutation['committed_version'] == '1' and set(mutation['fields']) == FIELDS[entity], 'Complete create fact differs')
                replay[key] = {'version': '1', 'fields': mutation['fields'].copy()}
                require(mutation['fields'] == projected(entity, original[entity][key[1]]),
                        'Original captured fact differs from independent SQL before later updates')
                if entity == 'customer_order':
                    require(graph_order is None, 'Multiple Orders in one fixture graph')
                    graph_order = identity
                else:
                    children.append(mutation['fields']['customer_order'])
            else:
                require(entity == 'customer_order' and key[1] == orders[first]['id'] and mutation['operation'] == 'update'
                        and mutation['base_version'] == '1' and mutation['committed_version'] == '2'
                        and set(mutation['fields']) == {'order_note', 'update_time'}, 'Actual note/time-only optimistic update differs')
                replay[key]['fields'].update(mutation['fields'])
                replay[key]['version'] = '2'
        if index <= 3:
            require(graph_order is not None and children == [{'entity_type': 'customer_order', 'entity_id': graph_order}] * 2,
                    'Committed graph joins unrelated lines')
        if index == 3:
            baseline = json.loads(json.dumps({e + ':' + str(i): v for (e, i), v in replay.items()}))
    require(set(replay) == {(e, i) for e in ['customer_order', 'order_item'] for i in domain[e]}, 'Captured identity coverage differs')
    for (entity, identity), fact in replay.items():
        row = domain[entity][identity]
        require(fact['version'] == str(row['version']) and fact['fields'] == projected(entity, row), 'Replayed immutable facts differ from physical committed state')
    require(data['source']['teaql_event_sequence'] == [{'source_runtime_id': SOURCE, 'current_sequence': 4}], 'Source high-watermark differs')
    cursors = {r['target_id']: r for r in data['source']['teaql_event_delivery_cursor']}
    require(set(cursors) == {'case004-primary-target', 'case004-recovery-target'}, 'Publisher target catalog differs')
    publications = {r['target_id']: r for r in data['source']['teaql_event_snapshot_publication']}
    require(set(publications) == set(cursors), 'Retained snapshot publication catalog differs')
    for lane, sequence in [('primary', 0), ('recovery', 3)]:
        target_id = 'case004-' + lane + '-target'
        require(cursors[target_id] == {'source_runtime_id': SOURCE, 'target_id': target_id, 'acked_sequence': 4,
                'model_hash': model_hash}, 'Publisher ACK cursor differs')
        publication = publications[target_id]
        require(publication['source_sequence'] == sequence and publication['acknowledged'] == 1
                and publication['model_hash'] == model_hash and digest(publication['payload_json']) == publication['payload_sha256'], 'Retained snapshot identity/digest differs')
        snapshot = json.loads(publication['payload_json'])
        require(snapshot['source_sequence'] == str(sequence) and snapshot['source_model_hash'] == model_hash
                and snapshot['source_runtime_id'] == SOURCE and snapshot['snapshot_version'] == 1
                and snapshot['entity_types'] == sorted(FIELDS), 'Canonical snapshot catalog/boundary differs')
        expected = {(e, str(i)): {'version': str(r['version']), 'fields': projected(e, r)}
                    for e in ['commerce_platform', 'order_status'] for i, r in domain[e].items()}
        if sequence == 3:
            for name, value in baseline.items():
                entity, identity = name.split(':')
                expected[(entity, identity)] = value
        actual = {(r['entity_type'], r['entity_id']): {'version': r['version'], 'fields': r['fields']} for r in snapshot['rows']}
        require(len(actual) == len(snapshot['rows']) and actual == expected, 'Snapshot does not freeze exact original domain facts')
        target = data[lane]
        require(len(target['teaql_event_snapshot']) == 1, 'Target snapshot identity count differs')
        require(target['teaql_event_snapshot'][0] == {k: publication[k] for k in ['source_runtime_id', 'snapshot_id',
                'source_sequence', 'model_hash', 'payload_sha256', 'payload_json']}, 'Target retained different snapshot bytes')
        require(target['teaql_event_checkpoint'] == [{'source_runtime_id': SOURCE, 'source_sequence': 4, 'model_hash': model_hash}], 'Target watermark was rewound or differs')
        expected_events = events if lane == 'primary' else events[3:]
        require(sorted(target['teaql_event_inbox'], key=lambda r: r['source_sequence']) == [{'source_runtime_id': r['source_runtime_id'], 'change_set_id': r['change_set_id'],
                'source_sequence': r['source_sequence'], 'payload_sha256': r['payload_sha256']} for r in expected_events], 'Inbox deduplication identity differs')
        require(sorted(target['teaql_event_applied_payload'], key=lambda r: r['source_sequence']) == [{'source_runtime_id': r['source_runtime_id'], 'source_sequence': r['source_sequence'],
                'change_set_id': r['change_set_id'], 'payload_json': r['payload_json']} for r in expected_events], 'Target failed to retain original committed payload bytes')
        for table in ['teaql_event_outbox', 'teaql_event_sequence', 'teaql_event_delivery_cursor', 'teaql_event_snapshot_publication']:
            require(not target[table], 'Receiver unexpectedly became a producer')
    rejection = data['primary']['teaql_event_rejection']
    require(len(rejection) == 1 and rejection[0]['reason_code'] == 'INVALID_SIGNATURE'
            and rejection[0]['source_sequence'] == 1, 'Actual authenticated rejection audit differs')
    require(not data['recovery']['teaql_event_rejection'], 'Recovery target has unexpected rejection state')
    journal = data['source']['teaql_event_delivery_journal']
    require(len(journal) == 7 and sum(r['attempts'] for r in journal) == 10 and sum(r['failures'] for r in journal) == 1,
            'Actual source retry/failure journal differs')
    for row in journal:
        require(row['last_outcome'] == 'ACKNOWLEDGED' and row['dead_letter'] == 0 and row['rejections'] == 0
                and row['model_hash'] == model_hash, 'Source has unresolved or mismatched delivery state')
        target = row['target_id']
        require(target in cursors, 'Unknown journal target')
        event = publications[target] if row['kind'] == 'snapshot' else events[row['source_sequence'] - 1]
        identity = event['snapshot_id'] if row['kind'] == 'snapshot' else event['change_set_id']
        require(row['identity_fingerprint'] == digest(identity) and row['payload_fingerprint'] == event['payload_sha256'], 'Delivery journal is not bound to original immutable bytes')
    return {'status': 'PASS', 'scope': 'Local source-candidate Java/SQLite IPC scenario only; no public-release/provider/HTTP/TFP parity claim',
            'database_sha256': {n: item[1] for n, item in loaded.items()}, 'all_database_bytes_unchanged': True,
            'domain_tables': 4, 'domain_rows_per_database': 13, 'source_sets': 4, 'source_facts': 10,
            'snapshot_boundaries': [0, 3], 'snapshot_rows': [4, 13], 'final_source_ack_cursors': [4, 4],
            'target_checkpoints': [4, 4], 'target_inbox_rows': [4, 1], 'delivery_attempts': 10, 'recorded_transport_failures': 1,
            'authentication_rejections': 1, 'exact_full_domain_convergence': True, 'original_payload_bytes_retained': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'primary', 'recovery']:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--model-hash', required=True)
    parser.add_argument('--native-receipt', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, default=CASE / 'order-fixture.json')
    o = parser.parse_args()
    try:
        require(bool(re.fullmatch(r'sha256:[0-9a-f]{64}', o.model_hash)), 'Invalid accepted model identity')
        print(json.dumps(verify(o.source, o.primary, o.recovery, o.model_hash, o.fixture, o.native_receipt), sort_keys=True))
        return 0
    except Exception as failure:
        message = str(failure) if type(failure) is RuntimeError else 'Invalid schema or encoded value'
        print('CASE004_DELIVERY_ORACLE_FAIL: ' + type(failure).__name__ + ': ' + message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
