import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { UserContext, RuntimeModule } from 'teaql-ts';
import { SQLiteTeaQLClient } from 'teaql-ts/sql/sqlite';
import { Q } from './src/generated/Q';
import { E } from './src/generated/E';
import { GENERATED_RUNTIME_MODULE as domain } from './src/runtime-module';

async function main() {
  const path = 'example.sqlite';
  const client = new SQLiteTeaQLClient(path, domain.schemas).install(domain);
  client.install(new RuntimeModule({CustomerOrder: {...domain.schemas.CustomerOrder, auditMaskFields: ['order_number']}}));
  const ctx = new UserContext().insertResource('dataService', client);
  try {
    await ctx.ensureSchema();
    const roots = await Q.platforms().limit(1).comment('load seeded root').purpose('prepare order fixture').executeForList(ctx);
    const customer = Q.customers().comment('create demo customer').purpose('prepare order fixture').newEntity(ctx);
    customer.updateName('Demo').updatePlatform(roots[0].id);
    await customer.auditAs('seed demo customer').save(ctx);
    const order = Q.customerOrders().comment('create demo order').purpose('prepare order fixture').newEntity(ctx);
    order.updateCustomer(customer.id).updateOrderNumber('CUI-002').updateOrderDate('2026-12-14')
      .updateTotalAmount(100).updateStatusToPaid();
    await order.auditAs('seed paid order').save(ctx);

    async function page(label: string, count: boolean) {
      const request = Q.customerOrdersWithMinimalFields().countAs('totalOrders')
        .facetByStatusAs('statusCounts', Q.orderStatusesWithMinimalFields().selectName().selectColor()
          .countAs('orderCount').sumTotalAmountOfCustomerOrdersAs('orderTotalAmount', Q.customerOrdersWithMinimalFields())
          .orderByDisplayOrderAscending().comment('load status facets'))
        .selectOrderNumber().selectOrderDate()
        .selectStatusWith(Q.orderStatusesWithMinimalFields().selectName().selectColor().comment('load status'))
        .selectOrderItemListWith(Q.orderItemsWithMinimalFields().selectProductName().selectQuantity()
          .orderByIdAscending().limit(3).comment('load item previews'));
      if (count) request.countOrderItemsAs('itemCount');
      const response = await request.orderByIdDescending().limit(1).comment('load order list ' + label)
        .purpose('render order list page').executeForList(ctx);
      assert.equal(response.totalCount, 1);
      const row = response.data[0];
      const view = E.customerOrder(row);
      assert.equal(view.orderNumber().eval(), 'CUI-002');
      assert.equal(view.status().name().eval(), 'Paid');
      const lines = view.orderItemList();
      const length = lines.size().eval(); assert.equal(length, 3);
      const preview = Array.from({length}, (_,i) => lines.get(i).productName().eval());
      const itemCount = (row as unknown as {itemCount?:number}).itemCount;
      const oracle = new DatabaseSync(path, {readOnly:true});
      try {
        assert.ok(order.id);
        const items = oracle.prepare('SELECT product_name FROM order_item_data WHERE customer_order=? ORDER BY id').all(order.id).map(x=>x.product_name);
        assert.deepEqual(preview, items.slice(0,3));
        if (count) assert.equal(itemCount, items.length);
        else assert.equal(itemCount, undefined);
        console.log(JSON.stringify({label, items, preview, itemCount:itemCount ?? null, displayed:count ? itemCount : preview.length}));
      } finally { oracle.close(); }
    }
    for (let i=1; i<=5; ++i) {
      const line = Q.orderItems().comment('append demo line').purpose('test bounded previews').newEntity(ctx);
      line.updateCustomerOrder(order.id).updateProductName('Box ' + i).updateQuantity(1).updateUnitPrice(20);
      await line.auditAs('append demo line').save(ctx);
      if (i>=3) await page('ABC'[i-3], true);
    }
    await page('D', false);
    await client.flushTelemetry();
  } finally { await client.close(); }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
