"""Real awaited School work and ordered cleanup, including an application error."""
import argparse
import asyncio
import json
from pathlib import Path
from school_app import create_context,create_school,read_school,require


class TaskProbeFailure(RuntimeError):
    pass


async def run_owned(options,events,result):
    fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    context,service,audit=create_context(options.database)
    telemetry=context.runtime_telemetry();events.append('context-created')
    try:
        await context.ensure_schema();events.append('schema-ready')
        events.append('business-start')
        if options.phase=='create':await create_school(context,fixture)
        result['school']=await read_school(context,fixture)
        events.append('business-complete')
        if options.phase=='fail':
            events.append('planned-business-failure')
            raise TaskProbeFailure('Synthetic application failure after the awaited School read')
    finally:
        try:
            events.append('provider-close-start')
            await service.close()
            events.append('provider-close-finished')
        finally:
            events.append('telemetry-shutdown-start')
            await asyncio.to_thread(telemetry.shutdown)
            events.append('telemetry-shutdown-finished')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--phase',choices=['create','read','fail'],required=True);options=p.parse_args()
    events=[];result={};error=None
    try:asyncio.run(run_owned(options,events,result))
    except TaskProbeFailure as failure:
        require(options.phase=='fail','Only the explicit failure control may catch this task error')
        error={'type':type(failure).__name__,'diagnostic':str(failure)}
    require((error is not None)==(options.phase=='fail'),'Require the actual planned application error')
    expected=['context-created','schema-ready','business-start','business-complete']
    if options.phase=='fail':expected.append('planned-business-failure')
    expected+=['provider-close-start','provider-close-finished',
               'telemetry-shutdown-start','telemetry-shutdown-finished']
    require(events==expected,'Awaited work and real cleanup must complete in the declared order')
    require('school' in result,'Require actual awaited native School data before cleanup')
    print('SCHOOL_ASYNC_OWNER_RESULT '+json.dumps({'status':'PASS','phase':options.phase,
        'taskOutcome':'expected-application-error' if error else 'completed',
        'observedError':error,'events':events,'school':result['school'],
        'providerCloseCalls':events.count('provider-close-start'),
        'telemetryShutdownCalls':events.count('telemetry-shutdown-start'),
        'cleanupAwaitedBeforeProcessResult':True},sort_keys=True))


if __name__=='__main__':main()
