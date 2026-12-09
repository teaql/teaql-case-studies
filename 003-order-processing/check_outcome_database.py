"""Independent complete four-table outcome oracle; no generated-domain imports."""
import argparse
import json
from pathlib import Path
from check_retained_database import snapshot, require


def check(database, baseline, fixture, phase):
    actual = snapshot(database)
    if phase in {'seed', 'unknown-before'}:
        require(actual == baseline, 'Confirmed unchanged outcome modified stored domain state')
        return actual
    note = {'confirmed': fixture['confirmed_note'], 'unknown-after': fixture['unknown_after_note'],
        'delivery': fixture['delivery_note']}[phase]
    for table, before in baseline.items():
        after = actual[table]
        require(before['columns'] == after['columns'], 'Outcome schema changed: '+table)
        if table != 'customer_order_data':
            require(before == after, 'Unrelated domain table changed: '+table)
            continue
        columns = before['columns']
        require(len(before['rows']) == len(after['rows']), 'Outcome Order count changed')
        require(sum(dict(zip(columns, row))['id'] == 1 for row in before['rows']) == 1,
            'Require exactly one independent target Order')
        for old, new in zip(before['rows'], after['rows']):
            left, right = dict(zip(columns, old)), dict(zip(columns, new))
            require(left['id'] == right['id'], 'Outcome identity changed')
            for field in columns:
                if left['id'] == 1 and field == 'order_note':
                    require(right[field] == note, 'Outcome note mismatch')
                elif left['id'] == 1 and field == 'version':
                    require(right[field] == left[field]+1, 'Outcome version mismatch')
                elif left['id'] == 1 and field == 'update_time':
                    require(right[field] >= left[field], 'Outcome timestamp moved backward')
                else:
                    require(right[field] == left[field], 'Unexpected Order field change: '+field)
    return actual


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('database', type=Path)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--fixture', type=Path, required=True)
    p.add_argument('--phase', choices=['seed', 'confirmed', 'unknown-before', 'unknown-after', 'delivery'], required=True)
    args = p.parse_args()
    check(args.database, json.loads(args.baseline.read_text()), json.loads(args.fixture.read_text()), args.phase)
    print('PASS complete four-table outcome oracle')
