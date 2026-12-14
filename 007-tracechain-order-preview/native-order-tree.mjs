// OpenObserve 0.92.2 virtualizes the tree. Never associate a row by position.
const SERVICE = '[data-test^="trace-tree-span-service-name-"]';
const HEADER = '[data-test="trace-header-operation-name"]';
const ACTIVE = 'data-teaql-order-name';
const css = `
[data-teaql-order-name] > [data-test^="trace-tree-span-service-name-"],
[data-teaql-order-name] > [data-test^="trace-tree-span-kind-badge-"],
[data-teaql-order-name] > [data-test^="trace-tree-span-operation-name-"] {display:none!important}
.tq-order-label{display:flex;min-width:0;align-items:center;gap:8px;line-height:1.35;white-space:nowrap}
.tq-order-label b{font-size:13px;font-weight:600;flex:none}
.tq-order-label code,.tq-order-head small{font:12px/1.4 ui-monospace,Menlo,monospace;color:var(--color-text-secondary,#43576a);overflow:hidden;text-overflow:ellipsis}
.tq-order-label em{background:#e4f4ee;color:#05644f;font:600 11px/17px system-ui;padding:0 5px;border-radius:4px;flex:none}
.tq-order-label[data-type=sql] b{font:600 12px/1.3 ui-monospace,Menlo,monospace}
.tq-order-label[data-type=sql] code{font-family:inherit;font-size:12px}
.tq-order-label[data-type=relation] em{background:#edf1fa;color:#405499}
.tq-order-label[data-type=root] em{background:#123f58;color:#fff}
.tq-order-label[data-type=items] b{color:var(--color-text-positive,#047660)}
.tq-order-head{display:flex;gap:10px;flex:1;min-width:0;align-items:center;margin:0 12px;white-space:nowrap}
.tq-order-head button{border:1px solid #9cb3c7;border-radius:5px;padding:1px 7px;background:transparent;font:12px/18px system-ui;color:inherit;cursor:pointer;flex:none;margin-left:auto}
`;

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text) el.textContent = text;
  return el;
}

const relations = new Map([
  ['CustomerOrder.status','订单状态'],
  ['CustomerOrder.orderItemList','订单明细'],
]);

// Attribute a SQL comment to the query that issued it, never to a sibling
// relation span. Only one direct SELECT is unambiguous for a query label.
export function spanLabels(model, spans, label) {
  const tree = spans.filter(s => s.trace_id === model.id);
  const byId = new Map(tree.map(s => [s.span_id,s]));
  const names = new Map();
  const queries = new Map();
  for (const span of tree) {
    const op = span.teaql_operation_name;
    if (!span.reference_parent_span_id) {
      names.set(span.span_id, ['root','目的',model.purpose === 'render order list page' ? '渲染订单列表页' : '订单请求',model.purpose]);
    } else if (relations.has(op)) {
      names.set(span.span_id, ['relation','关联',relations.get(op),op]);
    }
  }
  for (const row of model.rows) {
    const parent = byId.get(row.span).reference_parent_span_id;
    const [kind, action] = label(row);
    const branch = row.chain.slice(2);
    const comment = branch[0] || model.comment;
    const last = branch.length > 1 ? branch.slice(1).join(' → ') : '';
    const text = row.maskedSQL || '';
    const fn = /\bCOUNT\(/i.test(text) ? 'COUNT' : /\bSUM\(/i.test(text) ? 'SUM' : 'SELECT';
    const table = text.match(/\bFROM\s+"([a-z0-9_]+)"/i)?.[1];
    const limit = text.match(/\bLIMIT\s+(\d+)\s*$/i)?.[1];
    const detail = last || (table ? table + (limit ? ' · LIMIT '+limit : '') : 'sqlite.select');
    const path = row.chain.join(' → ');
    names.set(row.span,['sql','SQL',fn,detail + (row.rows == null ? '' : ' · '+row.rows+' 行'),path]);
    if (byId.get(parent)?.teaql_operation_name?.endsWith('.list')) {
      queries.set(parent, queries.has(parent) ? null :
        [kind === '明细' ? 'items' : 'query','',action,comment,path]);
    }
  }
  for (const [id,value] of queries) if (value) names.set(id,value);
  return names;
}

export function decorateOrderTree(nativeBody, model, spans, label, signal) {
  const names = spanLabels(model,spans,label);
  const service = spans.find(s=>s.trace_id===model.id)?.service_name;
  if (!service || !names.size || signal.aborted) return;
  let original = false;
  const style = node('style',css);
  const head = node('div',null,'tq-order-head');
  const button = node('button','原始名称');
  button.type = 'button';
  const serviceLabel = node('small',service);
  serviceLabel.title = service;
  head.append(serviceLabel,button);
  document.head.append(style);

  function clear(box) {
    box.removeAttribute(ACTIVE);
    box.querySelector(':scope > .tq-order-label')?.remove();
  }
  function refresh() {
    const header = nativeBody.querySelector(HEADER);
    if (header && !header.contains(head)) header.append(head);
    for (const box of nativeBody.querySelectorAll('['+ACTIVE+']')) {
      const svc = box.querySelector(SERVICE);
      if (original || !box.querySelector('.tq-order-label') || !svc || svc.dataset.test !== 'trace-tree-span-service-name-'+box.getAttribute(ACTIVE)
          || svc.textContent.trim() !== service) clear(box);
    }
    if (original) return;
    for (const svc of nativeBody.querySelectorAll(SERVICE)) {
      const id = svc.dataset.test.slice('trace-tree-span-service-name-'.length);
      const value = names.get(id);
      const box = svc.parentElement;
      if (!value || svc.textContent.trim() !== service || box.hasAttribute(ACTIVE)) continue;
      const [type,tag,action,detail,chain] = value;
      const caption = node('span',null,'tq-order-label');
      caption.dataset.type = type;
      if (tag) caption.append(node('em',tag));
      caption.append(node('b',action),node('code',detail));
      const op = spans.find(s=>s.span_id===id && s.trace_id===model.id);
      caption.title = [service,op.operation_name,op.teaql_operation_name,chain || detail,id].join('\n');
      box.append(caption);
      box.setAttribute(ACTIVE,id);
    }
  }
  button.addEventListener('click', event=>{
    event.stopPropagation();
    original = !original;
    button.textContent = original ? '业务名称' : '原始名称';
    refresh();
  }, {signal});
  let frame=0;
  const observer = new MutationObserver(()=>{
    if (!frame) frame=requestAnimationFrame(()=>{frame=0;refresh();});
  });
  observer.observe(nativeBody,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['data-test']});
  signal.addEventListener('abort',()=>{
    observer.disconnect();
    cancelAnimationFrame(frame);
    for (const box of nativeBody.querySelectorAll('['+ACTIVE+']')) clear(box);
    head.remove();
    style.remove();
  },{once:true});
  refresh();
}
