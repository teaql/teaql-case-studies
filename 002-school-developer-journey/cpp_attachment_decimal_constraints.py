from decimal import Decimal,InvalidOperation
import re
def install(con):
 def decimal_valid(value):
  if not isinstance(value,str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?",value):return 0
  try:
   parsed=Decimal(value);parts=parsed.as_tuple();coefficient=int(''.join(map(str,parts.digits)))
   return int(parsed.is_finite() and -28<=parts.exponent<=0 and coefficient<=79228162514264337593543950335)
  except (InvalidOperation,ValueError):return 0
 con.create_function('teaql_decimal_valid',1,decimal_valid,deterministic=True)
 con.create_collation('TEAQL_DECIMAL',lambda a,b:(Decimal(a)>Decimal(b))-(Decimal(a)<Decimal(b)))
