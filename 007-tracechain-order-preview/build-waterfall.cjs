// Bundle fixed, masked OpenObserve results for offline reading. No service credentials or network requests.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const src = path.join(__dirname, 'intent-waterfall.mjs');
const input = process.argv[2] || path.join(__dirname, 'article.json');
const output = process.argv[3] || 'waterfall.html';

async function build() {
  const {orderTimeline,label} = await import(pathToFileURL(src));
  const {spanLabels} = await import(pathToFileURL(path.join(__dirname,'native-order-tree.mjs')));
  const {app, traces, spans} = JSON.parse(fs.readFileSync(input,'utf8'));
  assert.equal(app.service,traces.service);
  const cases = traces.cases.map(c => {
    const model = orderTimeline(c.id,spans,c.statements);
    assert.equal(model.spans,c.spans);
    const labels=spanLabels(model,spans,label);
    assert.equal(labels.size,c.spans);
    assert.deepEqual(labels,spanLabels(model,[...spans].reverse(),label));
    for(const row of model.rows) {
      const parent=c.statements.find(x=>x.span===row.span).parents[0].id;
      assert.equal(labels.get(parent)[3],row.chain[2] || model.comment);
      assert.equal(labels.get(row.span)[1],'SQL');
      if(row.chain[3]) assert(labels.get(row.span)[3].includes(row.chain[3]));
    }
    assert(model.rows.every(r => r.maskedSQL.startsWith('-- TeaQL MASKED;')));
    const entry = app.cases.find(x=>x.label===c.label);
    return {label:c.label, count:entry.items.length, display:entry.displayed, model};
  });
  assert.deepEqual(cases.map(c=>c.model.rows.length),[8,8,8,7]);
  const script = fs.readFileSync(src,'utf8').replaceAll('export function ','function ');
  const data = JSON.stringify(cases).replaceAll('<','\\u003c');
  const html = `<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>订单明细 · TeaQL 语义瀑布</title>
<style>
*{box-sizing:border-box}body{background:#f1f5f6;color:#143446;font:16px/1.5 system-ui;margin:0}
main{max-width:1160px;margin:24px auto;padding:0 14px}h1{font-size:clamp(22px,4vw,30px);margin:4px 0}
p{font-size:14px;color:#405969;margin:5px 0 16px}
nav{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}button{font:inherit;text-align:left;color:inherit;background:white;border:1px solid #c8d5db;border-radius:10px;padding:10px 14px;cursor:pointer}
button[aria-pressed=true]{border-color:#007662;background:#e2f6ef;box-shadow:inset 0 0 0 1px #007662}
button:hover{border-color:#007662}button small{display:block;margin-top:3px}
#note{margin:14px 0;font-size:15px}aside{font-size:13px;color:#526978;margin:14px 0}
@media(max-width:720px){nav{grid-template-columns:1fr 1fr}button{font-size:14px;padding:8px}main{margin:14px auto;padding:0 9px}}
</style>
<main><h1>订单有 5 条明细，为什么只看到 3 条？</h1>
<p>TeaQL TraceChain · OpenObserve 实测回放 · ${new Date(app.started).toISOString().slice(0,10)} UTC</p>
<nav aria-label="订单案例"></nav><div id="note" aria-live="polite"></div><div id="chart"></div>
<aside>时间轴从根请求开始，色条表示 SQLite 执行区间。返回行数来自 SQL 日志，显示总数来自程序，库中明细由单独的只读连接核对。中文为说明，英文为原始查询注释。</aside></main>
<script>
${script}
const cases=${data};
const names=['初始订单','追加 Box 4','保留计数','去掉计数'];
const notes=['三条都在预览内，预览长度恰好等于总数。','预览仍是三行，计数查询已经读到了第四条。','注意两行绿色的明细查询。计数返回一行，里面的值是 5。预览返回三行。','对比 C 组，统计全部明细的查询消失了。程序把预览长度 3 当成总数，数据库仍有 5 条。'];
const nav=document.querySelector('nav');
cases.forEach((c,i)=>{
 const btn=document.createElement('button'), title=document.createElement('b'), info=document.createElement('small');
 title.textContent=c.label+' · '+names[i];
 info.textContent='库中 '+c.count+' 条 · 显示 '+c.display+' 条';
 btn.append(title,info);
 btn.onclick=()=>{location.hash=c.label};
 nav.append(btn);
});
function select(){
 let i=cases.findIndex(c=>'#'+c.label===location.hash);
 if(i<0)i=2;
 Array.from(nav.children).forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)));
 document.querySelector('#note').textContent=notes[i];
 renderWaterfall(document.querySelector('#chart'),cases[i].model);
}
window.addEventListener('hashchange',select);select();
</script></html>`;
  fs.writeFileSync(output,html,{flag:'wx'});
}
build().catch(err=>{console.error(err);process.exitCode=1});
