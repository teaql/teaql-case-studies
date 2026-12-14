const fs = require('node:fs');
const {parseEnv} = require('node:util');
const assert = require('node:assert/strict');
const app = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const {service, started, cases} = app;
assert(/^teaql-cui-[a-f0-9]{12}$/.test(service));
const {CES_OBSERVE_AUTH: auth} = parseEnv(fs.readFileSync(process.argv[3],'utf8'));
assert(auth);
const start_time = (Date.parse(started)-30000)*1000, end_time = start_time+120000000;
const base = 'http://127.0.0.1:5080';
async function search(type, stream='default') {
  const sql = `SELECT * FROM "${stream}" WHERE service_name = '${service}' ORDER BY _timestamp ASC`;
  const res = await fetch(base+'/api/default/_search?type='+type,{
    method:'POST',redirect:'error',headers:{Authorization:'Basic '+auth,'Content-Type':'application/json'},
    body:JSON.stringify({query:{sql,start_time,end_time,size:1000}}),signal:AbortSignal.timeout(15000)
  });
  assert(res.ok,type+' HTTP '+res.status);
  const {hits} = await res.json();
  assert(hits.length>0 && hits.length<1000,type+' missing or truncated');
  return hits;
}
async function main(){
  let logs, spans, metrics;
  for(let attempt=0; ; attempt++) {
    try {
      [logs, spans, metrics] = await Promise.all([search('logs'),search('traces'),search('metrics','teaql_runtime_operation_count')]);
      const page = logs.filter(e=>e.body==='TeaQL SQL execution' && e.teaql_intent_purpose==='render order list page');
      assert(page.length>=31 && page.every(e=>spans.some(s=>s.trace_id===e.trace_id && s.span_id===e.span_id)), 'Waiting for SQL traces');
      break;
    } catch(error) {
      if(attempt>=14 || /HTTP 40[13]/.test(error.message)) throw error;
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
  }
  const sql=logs.filter(e=>e.body==='TeaQL SQL execution' && e.teaql_intent_purpose==='render order list page');
  const report = {service,start_time,end_time,logRecords:logs.length,
    traceSpans:spans.length,operationMetricSamples:metrics.length,pageSQL:sql.length,cases:[]};
  assert.equal(sql.length,31);
  for (const {label} of cases) {
    const leaves = sql.filter(e=>JSON.parse(e.teaql_trace_chain)[1]?.detail==='load order list '+label);
    assert.equal(leaves.length,label==='D'?7:8);
    const id = leaves[0].trace_id;
    const tree=spans.filter(s=>s.trace_id===id);
    const roots=tree.filter(s=>!s.reference_parent_span_id);
    assert.equal(roots.length,1);
    assert.equal(roots[0].teaql_operation_name,'CustomerOrder.request');
    assert.equal(new Set(leaves.map(e=>e.span_id)).size,leaves.length);
    const statements=leaves.map(e=>{
      assert.equal(e.trace_id,id);
      assert.equal(e.teaql_sql_log_mode,'masked');
      assert.equal(e.teaql_sql_outcome,'success');
      assert(e.teaql_sql_debug && !e.teaql_sql_debug.includes('CUI-002'));
      const parents=[];
      let spanId=e.span_id;
      while(spanId){
        const match=tree.filter(s=>s.span_id===spanId);
        assert.equal(match.length,1);
        assert(!parents.some(p=>p.id===spanId));
        parents.push({id:spanId,op:match[0].teaql_operation_name});
        spanId=match[0].reference_parent_span_id;
      }
      assert.equal(parents[0].op,'sqlite.select');
      assert.equal(parents.at(-1).id,roots[0].span_id);
      const chain=JSON.parse(e.teaql_trace_chain).map(n=>n.detail);
      assert.equal(chain[0],'render order list page');
      return {span:e.span_id,rows:e.teaql_sql_result_count,chain,parents:parents.slice(1),
         maskedSQL:e.teaql_sql_debug};
    });
    const count=statements.filter(s=>s.chain.at(-1)==="countOrderItemsAs('itemCount')");
    assert.deepEqual(count.map(s=>s.rows),label==='D'?[]:[1]);
    assert.deepEqual(statements.filter(s=>s.chain.at(-1)==='load item previews').map(s=>s.rows),[3]);
    const url=base+'/web/traces/trace-details?org_identifier=default&stream=default&trace_id='+id+'&from='+start_time+'&to='+end_time;
    console.log(url);
    report.cases.push({label,id,spans:tree.length,statements});
    console.log(label,id,tree.length,statements.length);
  }
  assert.equal(new Set(report.cases.map(c=>c.id)).size,4);
  const signatures = c=>c.statements.map(s=>s.maskedSQL).sort();
  assert.deepEqual(signatures(report.cases[2]).filter(s=>!s.includes('itemCount')),signatures(report.cases[3]));
  const fields = ['trace_id','span_id','reference_parent_span_id','teaql_operation_name','start_time','duration','span_status','status_code'];
  const timing = spans.filter(s=>report.cases.some(c=>c.id===s.trace_id))
    .map(s=>Object.fromEntries(fields.map(k=>[k,s[k]])));
  fs.writeFileSync(process.argv[4],JSON.stringify({app,traces:report,spans:timing})+'\n',{flag:'wx'});
}
main().catch(e=>{console.error(e);process.exitCode=1});
