"""Independent read-only oracle, also exercised on retained damaged copies."""
import argparse
import json
from pathlib import Path
from check_readiness_database import inspect, verify_values


def check(database):
    case = Path(__file__).resolve().parent
    fixture = json.loads((case/'school-fixture.json').read_text())
    fixture['address'] = json.loads((case/'diagnostics-fixture.json').read_text())['address']
    return verify_values(inspect(database), fixture, True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('database',type=Path)
    args=parser.parse_args()
    try: check(args.database)
    except RuntimeError as error:
        print('DIAGNOSTICS_ORACLE '+json.dumps({'status':'FAIL','diagnostic':str(error)}));raise SystemExit(1)
    print('DIAGNOSTICS_ORACLE '+json.dumps({'status':'PASS'}))
