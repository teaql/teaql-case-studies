#!/usr/bin/env python3
"""Independent, read-only SQL oracle for the source-candidate capture stage only."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET

CASE = Path(__file__).resolve().parent
SOURCE = 'case004-java-order-source'
FIELDS = {
    'commerce_platform': {'name', 'create_time', 'update_time'},
    'order_status': {'commerce_platform', 'name', 'code', 'display_order', 'color', 'progress'},
    'customer_order': {'commerce_platform', 'order_status', 'order_number', 'buyer_reference',
                       'currency_code', 'total_minor', 'order_note', 'create_time', 'update_time'},
    'order_item': {'customer_order', 'sku_code', 'product_name', 'quantity', 'unit_price_minor',
                   'line_total_minor', 'create_time', 'update_time'},
}
REFERENCES = {'commerce_platform': 'commerce_platform', 'order_status': 'order_status',
              'customer_order': 'customer_order'}


def require(value, message):
    # Keep active under python -O; never print actual payload or row values.
    if not value:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def millis(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}', value),
            'Noncanonical SQLite timestamp storage')
    date = datetime.strptime(value, '%Y-%m-%d %H:%M:%S.%f').replace(tzinfo=timezone.utc)
    delta = date - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return str(delta.days * 86400000 + delta.seconds * 1000 + delta.microseconds // 1000)


def verify(database, fixture_path, model_hash):
    before = sha(database)
    fixture = json.loads(fixture_path.read_text())
    model = ET.parse(CASE / 'model.xml').getroot()
    connection = sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA query_only=ON')
    try:
        require(connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'SQLite integrity failure')
        require(not connection.execute('PRAGMA foreign_key_check').fetchall(), 'SQLite foreign key failure')
        rows = {}
        for entity, fields in FIELDS.items():
            schema = connection.execute('PRAGMA table_info("' + entity + '_data")').fetchall()
            require({r['name'] for r in schema} == fields | {'id', 'version'}, 'Full model schema differs')
            rows[entity] = {r['id']: dict(r) for r in connection.execute('SELECT * FROM "' + entity + '_data" ORDER BY id')}
            for row in rows[entity].values():
                require(type(row['id']) is int and row['id'] > 0 and row['version'] == 1, 'Wrong native identity/version')
                for field in fields:
                    if field.endswith('_time'):
                        millis(row[field])
                    if field in REFERENCES:
                        require(type(row[field]) is int, 'Reference storage is not INTEGER')
        require({n: len(r) for n, r in rows.items()} == {'commerce_platform': 1, 'order_status': 3,
                    'customer_order': 3, 'order_item': 6}, 'Complete fixture row counts differ')
        root_id, root = next(iter(rows['commerce_platform'].items()))
        require(root['name'] == fixture['platform']['name'] == model.find('commerce_platform').get('name'),
                'Startup root differs from model and fixture')
        statuses = {r['code']: r for r in rows['order_status'].values()}
        constants = model.find('order_status').findall('_value')
        require(set(statuses) == {r.get('code') for r in constants}, 'Constant catalog differs')
        for constant in constants:
            row = statuses[constant.get('code')]
            require(row['id'] == int(constant.get('id')) and row['commerce_platform'] == root_id,
                    'Constant identity or root differs')
            for field in ['name', 'color']:
                require(row[field] == constant.get(field), 'Constant label differs')
            for field in ['display_order', 'progress']:
                require(type(row[field]) is str and Decimal(row[field]) == Decimal(constant.get(field)),
                        'Exact constant Decimal storage differs')
        orders = {r['order_number']: r for r in rows['customer_order'].values()}
        require(set(orders) == {r['order_number'] for r in fixture['orders']}, 'Order identity set differs')
        for expected in fixture['orders']:
            order = orders[expected['order_number']]
            require(order['commerce_platform'] == root_id and order['order_status'] == statuses[expected['order_status']]['id'],
                    'Order references differ')
            for field in ['order_number', 'buyer_reference', 'currency_code', 'order_note', 'total_minor']:
                require(order[field] == expected[field] and type(order[field]) is type(expected[field]),
                        'Order field value/type differs')
            items = {r['sku_code']: r for r in rows['order_item'].values() if r['customer_order'] == order['id']}
            require(set(items) == {r['sku_code'] for r in expected['items']}, 'Complete Order lines differ')
            total = 0
            for line in expected['items']:
                actual = items[line['sku_code']]
                for field in ['sku_code', 'product_name', 'quantity', 'unit_price_minor', 'line_total_minor']:
                    require(actual[field] == line[field] and type(actual[field]) is type(line[field]),
                            'Line field value/type differs')
                require(actual['line_total_minor'] == actual['quantity'] * actual['unit_price_minor'],
                        'Integer line arithmetic differs')
                total += actual['line_total_minor']
            require(type(order['total_minor']) is int and total == order['total_minor'], 'Integer Order arithmetic differs')
        floors = dict(connection.execute('SELECT type_name,current_level FROM teaql_id_space'))
        types = {'CommercePlatform': 'commerce_platform', 'OrderStatus': 'order_status',
                 'CustomerOrder': 'customer_order', 'OrderItem': 'order_item'}
        require(set(floors) == set(types), 'ID-space catalog differs')
        for java_type, entity in types.items():
            require(type(floors[java_type]) is int and floors[java_type] >= max(rows[entity]), 'ID allocation floor behind persisted rows')
        events = connection.execute('SELECT * FROM teaql_event_outbox ORDER BY source_sequence').fetchall()
        require(len(events) == 3, 'One outbox set per audited graph required')
        seen = set()
        changes = set()
        for sequence, event in enumerate(events, 1):
            require(event['source_runtime_id'] == SOURCE and event['source_sequence'] == sequence
                    and event['model_hash'] == model_hash, 'Outbox stream/model boundary differs')
            payload = json.loads(event['payload_json'])
            require(hashlib.sha256(event['payload_json'].encode()).hexdigest() == event['payload_sha256'], 'Outbox immutable byte digest differs')
            require(payload['protocol_version'] == 1 and payload['source_runtime_id'] == SOURCE
                    and payload['source_sequence'] == str(sequence) and payload['source_model_hash'] == model_hash
                    and payload['change_set_id'] == event['change_set_id'], 'Outbox envelope identity differs')
            require(event['change_set_id'] not in changes, 'Duplicate change-set identity')
            changes.add(event['change_set_id'])
            require(payload['audit']['actor_ref'] == 'case004-reviewer'
                    and bool(payload['audit']['comment'].strip()) and bool(payload['audit']['purpose'].strip()),
                    'Trusted audit attribution or intent differs')
            mutations = payload['mutations']
            require(len(mutations) == 3, 'Graph has missing or extra committed facts')
            graph_order = None
            graph_lines = []
            for mutation in mutations:
                entity = mutation['entity_type']
                require(entity in ['customer_order', 'order_item'], 'Canonical KSML entity type differs')
                identity = mutation['entity_id']
                require(type(identity) is str and re.fullmatch(r'[1-9][0-9]*', identity), 'Noncanonical textual ID')
                key = entity, int(identity)
                require(key not in seen and key[1] in rows[entity], 'Missing/duplicate committed domain identity')
                seen.add(key)
                row = rows[entity][key[1]]
                require(mutation['operation'] == 'create' and mutation['base_version'] is None
                        and mutation['committed_version'] == '1', 'Create version transition differs')
                fields = mutation['fields']
                require(set(fields) == FIELDS[entity], 'Committed set omitted/added a modeled field')
                require(type(mutation['trace_chain']) is list and bool(mutation['trace_chain']), 'Missing original trace chain')
                for field, value in fields.items():
                    actual = row[field]
                    if field in REFERENCES:
                        require(value == {'entity_type': REFERENCES[field], 'entity_id': str(actual)}, 'Committed reference differs from canonical SQL identity')
                        require(actual in rows[REFERENCES[field]], 'Dangling business reference')
                    elif field.endswith('_time'):
                        require(value == millis(actual), 'UTC millisecond wire value differs from physical storage')
                    elif type(actual) is int:
                        require(type(value) is str and value == str(actual), 'Committed integer lost its textual representation')
                    else:
                        require(value == actual and type(value) is type(actual), 'Committed value/null/empty differs from persisted row')
                if entity == 'customer_order':
                    require(graph_order is None, 'More than one Order in graph')
                    graph_order = row['id']
                else:
                    graph_lines.append(row['customer_order'])
            require(graph_order is not None and graph_lines == [graph_order, graph_order], 'Graph set combines unrelated Order lines')
        require(seen == {(entity, identity) for entity in ['customer_order', 'order_item'] for identity in rows[entity]},
                'Committed facts do not cover all saved business rows exactly once')
        sequence = connection.execute('SELECT source_runtime_id,current_sequence FROM teaql_event_sequence').fetchall()
        require([tuple(r) for r in sequence] == [(SOURCE, 3)], 'Source sequence state differs')
        for table, in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'teaql_event_%'"):
            if table not in ['teaql_event_sequence', 'teaql_event_outbox']:
                require(connection.execute('SELECT count(*) FROM "' + table + '"').fetchone()[0] == 0,
                        'Capture-only probe unexpectedly contains delivery/recovery state')
    finally:
        connection.close()
        require(before == sha(database), 'Read-only oracle changed database bytes')
    return {'status': 'PASS', 'scope': 'Independent capture-stage SQL oracle only; no delivery/restart/snapshot qualification',
            'database_sha256': before, 'database_bytes_unchanged': True, 'domain_tables': 4, 'orders': 3,
            'lines': 6, 'outbox_sets': 3, 'committed_facts': 9, 'all_modeled_fields_and_storage_types': True,
            'canonical_entities_and_references': True, 'exact_utc_millisecond_projection': True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', type=Path, required=True)
    p.add_argument('--fixture', type=Path, default=CASE / 'order-fixture.json')
    p.add_argument('--model-hash', required=True)
    o = p.parse_args()
    try:
        require(bool(re.fullmatch(r'sha256:[0-9a-f]{64}', o.model_hash)), 'Invalid accepted model hash')
        print(json.dumps(verify(o.database, o.fixture, o.model_hash), sort_keys=True))
        return 0
    except Exception as failure:
        # Error messages above are fixed descriptions; never dump captured data.
        message = str(failure) if type(failure) is RuntimeError else 'Invalid schema or encoded value'
        print('CASE004_CAPTURE_ORACLE_FAIL: ' + type(failure).__name__ + ': ' + message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
