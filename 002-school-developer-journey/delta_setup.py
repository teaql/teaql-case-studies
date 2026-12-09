"""Exact bundled source-rendered delta Checker/context derivation recipe."""
from teaql.core import Value


def derive_context_text(context, record, field_name, resource_key):
    value = context.get_resource(resource_key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("trusted text resource required")
    record[field_name] = Value.from_any(value)


def validation_view(record, previous, fields):
    view = {}
    for name in fields:
        if name in record:
            view[name] = Value.from_any(record[name])
        elif name in previous:
            view[name] = Value.from_any(previous[name])
        else:
            raise ValueError("complete validation view missing")
    return view


class _DeltaRegistryOverlay:
    def __init__(self, base, entity_type, composed):
        self.base, self.entity_type, self.composed = base, entity_type, composed

    def checker(self, entity_type):
        if entity_type == self.entity_type:
            return self.composed
        return self.base.checker(entity_type)


def install_delta_checker(context, entity_type, wrap):
    base = context.get_resource("checker_registry")
    if base is None:
        raise RuntimeError("generated checker registry missing")
    generated = base.checker(entity_type)
    if generated is None:
        raise RuntimeError("generated checker missing")
    composed = wrap(generated)
    if not callable(getattr(composed, "check_and_fix", None)):
        raise TypeError("a check_and_fix adapter is required")
    context.with_checker_registry(_DeltaRegistryOverlay(base, entity_type, composed))
    return base
