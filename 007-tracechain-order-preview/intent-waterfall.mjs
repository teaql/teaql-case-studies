// Combine OTel timing and TeaQL SQL diagnostics only on exact trace + span identity.
export function orderTimeline(id, spans, statements) {
  const tree = spans.filter(s => s.trace_id === id);
  const byId = new Map(tree.map(s => [s.span_id, s]));
  const roots = tree.filter(s => !s.reference_parent_span_id);
  if (roots.length !== 1 || tree.length !== byId.size || roots[0].teaql_operation_name !== 'CustomerOrder.request')
    throw Error('订单请求不完整，无法确定唯一的根节点。');
  const root = roots[0];
  const sql = tree.filter(s => s.teaql_operation_name === 'sqlite.select');
  const seen = new Set();
  const rows = statements.map(({span, chain, rows, maskedSQL}) => {
    const s = byId.get(span);
    if (!sql.includes(s) || seen.has(span)) throw Error('SQL 与执行记录无法一一匹配。');
    seen.add(span);
    if (!Array.isArray(chain) || chain.length < 2 || !chain.every(x => typeof x === 'string' && x.trim()))
      throw Error('缺少查询目的或阶段说明。');
    const offset = Math.round((s.start_time - root.start_time) / 1000);
    if (!Number.isFinite(offset) || offset < 0 || !Number.isFinite(s.duration) || s.duration < 0 ||
        offset + s.duration > root.duration + 1) throw Error('执行时间不完整。');
    const path = [];
    let cursor = s;
    while (cursor !== root) {
      if (!cursor || path.length >= tree.length) throw Error('无法追溯到订单请求。');
      path.unshift(cursor.teaql_operation_name);
      cursor = byId.get(cursor.reference_parent_span_id);
    }
    return {span, chain, rows, maskedSQL, offset, duration:s.duration, path:[root.teaql_operation_name,...path]};
  }).sort((a,b) => a.offset - b.offset);
  if (!rows.length || rows.length !== sql.length || !(root.duration > 0)) throw Error('缺少 SQL 日志或调用时间。');
  const [purpose, comment] = rows[0].chain;
  if (rows.some(r => r.chain[0] !== purpose || r.chain[1] !== comment)) throw Error('查询上下文不一致。');
  return {id, purpose, comment, rows, duration:root.duration, spans:tree.length,
    errors:tree.filter(s => s.span_status === 'ERROR' || s.status_code === 2).length};
}

export function liveTimeline(id, spans, logs) {
  const statements = logs.filter(l => l.trace_id === id && l.body === 'TeaQL SQL execution').map(l => {
    if (l.teaql_sql_log_mode !== 'masked') throw Error('仅支持脱敏日志。');
    const chain = typeof l.teaql_trace_chain === 'string' ? JSON.parse(l.teaql_trace_chain) : l.teaql_trace_chain;
    return {span:l.span_id, chain:chain.map(n => n.detail), rows:l.teaql_sql_result_count, maskedSQL:l.teaql_sql_debug};
  });
  return orderTimeline(id, spans, statements);
}

// Labels explain known Order operations. The underlying chain always comes from the log.
export function label(row) {
  const [, , op, local] = row.chain;
  if (!op) return ['订单','读取本页订单'];
  if (op === "countAs('totalOrders')") return ['订单','统计订单总数'];
  if (op === "countOrderItemsAs('itemCount')") return ['明细','统计全部明细'];
  if (op === 'selectOrderItemListWith(...)' && local === 'load item previews') return ['明细','加载明细预览'];
  if (op === 'selectStatusWith(...)' && local === 'load status') return ['状态','读取订单状态'];
  if (op === "facetByStatusAs('statusCounts')") {
    if (local === 'load status facets') return ['汇总','加载状态名与颜色'];
    // Two SQL leaves share the same comment. Only distinguish their observed aggregates.
    if (local === 'aggregate status' && row.maskedSQL?.includes('AS "orderTotalAmount"')) return ['汇总','按状态汇总金额'];
    if (local === 'aggregate status' && row.maskedSQL?.includes('AS "orderCount"')) return ['汇总','按状态统计订单数'];
  }
  return ['查询','执行查询'];
}

const style = `
:host{display:block;container-type:inline-size;background:#fff;color:#173343;text-align:left;font:15px/1.45 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
*{box-sizing:border-box}
article{--cols:202px minmax(280px,31%) 1fr 64px 76px;max-width:1160px;margin:auto;background:white;border:1px solid #dae4e8;border-radius:12px;overflow:hidden;font-variant-numeric:tabular-nums}
header{background:#103445;color:white;padding:18px 22px}
h2{font-size:22px;line-height:1.35;margin:0 0 9px;display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
h2 span{font-size:14px;font-weight:500;color:#aff1dc}
.info{display:flex;gap:6px 26px;flex-wrap:wrap}
.info>span{min-width:0}
.info b{color:#82dbc8;font-size:13px;margin-right:9px}
.info code{font-size:14px;white-space:pre-wrap}
code,pre{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;overflow-wrap:anywhere}
.axis,summary{display:grid;grid-template-columns:var(--cols);align-items:center;padding:0 22px;gap:0 12px}
.axis{background:#f2f6f8;color:#4b6170;font-size:12px;line-height:1.4;padding-block:11px}
.axis div{display:flex;justify-content:space-between}
.axis>span,summary>span{text-align:right;white-space:nowrap}
details{--ink:#325da9;--wash:#edf3ff;border-top:1px solid #e3ecef}
details[data-kind=明细]{--ink:#017566;--wash:#ddf5ec}
details[data-kind=汇总]{--ink:#7552a5;--wash:#f3eefb}
details[data-kind=状态]{--ink:#935316;--wash:#fff2df}
summary{cursor:pointer;min-height:64px;list-style:none;padding-block:9px}
summary::-webkit-details-marker{display:none}
summary:hover,details[open] summary{background:#f3f9f9}
summary:focus-visible{outline:2px solid #238b88;outline-offset:-3px}
.name{display:flex;align-items:center;gap:8px;min-width:0}
.name b{font-size:15px;overflow-wrap:anywhere}
.comments{min-width:0;display:grid;gap:2px;text-align:left}
.comments code{white-space:pre-wrap;display:block;line-height:1.45;color:#475f70}
.comments code+code{padding-left:16px;position:relative}
.comments code+code:before{content:'↳';position:absolute;left:1px;top:-1px;color:#70848c}
.comments code:last-child{color:var(--ink);font-weight:600;font-size:14px}
.comments code:only-child{font-size:13px}
.axis .comment-title{color:#136657;font-size:13px}

.name i{flex:none;font-style:normal;font-weight:600;font-size:13px;background:var(--wash);color:var(--ink);border-radius:5px;padding:4px 7px}
.track{height:32px;position:relative;background:repeating-linear-gradient(to right,#dae5e9 0 1px,transparent 1px 25%);border-right:1px solid #dae5e9}
.track i{position:absolute;top:10px;height:12px;border-radius:3px;min-width:2px;background:var(--ink)}
summary>span{font-size:14px}
summary>span:last-child{font-weight:600;color:var(--ink)}
pre{margin:0 22px 16px;padding:14px;border-radius:6px;background:#eff4f7;color:#254355;white-space:pre-wrap;user-select:text}
footer{border-top:1px solid #dae4e8;padding:12px 22px;color:#506773;font-size:12px;overflow-wrap:anywhere;display:flex;gap:6px 18px;flex-wrap:wrap;justify-content:space-between}
@container(max-width:910px){
header{padding:15px 14px}h2{font-size:19px}.info{display:grid;gap:3px}.info b{display:inline-block;width:90px;white-space:nowrap}
.axis,summary{padding-inline:13px;grid-template-columns:minmax(0,1fr) auto;column-gap:6px}
.axis b:first-child{display:none}
.axis .comment-title:before{content:'业务阶段 / '}
.comments{grid-column:1/-1;grid-row:2;margin-top:5px}
summary{grid-template-columns:minmax(0,1fr) auto auto;gap:0 12px}
.name{grid-column:1;grid-row:1}
.name b{font-size:15px}.name i{font-size:12px;padding:3px 5px}
.axis{padding-block:7px}.axis div{grid-column:1/-1;grid-row:2;margin-top:4px}
.axis>span:first-of-type{display:none}

.track{grid-row:3;grid-column:1/-1;height:12px;margin-top:5px;background-color:#edf2f5}
.track i{top:1px;height:10px}
summary>span{grid-row:1;font-size:13px}
summary>span:last-child{grid-column:3}
.axis>span:last-child:before{content:'行数 · '}
@container(max-width:380px){
.name{gap:5px}.name b{font-size:14px}
summary>span{font-size:12px}summary{column-gap:8px}
.info code{font-size:13px}
}
pre{margin:0 12px 10px}footer{padding:10px 13px}
}
`;

export function renderWaterfall(host, model) {
  const dom = host.shadowRoot || host.attachShadow({mode:'open'});
  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  const {id,purpose,comment,duration,rows,errors,spans} = model;
  const ms = us => (us/1000).toFixed(2);
  const card = el('article'), head = el('header');
  const title = el('h2',purpose === 'render order list page' ? '渲染订单列表页' : '订单查询');
  title.append(el('span',rows.length+' 条 SQL · '+spans+' spans · '+errors+' 错误'));
  const info = el('div',undefined,'info');
  for (const [k,v] of [['purpose',purpose],['根 comment',comment]]) {
    const pair = el('span');
    pair.append(el('b',k),el('code',v));
    info.append(pair);
  }
  head.append(title,info);
  const axis = el('div',undefined,'axis'), ticks = el('div');
  for (const f of [0,.25,.5,.75,1]) ticks.append(el('span',f===0?'0':ms(f*duration)+(f===1?' ms':'')));
  axis.append(el('b','业务阶段'),el('b','原始 comment','comment-title'),ticks,el('span','返回行数'),el('span','SQL 耗时'));
  card.append(head,axis);
  for (const row of rows) {
    const [kind,name] = label(row);
    const d = el('details'), summary = el('summary'), caption = el('div',undefined,'name');
    d.dataset.kind = kind;
    d.dataset.spanId = row.span;
    caption.append(el('i',kind),el('b',name));
    // The header carries the shared root. Preserve every subsequent request
    // comment in order, including generated operations and nested comments.
    const comments = el('div',undefined,'comments');
    const branch = row.chain.length === 2 ? [comment] : row.chain.slice(2);
    for (const step of branch) comments.append(el('code',step));
    const track = el('div',undefined,'track'), bar = el('i');
    bar.style.left = (100*row.offset/duration)+'%';
    bar.style.width = (100*row.duration/duration)+'%';
    track.title = '+'+row.offset+' µs';
    track.append(bar);
    summary.append(caption,comments,track,el('span',(row.rows ?? '—')+' 行'),el('span',row.duration+' µs'));
    d.append(summary,el('pre',[row.chain.join(' → '),row.path.join(' → '),
      'Span ID  '+row.span+'    起点 +'+row.offset+' µs', '',row.maskedSQL || '无脱敏 SQL'].join('\n')));
    card.append(d);
  }
  const foot = el('footer');
  foot.append(el('span','OpenObserve · '+id),el('span','展开查看 Span ID、调用路径和脱敏 SQL'));
  card.append(foot);
  dom.replaceChildren(el('style',style),card);
}
