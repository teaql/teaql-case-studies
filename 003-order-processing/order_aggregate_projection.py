"""Aggregate-only preparation copied from retained source-rendered Assist."""
def prepare_customer_orders_aggregate(request):
    if not request.query.group_by_items or not request.query.aggregates:
        raise ValueError("configure a group and aggregates before projection setup")
    request.query.projection.clear()
    return request
