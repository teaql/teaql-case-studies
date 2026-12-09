"""Synthetic framework-object control; not a generated business execution."""
import asyncio
from dataclasses import asdict
import json
from teaql.core.value import Value
from teaql.runtime.audit import MutationAuditKind, SafeAuditEvent, SafeAuditField
from school_diagnostics import SafeAuditCapture
from school_app import require
from sql_evidence import json_value


async def main():
    event = SafeAuditEvent(MutationAuditKind.CREATED, 'School', 1,
        (SafeAuditField('address', 'TE***9C', True, False),),
        mutation_governance={'operation_identity': Value.from_any(1)})
    try: json_value(asdict(event))
    except TypeError as error:
        require(str(error).endswith('teaql.core.value.Value'), 'Exact opaque native Value rejection')
        rejected = str(error)
    else: raise RuntimeError('Whole-event JSON must not stringify arbitrary governance values')
    capture = SafeAuditCapture(); await capture.on_safe_event(None, event)
    require(capture.events == [{'kind':'created','entity':'School',
        'fields':[{'field':'address','value':'TE***9C','masked':True,'truncated':False}]}],
        'Bounded safe field projection must not depend on opaque governance JSON')
    print('AUDIT_PROJECTION_CONTROL '+json.dumps({'status':'PASS', 'whole_event':'REJECTED',
        'diagnostic':rejected, 'bounded_fields':'PASS', 'scope':'Synthetic protocol object, not a new business save'}))


if __name__=='__main__': asyncio.run(main())
