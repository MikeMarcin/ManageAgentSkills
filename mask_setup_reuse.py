"""Rerun setup the user already approved on this device, in opted-in linked worktrees (RFC-MASK-0030).

A record says that one action of one exact package was explicitly approved here. A
grant in ``integration.json`` lets linked worktrees of one source checkout rely on
such records. Neither is enough alone, and only the ``worktree-setup`` event asks.
"""
from __future__ import annotations

from pathlib import Path

import mask_consent as consent
import mask_core as c
from mask_provenance import regular_bytes
import mask_resolve as resolve
import mask_role_reuse as roles
import mask_store as store
import mask_workflow as workflow

DIRECTORY = 'approved-setup'
MAX_BYTES = 2 * 1024 * 1024
GRANTED_BY = 'reused-approval'
EXPLICIT = ('prompt', 'allow-setup', 'repair', 'approve-plan')
# Consumer facts (inputs, root, scope, targets, interpreter) are deliberately absent: a record vouches for code.
IDENTITY = ('coordinate', 'package_sha256', 'action', 'entrypoint', 'parameters', 'timeout_seconds')
TERMS = ('Linked worktrees of this repository will run these setup actions for any package version already approved on this device, '
         'with that worktree\'s own inputs and without another review. Setup code runs with your user permissions and is not sandboxed.')


def validate_grants(values):
    if not isinstance(values, dict):
        c.fail('integration.invalid', 'Reusable setup grants must be a map.')
    for coordinate, actions in values.items():
        if (not isinstance(actions, list) or not 1 <= len(actions) <= workflow.LIMITS['setup'] or any(not isinstance(name, str) for name in actions)
                or actions != sorted(set(actions)) or any(not consent.GRANT_RE.fullmatch(f'{coordinate}:{name}') for name in actions)):
            c.fail('integration.invalid', 'Invalid reusable setup grant.')


# --- records -----------------------------------------------------------------

def record_key(row):
    return c.digest({key: row[key] for key in IDENTITY})


def location(home, key):
    return home / DIRECTORY / (key[7:] + '.json')


def load(path, key):
    value = c.parse_json(regular_bytes(path, MAX_BYTES), 'setup')
    c.fields(value, ('schema_version', *IDENTITY, 'payload_digest', 'approved_root'), family='setup')
    if (record_key(value) != key or not all(roles.digest_key(value[name]) for name in ('package_sha256', 'payload_digest'))
            or not consent.GRANT_RE.fullmatch(f"{value['coordinate']}:{value['action']}")
            or type(value['timeout_seconds']) is not int or not isinstance(value['parameters'], dict) or not isinstance(value['entrypoint'], str)
            or not isinstance(value['approved_root'], str) or not Path(value['approved_root']).is_absolute()):
        c.fail('setup.record_invalid', 'An approved setup record failed its content check.', 4, path=str(path))
    return value


def entry(row, payload_digest, root):
    return dict({key: row[key] for key in IDENTITY}, schema_version=1, payload_digest=payload_digest, approved_root=str(root))


def recorded(home, row):
    path = location(home, record_key(row))
    c.parents_safe(Path(path.anchor), path)
    return None if c.kind(path) == 'missing' else load(path, record_key(row))


def is_recorded(home, row):
    try:
        return recorded(home, row) is not None
    except (c.MaskError, OSError):
        return False


def save(home, entries):
    """Called under the writer lock. A damaged record gives no authority, so a fresh approval replaces it."""
    for value in entries:
        if is_recorded(home, value):
            continue
        path = location(home, record_key(value))
        c.parents_safe(Path(path.anchor), path)
        if c.kind(path) == 'file':
            path.unlink()
        c.atomic_text(path, c.text_json(value), None)


def remember(home, planned, rows, output):
    """Record explicitly approved setup after complete publication. Failure never undoes the setup."""
    if any(row['state'] != 'published' or row['granted_by'] not in EXPLICIT for row in rows):
        return
    root, skill = rows[0]['root'], rows[0]['skill']
    package = roles.package(c.consumer_records(planned['intent']['after_state'])[root], skill)
    if package is None:
        return  # A development link has no fixed bytes to remember.
    try:
        save(home, [entry(row, package['payload_digest'], root) for row in rows])
    except (c.MaskError, OSError) as error:
        output['warnings'].append(dict(code='setup.approval_not_recorded', root=root, coordinate=rows[0]['coordinate'],
                                       message=f"Setup succeeded, but its approval could not be saved for linked worktrees: {error}"))


def records(home):
    """Every remembered approval, including entries that can no longer be trusted."""
    base, result = home / DIRECTORY, []
    if c.kind(base) != 'directory':
        return result
    for path in sorted(base.glob('*.json')):
        try:
            value = load(path, 'sha256:' + path.stem)
            result.append(dict({key: item for key, item in value.items() if key != 'schema_version'}, record='sha256:' + path.stem, state='available'))
        except (c.MaskError, OSError) as error:
            result.append(dict(path=str(path), state='unavailable', message=str(error)))
    return result


# --- grants ------------------------------------------------------------------

def observe(root, requested, state, home):
    """The setup actions the source checkout's exact locked packages declare for its generated roles."""
    import mask_setup as setup
    from mask_ensure import workspace_observation
    record, before = roles.source(root, state, home)
    result = {}
    for coordinate in roles.coordinates(record, requested):
        skill = coordinate.split('/')[1]
        package = roles.package(record, skill)
        if package is None:
            c.fail('integration.reuse_unavailable', 'Setup reuse needs an exact locked package, not a development link.', 4, skill=skill)
        store.verify(home, package)
        package_root = store.location(home, package['payload_digest'], skill)[1]
        contract = workflow.descriptor(workflow.PackageView(root=package_root), skill, 'project')
        agents = {link['target'] for link in record['links'].values() if link['skill'] == skill}
        wanted = {}
        for (agent, name), role in sorted((contract or dict(roles={}))['roles'].items()):
            if agent in agents and 'setup' in role:
                wanted.setdefault(role['setup'], []).append(f'{agent}/{name}')
        if not wanted:
            c.fail('integration.reuse_unavailable', 'The skill declares no setup for roles used by this checkout.', 4, skill=skill)
        package_sha256 = setup.snapshot(package_root)
        actions = []
        for action_id, names in sorted(wanted.items()):
            action = contract['setup'][action_id]
            row = dict(coordinate=coordinate, package_sha256=package_sha256, action=action_id, entrypoint=action['entrypoint'],
                       parameters=action['parameters'], timeout_seconds=action['timeout_seconds'])
            actions.append(dict(row, path=str(package_root / action['entrypoint']), native_roles=names, record=record_key(row)))
        result[coordinate] = dict(package=package, package_sha256=package_sha256, actions=actions)
    if workspace_observation(root) != before:
        c.fail('plan.stale', 'Source checkout changed while observing setup.', 4, root=str(root))
    return result


def approvals(root, observed):
    return [entry(action, value['package']['payload_digest'], root) for value in observed.values() for action in value['actions']]


def listed(root, policy):
    return [dict(source_root=donor, common_dir=grant['common_dir'], coordinate=coordinate, actions=actions)
            for donor, grant in roles.donors(root, policy, 'reusable_setup')
            for coordinate, actions in sorted(grant['reusable_setup'].items())]


# --- worktree event ----------------------------------------------------------

def decide(planned, home, root, rows):
    """Per incomplete generated skill, either the approval that covers all of its setup or one reason it cannot be reused."""
    from mask_ensure import authorized, common_directory, policy
    key = str(root)
    report = next((item for item in planned.get('workflow_readiness', []) if item['root'] == key), dict(skills=[]))
    skills = [skill for skill in report['skills'] if not skill['complete']
              and any(role['producer'] == 'setup' and role['state'] not in ('ok', 'not_applicable') for role in skill['roles'])]
    if not skills:
        return {}, []
    grants = policy(home)
    record = planned['intent']['after_state']['projects'].get(key, {})
    git_dir = c.git(root, 'rev-parse', '--absolute-git-dir', optional=True)
    linked = git_dir is not None and Path(git_dir).resolve() != common_directory(root)
    sources = [(donor, grant['reusable_setup']) for donor, grant in roles.donors(root, grants, 'reusable_setup')
               if donor != key] if linked and authorized(root, grants) else []
    allowed, refused = {}, []
    for skill in skills:
        reason, message, details = evaluate(home, root, record, skill, [row for row in rows if row['root'] == key and row['skill'] == skill['skill']], linked, sources)
        if reason is None:
            allowed[skill['skill']] = details
        else:
            refused.append(dict(root=key, coordinate=skill['package']['coordinate'], reason=reason, message=message, **details))
    return allowed, refused


def evaluate(home, root, record, skill, rows, linked, sources):
    name, coordinate = skill['skill'], skill['package']['coordinate']
    if roles.package(record, name) is None:
        return 'development_link', 'A development link has no fixed package version to match.', {}
    if not linked:
        return 'not_linked_worktree', 'Approved setup is reused only in linked worktrees.', {}
    granting = [(donor, grant[coordinate]) for donor, grant in sources if coordinate in grant]
    if not granting:
        return 'not_granted', 'No other checkout of this repository allows its linked worktrees to reuse this skill\'s approved setup.', {}
    invalid = [row['path'] for row in skill['inputs'] if row['state'] in ('missing', 'invalid')]
    if invalid:
        return 'inputs_unavailable', 'Declared inputs are missing or invalid.', dict(paths=invalid)
    # An unchanged file MASK published may be regenerated. Everything else at a destination is preserved.
    owned = record.get('native_roles', {})
    occupied = [role['path'] for role in skill['roles'] if role['state'] in ('modified', 'collision')
                or role['state'] == 'setup_required' and role.get('observed_sha256')
                and owned.get(role['path'], {}).get('sha256') != role['observed_sha256']]
    lock = workflow.lock_relative(name)
    if c.kind(root / lock) not in ('missing', 'file'):
        occupied.append(lock)
    if occupied:
        return 'role_conflict', 'A role file was edited, is not managed by MASK or conflicts with another producer.', dict(paths=occupied)
    if not rows or any(row['state'] == 'blocked' for row in rows):
        return 'setup_unavailable', 'The package setup cannot run in this checkout.', {}
    needed = sorted(row['action'] for row in rows)
    donor = next((donor for donor, actions in granting if set(needed) <= set(actions)), None)
    if donor is None:
        return 'action_not_granted', 'The grant does not cover every setup action this package version needs.', dict(actions=needed, source_roots=[item[0] for item in granting])
    used = []
    for row in rows:
        facts = dict(source_root=donor, action=row['action'], package_sha256=row['package_sha256'])
        try:
            approval = recorded(home, row)
        except (c.MaskError, OSError):
            return 'record_invalid', 'The saved approval for this package version is damaged. Review its setup again.', facts
        if approval is None:
            return 'not_approved', 'This exact package version\'s setup was never approved on this device.', facts
        used.append(dict(facts, record=record_key(row), approved_root=approval['approved_root']))
    return None, None, used


def apply(output, rows, allowed, refused):
    """Settle the covered rows before ordinary event authority marks everything else as not run."""
    from mask_setup import disclosure
    for row in rows:
        used = next((item for item in allowed.get(row['skill'], []) if item['action'] == row['action']), None)
        if used is None:
            continue
        row.update(state='would_run' if output['dry_run'] else 'granted', granted_by=GRANTED_BY, reused_approval=used)
        output['data'].setdefault('reused_setup', []).append(dict(used, root=row['root'], coordinate=row['coordinate']))
        if output['dry_run']:
            output['actions'].append(disclosure(row))
            output['would_change'] = True
    if refused:
        output['data']['setup_reuse_refusals'] = refused


def recheck(home, planned, rows, *, ran):
    """Immediately before launch, the grant, record, destinations and frozen setup must all still hold."""
    import mask_setup as setup
    setup.recheck(planned, rows, ran=ran)
    allowed, _ = decide(planned, home, Path(rows[0]['root']), rows)
    if allowed.get(rows[0]['skill']) != [row['reused_approval'] for row in rows]:
        setup.stale(rows, ran, 'the reusable approval, its record or a role destination changed')
