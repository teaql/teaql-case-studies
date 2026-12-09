"""One immutable-image local PostgreSQL fixture; retain its database after exit."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid
from verify import require

IMAGE='postgres@sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685'
USER='teaql_case002'
DATABASE='teaql_case002'


def query(container,database,sql):
    # Oracle-only trusted identifiers; no application-owned handwritten business SQL.
    require(re.fullmatch('[a-z_][a-z0-9_]*',database) is not None,'Bound the owned test database identifier')
    result=subprocess.run(['docker','exec',container,'psql','--no-psqlrc','-U',USER,'-d',database,
        '-A','-t','-v','ON_ERROR_STOP=1','-c',sql],capture_output=True,text=True,timeout=30)
    require(result.returncode==0,'Independent psql failed: '+result.stderr)
    return result.stdout.strip()


def snapshot(container,database=DATABASE):
    schema=json.loads(query(container,database,"SELECT coalesce(json_agg(x ORDER BY table_name,ordinal_position),'[]'::json) FROM (SELECT table_name,column_name,ordinal_position,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='public') x"))
    tables=sorted({v['table_name'] for v in schema});rows={}
    for table in tables:
        require(re.fullmatch('[a-z_][a-z0-9_]*',table) is not None,'Introspected table identifier')
        order='"id"' if any(v['table_name']==table and v['column_name']=='id' for v in schema) else '1'
        rows[table]=json.loads(query(container,database,'SELECT coalesce(json_agg(x),\'[]\'::json) FROM (SELECT * FROM "'+table+'" ORDER BY '+order+') x'))
    return {'schema':schema,'tables':rows}


@contextmanager
def postgres(run,profile,evidence,scratch):
    container=None;data=evidence/'postgres-data';data.mkdir(mode=0o700)
    settings=Path(scratch)/'owned-postgres.json'
    try:
        # Public synthetic fixture only; no authentication/TLS qualification.
        require(IMAGE in run('postgres-image',['docker','image','inspect',IMAGE,'--format','{{json .RepoDigests}}']),
            'Use the exact cached immutable PostgreSQL image')
        name='teaql-video-school-pg-'+uuid.uuid4().hex[:12]
        container=run('postgres-create',['docker','create','--name',name,'--label','teaql.owner=video-production',
            '--memory','512m','--cpus','1','-p','127.0.0.1::5432','-e','POSTGRES_HOST_AUTH_METHOD=trust',
            '-e','POSTGRES_USER='+USER,'-e','POSTGRES_DB='+DATABASE,'-v',str(data.resolve())+':/var/lib/postgresql/data',IMAGE]).strip()
        require(re.fullmatch('[0-9a-f]{64}',container) is not None,'Capture the exact newly created owned container')
        profile.update(owned_postgres_id=container,postgres_image=IMAGE,retained_database_directory=str(data),
            fixture_scope='Owned loopback-only public synthetic data; credential-free trust authentication and no TLS. No production auth/security qualification.')
        run('postgres-start',['docker','start',container])
        port=int(run('postgres-port',['docker','port',container,'5432/tcp']).strip().rsplit(':',1)[1])
        for attempt in range(60):
            run('postgres-ready-'+str(attempt),['docker','exec',container,'pg_isready','-U',USER,'-d',DATABASE],allowed=(0,1,2))
            if profile['commands'][-1]['exit_code']==0:
                probe=run('postgres-ready-query-'+str(attempt),['docker','exec',container,'psql',
                    '--no-psqlrc','-U',USER,'-d',DATABASE,'-A','-t','-v','ON_ERROR_STOP=1','-c','SELECT 1'],allowed=(0,1,2))
                if profile['commands'][-1]['exit_code']==0 and probe.strip()=='1':break
            time.sleep(.2)
        else:raise RuntimeError('Owned PostgreSQL did not become ready')
        profile['postgres_server_version']=query(container,DATABASE,'SHOW server_version')
        profile['postgres_session_timezone']=query(container,DATABASE,'SHOW TimeZone')
        with os.fdopen(os.open(settings,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
            json.dump({'host':'127.0.0.1','port':port,'user':USER,'database':DATABASE},f)
        yield container,settings
    finally:
        if container:
            # Stop/remove only the ID returned by this fixture's own create call.
            stop=subprocess.run(['docker','stop','--time','10',container],capture_output=True,text=True,timeout=30)
            logs=subprocess.run(['docker','logs',container],capture_output=True,text=True,timeout=30)
            (evidence/'postgres-server.log').write_text(logs.stdout+logs.stderr)
            removed=subprocess.run(['docker','rm','-f',container],capture_output=True,text=True,timeout=30)
            profile.update(owned_postgres_stopped=stop.returncode==0,owned_postgres_removed=removed.returncode==0,
                database_directory_retained=data.is_dir())
            require(stop.returncode==removed.returncode==0,'Exact owned PostgreSQL lifecycle cleanup')
