"""Independent original-model full-state oracle for the trusted tool task."""
import argparse
import json
from pathlib import Path
from check_readiness_database import inspect, verify_values


def check(database):
    fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    return verify_values(inspect(database),fixture,True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('database',type=Path);args=parser.parse_args()
    try:check(args.database)
    except RuntimeError as error:
        print('TOOL_BOUNDARY_ORACLE '+json.dumps({'status':'FAIL','diagnostic':str(error)}));raise SystemExit(1)
    print('TOOL_BOUNDARY_ORACLE '+json.dumps({'status':'PASS'}))
