"""Actual School view-cache invalidation and process-local lock boundaries."""
import argparse
import asyncio
import json
from pathlib import Path
import sqlite3
import sys
import time
from unittest.mock import patch
from uuid import uuid4
from Q import Q
from teaql.runtime import UserContext
from school_app import create_context,create_school,read_school,require
from school_readiness import SQLiteTrace
from cache_lock_recipe import (cached_school_view,remember_school_view,forget_school_view,
    try_school_lock,release_school_lock,require_remote_lock_provider)


def scoped_cache_key(context,application,school_id):
    scope=context.require_resource('trusted_tenant')
    require(isinstance(scope,str)and bool(scope.strip()),'Trusted cache scope must be configured')
    if type(school_id)is not int or school_id<=0:raise ValueError('school_id must be a positive integer')
    return json.dumps([application,scope,'School',school_id],separators=(',',':'))


def lookup_cached_school(context,application,payload):
    if type(payload)is not dict or set(payload)!={'school_id'}:
        raise ValueError('Only school_id is accepted; scope and cache key belong to startup')
    return cached_school_view(context,scoped_cache_key(context,application,payload['school_id']))


async def child_process(options,key,lock_key):
    argv=[sys.executable,'-O',str(Path(__file__).resolve()),'--database',str(options.database),
        '--phase','child','--key',key,'--lock-key',lock_key]
    child=await asyncio.create_subprocess_exec(*argv,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
    try:
        stdout,stderr=await asyncio.wait_for(child.communicate(),30)
        require(child.returncode==0,'Owned native child failed: '+stdout.decode()+stderr.decode())
        values=[json.loads(s.removeprefix('CACHE_LOCK_RESULT '))for s in stdout.decode().splitlines()if s.startswith('CACHE_LOCK_RESULT ')]
        require(len(values)==1 and values[0]['status']=='PASS','One real child outcome')
        return values[0]
    finally:
        if child.returncode is None:child.kill();await child.communicate()


async def run(options,trace):
    fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    config=json.loads(Path(__file__).with_name('cache-lock-fixture.json').read_text())
    updated={**fixture,'student_capacity':config['updated_capacity']}
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    context.insert_resource('trusted_tenant',config['trusted_scope'])
    peer=UserContext.new().insert_resource('trusted_tenant',config['trusted_scope'])
    prefix='case002:'+str(uuid4());keys=[];locks=[];result={'phase':options.phase};cleanup=[]
    def key(label):
        value=scoped_cache_key(context,prefix,1)+':'+label;keys.append(value);return value
    try:
        if options.phase=='create':
            await context.ensure_schema();await context.ensure_schema();await create_school(context,fixture)
            result.update(school=await read_school(context,fixture));require(audit.count==4,'Three seeds and one business create')
        elif options.phase=='child':
            require(cached_school_view(context,options.key)is None,'Another process cannot see the parent memory cache')
            acquired=try_school_lock(context,options.lock_key,0,0)
            require(acquired,'Same local lock key belongs to independent process memory')
            try:result.update(school=await read_school(context,updated),parent_cache_visible=False,same_local_lock_acquired=True)
            finally:release_school_lock(context,options.lock_key)
            require(audit.count==0 and trace.kinds()=={'ddl':0,'mutations':0,'selects':1},'Child performs one real bounded read only')
        elif options.phase=='cache':
            view=await read_school(context,fixture);cache_key=scoped_cache_key(context,prefix,view['id']);keys.append(cache_key)
            remember_school_view(context,cache_key,view,None)
            start=(trace.connections,len(trace.sql));hit=lookup_cached_school(peer,prefix,{'school_id':view['id']})
            require(hit==view,'Different contexts in one process share the cache namespace')
            other=UserContext.new().insert_resource('trusted_tenant',config['other_scope'])
            require(scoped_cache_key(other,prefix,view['id'])!=cache_key and lookup_cached_school(other,prefix,{'school_id':view['id']})is None,
                'The application adapter binds cache lookup to the trusted context scope')
            require(cached_school_view(other,cache_key)==view,'Raw process cache does not enforce tenant authorization')
            rejected=[]
            for label,payload in [('scope',{'school_id':1,'trusted_tenant':config['trusted_scope']}),
                ('raw-key',{'school_id':1,'key':cache_key}),('bool-id',{'school_id':True}),('text-id',{'school_id':'1'})]:
                try:lookup_cached_school(other,prefix,payload)
                except ValueError:rejected.append(label)
                else:raise RuntimeError('Client cache governance accepted: '+label)
            try:lookup_cached_school(UserContext.new(),prefix,{'school_id':1})
            except Exception as error:
                require(str(error)=='Resource trusted_tenant not found','Exact missing trusted scope diagnostic');rejected.append('missing-trusted-scope')
            else:raise RuntimeError('Cache lookup accepted missing trusted scope')
            hit['student_capacity']=7;require(cached_school_view(context,cache_key)==view,'Application helper copies mutable cached views')
            require(context.get_from_local_cache(cache_key,list)is None,'Wrong expected type is a cache miss')
            require((trace.connections,len(trace.sql))==start,'Memory hits/type checks cannot open SQLite or issue SQL')
            school=await(Q.schools().with_name_is(fixture['name']).limit(2)
                .comment('Load the complete School before testing cache invalidation')
                .purpose('Keep actual persisted mutation separate from a stale cached view').execute_for_one(context))
            require(school is not None,'Persisted School exists');school.update_student_capacity(config['updated_capacity'])
            await school.audit_as('Increase School capacity for the native cache invalidation task').save(context)
            fresh=await read_school(context,updated);stale=cached_school_view(context,cache_key)
            require(fresh['student_capacity']==900 and stale['student_capacity']==800 and audit.count==1,'Actual write does not automatically refresh the plain view cache')
            local_key=prefix+':cross-process';locks.append(local_key)
            require(try_school_lock(context,local_key,0,0)and not try_school_lock(peer,local_key,0,0),'Parent really holds the local lock')
            child=await child_process(options,cache_key,local_key)
            require(not try_school_lock(peer,local_key,0,0),'Child acquisition does not release the still-held parent lock')
            release_school_lock(context,local_key)
            start=(trace.connections,len(trace.sql));forget_school_view(context,cache_key)
            require(cached_school_view(context,cache_key)is None and (trace.connections,len(trace.sql))==start,'Explicit invalidation is memory-only')
            refreshed=await read_school(context,updated);remember_school_view(context,cache_key,refreshed,None)
            require(cached_school_view(peer,cache_key)==fresh,'Refresh from actual database result')
            ttl_key=key('positive-ttl');zero_key=key('zero-ttl');default_key=key('unset-ttl');negative_key=key('negative-ttl')
            remember_school_view(context,ttl_key,fresh,config['ttl_seconds']);remember_school_view(context,zero_key,fresh,0)
            remember_school_view(context,default_key,fresh,None);remember_school_view(context,negative_key,fresh,-1)
            start=(trace.connections,len(trace.sql));before=time.monotonic();await asyncio.sleep(config['ttl_wait_seconds'])
            require(cached_school_view(peer,ttl_key)is None,'Positive-second TTL expires')
            require(all(cached_school_view(peer,k)==fresh for k in [zero_key,default_key,negative_key]),'Unset and non-positive TTL do not expire automatically')
            require((trace.connections,len(trace.sql))==start,'TTL/cache operations do not query SQL')
            result.update(cache_key_trusted_scope=True,other_scope_miss=True,raw_cross_scope_read_possible=True,scope_rejections=rejected,
                cached_capacity=stale['student_capacity'],persisted_capacity=fresh['student_capacity'],refreshed_capacity=cached_school_view(peer,cache_key)['student_capacity'],same_process_shared=True,mutable_view_copied=True,type_mismatch_is_miss=True,cache_hits_sql_free=True,invalidation_sql_free=True,ttl_sql_free=True,ttl_elapsed_seconds=time.monotonic()-before,positive_ttl_expired=True,nonpositive_ttl_retained=True,child=child)
        elif options.phase=='locks':
            local_key=prefix+':ownership';lease_key=prefix+':lease';locks.extend([local_key,lease_key])
            require(try_school_lock(context,local_key,0,0),'Initial actual local acquisition')
            require(try_school_lock(context,local_key,0,0),'Same context can reacquire')
            require(not try_school_lock(peer,local_key,0,0),'Another context is excluded')
            release_school_lock(peer,local_key);require(not try_school_lock(peer,local_key,0,0),'A non-owner cannot unlock')
            before=time.monotonic();require(not await asyncio.to_thread(try_school_lock,peer,local_key,config['lock_wait_millis'],0),'Timeout cannot grant a held lock')
            waited=time.monotonic()-before;require(.06<=waited<2,'Timeout is bounded and interpreted in milliseconds')
            release_school_lock(context,local_key);require(try_school_lock(peer,local_key,0,0),'Release permits the next context');release_school_lock(peer,local_key)
            require(try_school_lock(context,lease_key,0,config['lock_expire_millis'])and not try_school_lock(peer,lease_key,0,0),'Unexpired lease excludes another context')
            await asyncio.sleep(config['lock_expire_wait_seconds']);require(try_school_lock(peer,lease_key,0,0),'Expired lease allows another owner')
            release_school_lock(context,lease_key);require(not try_school_lock(context,lease_key,0,0),'Old owner cannot unlock the new owner')
            release_school_lock(peer,lease_key);require(try_school_lock(context,lease_key,0,0),'New owner explicitly releases')
            require(context.get_resource('RemoteLockProvider')is None,'This fixture has no remote lock provider')
            fallback=context.try_remote_lock(prefix+':unconfigured-remote',0,0)
            require(fallback is True,'Retain the actual unconfigured fallback; never treat it as remote exclusion')
            try:require_remote_lock_provider(context)
            except RuntimeError as error:require(str(error)=='a remote lock provider is required','Exact application guard diagnostic')
            else:raise RuntimeError('Missing remote provider must fail closed at the application boundary')
            require(trace.connections==0 and not trace.sql and audit.count==0,'Local lock and missing-provider guard issue zero SQLite work')
            result.update(same_context_reacquire=True,other_context_excluded=True,wrong_owner_release_rejected=True,timeout_seconds=waited,lease_expired=True,old_owner_cannot_release_new=True,unconfigured_remote_fallback=fallback,missing_remote_provider_guard='REJECTED',remote_exclusion_qualified=False)
        else:
            result.update(school=await read_school(context,updated));require(audit.count==0 and trace.kinds()=={'ddl':0,'mutations':0,'selects':1},'Fresh process read is SELECT-only')
        result['committed_audits']=audit.count
    finally:
        try:
            for k in keys:forget_school_view(context,k)
            for k in locks:release_school_lock(context,k);release_school_lock(peer,k)
        finally:
            try:await service.close();cleanup.append('provider-closed')
            finally:await asyncio.to_thread(telemetry.shutdown);cleanup.append('telemetry-stopped')
    result.update(status='PASS',cleanup=cleanup,driver_connections=trace.connections,driver_statements=len(trace.sql),driver_kinds=trace.kinds())
    print('CACHE_LOCK_RESULT '+json.dumps(result,sort_keys=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',type=Path,required=True)
    parser.add_argument('--phase',choices=['create','cache','locks','child','read'],required=True);parser.add_argument('--key');parser.add_argument('--lock-key');options=parser.parse_args()
    if options.phase=='child'and(not options.key or not options.lock_key):parser.error('Child phase requires the exact parent cache and lock keys')
    trace=SQLiteTrace()
    with patch('sqlite3.connect',trace.connect):asyncio.run(run(options,trace))
