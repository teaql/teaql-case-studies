SELECT teaql_sql_result_count AS returned, span_id, teaql_trace_chain AS chain
FROM "default"
WHERE trace_id = 'da9ffd70026f21334e6bab2d54a83631'
  AND body = 'TeaQL SQL execution'
  AND teaql_sql_debug LIKE '%order_item_data%'
GROUP BY span_id, returned, chain
