"""Application-owned single-School validation scope over published delta callbacks."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from E import E
from teaql.core import Value
from teaql.runtime.i18n import CheckResult, ObjectLocation
from delta_setup import derive_context_text, validation_view, install_delta_checker
from school_app import create_context, require

ACTOR_KEY = 'trusted_actor_reference'
SCOPE_KEY = 'school_admissions_save_scope'


@dataclass(frozen=True)
class SchoolBefore:
    identity: int
    version: int
    active: bool
    capacity: int


class SchoolSaveScope:
    def __init__(self, owner, before, events):
        self.owner, self.before, self.events = owner, before, events
        self.closed = False
        self.calls = 0
        self.assigned_id = None

    @classmethod
    def create(cls, events):
        return cls(None, None, events)

    @classmethod
    def update(cls, entity, events):
        view = E.school(entity)
        before = SchoolBefore(view.id().eval(), view.version().eval(),
            view.active().eval(), view.student_capacity().eval())
        require(type(before.identity) is int and before.identity > 0
            and type(before.version) is int and before.version > 0
            and type(before.active) is bool and type(before.capacity) is int,
            'A complete live School is required for validation')
        return cls(entity, before, events)

    def require_live(self):
        require(not self.closed, 'School save scope is closed')

    def require_owner(self, entity):
        self.require_live()
        require(entity is self.owner and self.before is not None, 'School save scope belongs to another object')
        view = E.school(entity)
        require((view.id().eval(), view.version().eval()) == (self.before.identity, self.before.version),
            'School save scope identity or original version changed')

    def enter_callback(self, context, record):
        self.require_live()
        require(context.get_resource(SCOPE_KEY) is self, 'School validation scope mismatch')
        require(self.calls == 0, 'School single-save scope was already checked')
        self.calls += 1
        if self.before is None:
            self.assigned_id = Value.from_any(record.get('id')).try_i64()


class _RequireBoundSchool:
    def __init__(self, generated):
        self.generated = generated

    def check_and_fix(self, context, record, location, results):
        scope = context.get_resource(SCOPE_KEY)
        require(isinstance(scope, SchoolSaveScope), 'Bound School validation scope required')
        scope.require_live()
        self.generated.check_and_fix(context, record, location, results)


class _GuardRegistry:
    def __init__(self, base):
        self.base = base
        generated = base.checker('School')
        require(generated is not None, 'Keep the generated School checker')
        self.school = _RequireBoundSchool(generated)

    def checker(self, entity_type):
        return self.school if entity_type == 'School' else self.base.checker(entity_type)


def admissions_context(database, actor):
    require(isinstance(actor, str) and actor == actor.strip() and bool(actor), 'Trusted actor reference required')
    context, service, audit = create_context(database)
    context.insert_resource(ACTOR_KEY, actor).with_user_identifier(actor)
    context.with_checker_registry(_GuardRegistry(context.get_resource('checker_registry')))
    return context, service, audit


class _AdmissionsChecker:
    def __init__(self, base, scope):
        self.base, self.scope = base, scope

    def check_and_fix(self, context, record, location, results):
        self.scope.enter_callback(context, record)
        supplied = sorted(record)
        derive_context_text(context, record, 'reviewed_by_reference', ACTOR_KEY)
        self.base.check_and_fix(context, record, location, results)
        frozen = deepcopy(record)
        before = self.scope.before
        previous = {} if before is None else {'active': before.active, 'student_capacity': before.capacity}
        candidate = validation_view(record, previous, ('active', 'student_capacity'))
        active = candidate['active'].try_bool()
        capacity = candidate['student_capacity'].try_i64()
        if active is True and capacity is not None and capacity < 1:
            results.append(CheckResult('min', (location or ObjectLocation()).property('student_capacity'),
                input_value=capacity, system_value=1, entity_type='School'))
        require(record == frozen, 'Cross-field Checker must not change the pending delta')
        self.scope.events.append({'stage': 'bound-cross-check', 'suppliedBeforeFix': supplied,
            'activeSupplied': 'active' in supplied, 'capacitySupplied': 'student_capacity' in supplied,
            'idSupplied': 'id' in supplied, 'versionSupplied': 'version' in supplied,
            'active': active, 'capacity': capacity,
            'reviewedBy': Value.from_any(record.get('reviewed_by_reference')).try_text(),
            'baseline': None if before is None else {'id': before.identity, 'version': before.version,
                'active': before.active, 'capacity': before.capacity}, 'readOnlyCheck': True})


@contextmanager
def scoped_school_rules(context, scope, entity=None):
    scope.require_live()
    if scope.before is not None:
        scope.require_owner(entity)
    require(context.get_resource(SCOPE_KEY) is None, 'A School save scope is already active')
    previous = context.get_resource('checker_registry')
    context.insert_resource(SCOPE_KEY, scope)
    try:
        install_delta_checker(context, 'School', lambda base: _AdmissionsChecker(base, scope))
        yield
    finally:
        context.with_checker_registry(previous)
        context.insert_resource(SCOPE_KEY, None)
        scope.closed = True


async def save_scoped_school(context, entity, scope, reason):
    with scoped_school_rules(context, scope, entity):
        await entity.audit_as(reason).save(context)
