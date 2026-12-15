"""Local fleet operation receipts shared by RPC and filesystem recovery."""
from __future__ import annotations

import mask_core as c
import mask_fleet as fleet
import mask_resolve as resolve

MAX_SCOPE_PACKAGES = 128
OPERATION_FIELDS = ('schema_version', 'id', 'device', 'controller', 'epoch', 'sequence', 'revision',
                    'generation', 'action', 'digest', 'scope', 'status', 'result')
OPERATION_OPTIONAL = ('contribution',)


def digest(value):
    if not isinstance(value, str) or not resolve.SHA.fullmatch(value):
        c.fail('rpc.invalid', 'Expected a full SHA-256 digest.', 4)
    return value


def contribution_name(intent):
    return 'fleet-' + intent['controller']


def state_view(state, root):
    record = c.consumer_records(state)[str(root)]
    bindings = [dict(coordinate=resolve.coordinate(link['resolution']), agent=link['target'],
                     commit=link['resolution']['commit'], payload_digest=link['resolution']['payload_digest'])
                for _, link in sorted(record['links'].items())]
    return dict(generation=state['generation'], scope_type=c.consumer_scope(state, root), bindings=bindings)


def operation_path(home, operation):
    return fleet.path(home, 'operations/' + fleet.identifier(operation))


def validate_journal(pending):
    entry = pending['fleet']
    c.fields(entry, ('before', 'after'), family='recovery')
    before, after = entry['before'], entry['after']
    c.fields(before, OPERATION_FIELDS, OPERATION_OPTIONAL, family='recovery')
    for key in ('id', 'device', 'controller'):
        fleet.identifier(before[key])
    for key in ('digest', 'revision'):
        digest(before[key])
    fleet.number(before['epoch'], minimum=1)
    fleet.number(before['sequence'], minimum=1)
    fleet.token(before['scope'])
    c.fields(after, before.keys(), family='recovery')
    combined = pending['operation'] == 'upgrade'
    forbidden = ('git', 'controls', 'launcher', 'setup', 'retired_files', 'development', 'manifests')
    if any(pending.get(key) for key in forbidden) or not combined and pending.get('files'):
        c.fail('recovery.conflict', 'A fleet apply journal cannot change local controls or run setup.', 8)
    if pending['operation'] not in ('apply', 'upgrade') or len(pending['selected']) != 1 or before['action'] != 'apply' or before['status'] != 'accepted' or before['result'] is not None or before['generation'] != pending['base_generation']:
        c.fail('recovery.conflict', 'Fleet journal requires one accepted pinned apply.', 8)
    result = after['result']
    rollout = 'contribution' in before
    c.fields(result, ('generation', 'scope_type', 'bindings', 'plan', 'changed', 'host_load') +
             (('contribution', 'outcomes', 'observed_at') if rollout else ()), family='recovery')
    root, = pending['selected']
    old = c.consumer_records(pending['before_state'])[root].get('profiles', {})
    new = c.consumer_records(pending['after_state'])[root].get('profiles', {})
    changed = {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}
    if combined and (not rollout or contribution_name(before) not in old.keys() & new.keys()
                     or any(row['role'] not in ('project_lock', 'user_lock') for row in pending['files'])):
        c.fail('recovery.conflict', 'A combined fleet upgrade changes only an existing contribution and its local lock.', 8)
    if rollout:
        name = contribution_name(before)
        desired = new.get(name)
        revision = desired['revision'] if desired else None
        if (changed - {name} or revision != before['contribution'] or revision != result['contribution']
                or any(record and record.get('fleet_controller') != before['controller']
                       for record in (old.get(name), desired))):
            c.fail('recovery.conflict', 'Fleet journal changes another contribution or disagrees with the requested revision.', 8)
        if revision is not None:
            digest(revision)
        fleet.number(result['observed_at'], minimum=1)
        if not isinstance(result['outcomes'], list) or len(result['outcomes']) > MAX_SCOPE_PACKAGES * len(c.ADAPTERS):
            c.fail('recovery.conflict', 'Fleet outcomes exceed the journal bound.', 8)
    elif changed:
        c.fail('recovery.conflict', 'An ordinary fleet apply cannot change profile ownership.', 8)
    digest(result['plan'])
    observed = state_view(pending['after_state'], pending['selected'][0])
    if (after != dict(before, status='applied_verified', result=result) or result['host_load'] != 'not_verified' or
            type(result['changed']) is not bool or any(result[key] != val for key, val in observed.items())):
        c.fail('recovery.conflict', 'Fleet receipt disagrees with the journaled device projection.', 8)


def journal_record(pending, side):
    entry = pending['fleet']
    if side == 'after':
        return entry['after']
    return dict(entry['before'], status='rolled_back', result=None)


def check_journal(home, pending):
    before = pending['fleet']['before']
    current_record = fleet.data(operation_path(home, before['id']))
    if current_record not in (before, journal_record(pending, 'after'), journal_record(pending, 'before')):
        c.fail('recovery.conflict', 'Fleet operation record changed outside its pending journal.', 8)
    return current_record


def restore_journal(home, pending, side):
    current_record = check_journal(home, pending)
    wanted = journal_record(pending, side)
    fleet.put(operation_path(home, wanted['id']), wanted, current_record)
