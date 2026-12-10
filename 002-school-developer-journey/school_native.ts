/** Application-owned full School task; generated library remains read-only. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { UserContext } from './teaql-ts';
import { SQLiteTeaQLClient } from 'teaql-ts/sql/sqlite';
import { GENERATED_RUNTIME_MODULE } from './runtime-module';
import { Q } from './generated/Q';
import { E } from './generated/E';
import { School } from './generated/models/School';

interface Fixture {
  platforms: {key: string; name: string; base_url: string}[];
  schools: {tenant: string; name: string; address: string; established_date: string;
    student_capacity: number; active: boolean; updated_address: string}[];
}
interface Identities { platforms: string[]; schools: string[] }

function handles(database: string): number {
  const target = path.resolve(database);
  return fs.readdirSync('/proc/self/fd').filter(fd => {
    try { return fs.readlinkSync('/proc/self/fd/' + fd) === target; }
    catch (error) { if ((error as NodeJS.ErrnoException).code === 'ENOENT') return false; throw error; }
  }).length;
}

function snapshot(entity: School) {
  const value = E.school(entity);
  return {
    id: value.id().eval(), version: value.version().eval(), name: value.name().eval(),
    address: value.address().eval(), established_date: value.establishedDate().eval(),
    student_capacity: value.studentCapacity().eval(), active: value.active().eval(),
    platform_id: value.platformId().eval(), school_type_id: value.schoolTypeId().eval(),
    create_time: value.createTime().eval(), update_time: value.updateTime().eval(),
  };
}

async function main(): Promise<void> {
  const [phase, database, fixturePath, identitiesPath] = process.argv.slice(2);
  assert(['seed', 'read', 'update'].includes(phase));
  const fixture: Fixture = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
  assert.equal(fixture.platforms.length, 2); assert.equal(fixture.schools.length, 2);
  const events: Readonly<Record<string, unknown>>[] = [];
  const service = new SQLiteTeaQLClient(database, GENERATED_RUNTIME_MODULE.schemas);
  service.install(GENERATED_RUNTIME_MODULE).setAuditSink(event => { events.push(event); });
  const context = new UserContext().insertResource('dataService', service);
  context.userIdentifier = 'case002-typescript-local-operator';
  let result: Record<string, unknown> | undefined;
  try {
    let bootstrapEvents = 0;
    let identities: Identities;
    if (phase === 'seed') {
      await context.ensureSchema(); bootstrapEvents = events.length;
      const root = await Q.platforms().withIdIs('1').limit(2)
        .comment('Load explicitly bootstrapped default Platform')
        .purpose('Use the generated default Data Graph without recreating it').executeForOne(context);
      assert(root); context.withActiveRoot({entity: 'platform', id: E.platform(root).id().eval()!});
      identities = {platforms: [], schools: []};
      for (const input of fixture.platforms) {
        const entity = await Q.platforms().comment('Create an additional isolated Platform')
          .purpose('Prepare the two synthetic School fixture owners').newEntity(context);
        entity.updateName(input.name); entity.updateBaseUrl(input.base_url);
        await entity.auditAs('Create the synthetic School fixture Platform').save(context);
        const id = E.platform(entity).id().eval(); assert.equal(typeof id, 'string');
        identities.platforms.push(id!);
      }
      for (const [index, input] of fixture.schools.entries()) {
        const platform = identities.platforms[index]; context.withActiveRoot({entity: 'platform', id: platform});
        const entity = await Q.schools().comment('Initialize the complete School fixture')
          .purpose('Create a real School with all required scalar fields').newEntity(context);
        entity.updatePlatform(platform); entity.updateSchoolTypeToPrimary();
        entity.updateName(input.name); entity.updateAddress(input.address);
        entity.updateEstablishedDate(input.established_date);
        entity.updateStudentCapacity(input.student_capacity); entity.updateActive(input.active);
        await entity.auditAs('Create the synthetic complete School fixture').save(context);
        const id = E.school(entity).id().eval(); assert.equal(typeof id, 'string');
        identities.schools.push(id!);
      }
      fs.writeFileSync(identitiesPath, JSON.stringify(identities), {mode: 0o600, flag: 'wx'});
    } else identities = JSON.parse(fs.readFileSync(identitiesPath, 'utf8'));
    assert.equal(identities.schools.length, 2); assert.equal(identities.platforms.length, 2);
    if (phase === 'update') {
      context.withActiveRoot({entity: 'platform', id: identities.platforms[0]});
      const entity = await Q.schools().withIdIs(identities.schools[0])
        .withPlatformMatching(Q.platforms().withIdIs(identities.platforms[0])).limit(2)
        .comment('Load complete current School state before correction')
        .purpose('Keep the stored optimistic version and every validation field').executeForOne(context);
      assert(entity); assert.equal(E.school(entity).version().eval(), 1);
      entity.updateAddress(fixture.schools[0].updated_address);
      await entity.auditAs('Correct Riverside School address after operator review').save(context);
      assert.equal(E.school(entity).version().eval(), 2);
    }
    const schools = [];
    for (const [index, id] of identities.schools.entries()) {
      context.withActiveRoot({entity: 'platform', id: identities.platforms[index]});
      const entity = await Q.schools().withIdIs(id)
        .withPlatformMatching(Q.platforms().withIdIs(identities.platforms[index])).limit(2)
        .comment('Read persisted full School state')
        .purpose('Verify typed fields and owner after a separate native command').executeForOne(context);
      assert(entity); const row = snapshot(entity); assert.equal(row.name, fixture.schools[index].name);
      assert.equal(row.platform_id, identities.platforms[index]); schools.push(row);
    }
    result = {status: 'PASS_NATIVE_ONLY', phase, schools, bootstrap_events: bootstrapEvents,
      business_events: events.length - bootstrapEvents, audit_events: events,
      sqlite_fds_before_close: handles(database)};
    assert((result.sqlite_fds_before_close as number) > 0);
  } finally { await service.close(); }
  const after = handles(database); assert.equal(after, 0);
  console.log('SCHOOL_TYPESCRIPT_RESULT ' + JSON.stringify({...result, sqlite_fds_after_close: after}));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
