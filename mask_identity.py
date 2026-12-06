"""Reviewed migration and recovery of registered directory bindings."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import mask_core as c

LOCAL_CONTROLS = ('state.json', 'integration.json', 'integrations.json', 'selection-policy.json')
FLEET_CONTROL = 'fleet/authority.json'
FILES = (*LOCAL_CONTROLS, FLEET_CONTROL)
JOURNAL_VERSION = 3


@dataclass
class RebindTransition:
    after: dict[str, str | None]
    observations: dict[Path, dict]
    known_volumes: dict[Path, str]
    repository: str | None
    fleet_scopes: dict
    repository_boundaries: list


def fleet_transition(text, root, scope, rebound):
    import mask_fleet as fleet

    if text is None:
        return text, {}
    if not isinstance(text, str):
        fleet.invalid('Invalid fleet authority snapshot.')
    try:
        raw = text.encode('utf-8')
    except UnicodeError:
        fleet.invalid('Invalid fleet authority snapshot.')
    if len(raw) > fleet.RECORD_BYTES:
        fleet.invalid('Fleet authority snapshot exceeds its byte limit.')
    policy = fleet.local_authority(fleet.record(raw))
    changes = {}
    if policy.get('revoked'):
        return text, changes
    for alias, grant in policy['scopes'].items():
        if grant['root'] != str(root) or grant['scope'] != scope:
            continue
        previous = grant['root_identity']
        current = rebound(root, previous, 'fleet.scope_changed', scope_alias=alias)
        if previous != current:
            grant['root_identity'] = current
            changes[alias] = dict(before=previous, after=current)
    if not changes:
        return text, changes
    updated = c.text_json(fleet.local_authority(policy))
    if len(updated.encode('utf-8')) > fleet.RECORD_BYTES:
        fleet.invalid('Rebound fleet authority exceeds its byte limit.')
    return updated, changes


def approved_boundary_repository(root, scope, policy):
    import mask_ensure as ensure

    if scope == 'project' and policy is not None:
        boundaries = ensure.repository_boundaries(root, policy)
        if boundaries and ensure.is_worktree_root(root):
            remote = c.git(root, 'remote', 'get-url', 'origin', optional=True)
            if any(boundary['repository'] == remote for boundary in boundaries):
                return remote
    return None


def observe(path, code, message, exit_code, **details):
    try:
        return c.directory_identity(path)
    except (OSError, RuntimeError):
        c.fail(code, message, exit_code, root=str(path), **details)


def transition(before, root, scope, *, version=JOURNAL_VERSION, recorded=None):
    """Derive the only allowed registry/authority transition from validated bytes."""
    import mask_ensure as ensure
    import mask_integration as integration
    import mask_selection as selection
    models = {
        'state.json': c.state(c.parse_json(before['state.json'], 'state')),
        'integration.json': ensure.validate_policy(c.parse_json(before['integration.json'], 'integration')) if before['integration.json'] else None,
        'integrations.json': integration.validate_registration(c.parse_json(before['integrations.json'], 'integration')) if before['integrations.json'] else None,
        'selection-policy.json': selection.parse_policy_text(before['selection-policy.json']) if before['selection-policy.json'] else None,
    }
    state = models['state.json']
    record = c.consumer_records(state).get(str(root))
    if record is None or c.consumer_scope(state, root) != scope:
        c.fail(scope + '.not_registered', 'Rebind requires an existing registration.', 4)
    observations, known_volumes = {}, {}

    def rebound(path, expected, code=scope + '.identity_changed', **details):
        """Check every binding for this path against the same observation."""
        if path not in observations:
            if recorded is None:
                observations[path] = observe(path, code, 'Rebind requires the original canonical directory.', 4, **details)
            else:
                evidence = recorded['observations'].get(str(path))
                c.fields(evidence, ('device', 'inode', 'volume_uuid'), family='recovery')
                observations[path] = c.validate_directory_identity(
                    {key: value for key, value in evidence.items() if key != 'volume_uuid' or value is not None}, 'recovery')
        observed = observations[path]
        if observed['inode'] != expected['inode']:
            c.fail(code, 'Directory inode changed; rebind refuses a replacement.', 4, root=str(path), **details)
        volume = expected.get('volume_uuid')
        if volume is not None:
            known = known_volumes.setdefault(path, observed.get('volume_uuid', volume))
            if volume != known:
                c.fail(code, 'Directory volume UUID conflicts with the recorded binding.', 4, root=str(path), **details)
        if version == 1:
            if volume is not None:
                c.fail('recovery.conflict', 'A legacy rebind journal cannot change durable identities.', 8)
            return {key: observed[key] for key in ('device', 'inode')}
        if volume is not None and 'volume_uuid' not in observed:
            return dict(observed, volume_uuid=volume, device_fallback=True)
        return observed

    original = record['root_identity']
    record['root_identity'] = rebound(root, original)
    after, fleet_changes = dict(before), {}
    if FLEET_CONTROL in before:
        after[FLEET_CONTROL], fleet_changes = fleet_transition(before[FLEET_CONTROL], root, scope, rebound)
    policy = models['integration.json']
    entry = policy['approvals'].get(str(root)) if policy else None
    if entry:
        # Preserve flags, fetch grants and tracked evidence; do not add authority.
        entry['identity'] = rebound(root, entry['identity'], 'integration.drift')
        if 'common_dir' in entry:
            common = Path(entry['common_dir'])
            if ensure.common_directory(root) != common:
                c.fail('integration.drift', 'Approved Git common directory changed.', 4)
            entry['common_identity'] = rebound(common, entry['common_identity'], 'integration.drift')
    repository, boundaries, boundary_changes = None, [], []
    if policy and version == 2:
        # Version 2 reviewed only exact-root approvals, regardless of origin.
        boundaries = [entry for entry in policy.get('repositories', ()) if entry['under'] == str(root)]
    if version == JOURNAL_VERSION:
        repository = (recorded['repository'] if recorded is not None
                      else approved_boundary_repository(root, scope, policy))
        if repository is not None:
            if policy and scope == 'project':
                boundaries = [entry for entry in ensure.repository_boundaries(root, policy) if entry['repository'] == repository]
            if not boundaries:
                c.fail('recovery.conflict', 'The recorded repository has no containing approval.', 8, root=str(root))
    for boundary in boundaries:
        path = Path(boundary['under'])
        previous = boundary['identity']
        boundary['identity'] = current = rebound(path, previous, 'integration.drift')
        if previous != current:
            boundary_changes.append(dict(repository=boundary['repository'], under=str(path), before=previous, after=current))
    ownership = models['integrations.json']
    for installed in ownership['installations'].values() if ownership else ():
        if installed['root'] != str(root):
            continue
        common = Path(installed['common'])
        if installed['mode'] not in c.ADAPTERS and ensure.common_directory(root) != common:
            c.fail('integration.drift', 'Installed Git common directory changed.', 4)
        installed['identity'] = rebound(root, installed['identity'], 'integration.drift')
        installed['common_identity'] = rebound(common, installed['common_identity'], 'integration.drift')
    local = models['selection-policy.json']
    for override in local['overrides'] if local else ():
        if override['root'] == str(root):
            if version == 1 and override['identity'] != original:
                c.fail('selection_policy.invalid', 'Override differs from registered identity.', 4)
            override['identity'] = rebound(root, override['identity'], 'selection_policy.invalid')
    for name, value in models.items():
        if value is not None and value != c.parse_json(before[name]):
            if name == 'state.json':
                value['generation'] += 1
            after[name] = c.text_json(value)
    return RebindTransition(after, observations, known_volumes, repository, fleet_changes, boundary_changes)


def read_controls(home, files=FILES):
    controls = {name: c.read_text(home / name, 'state' if name == 'state.json' else 'integration', missing=name != 'state.json')
                for name in LOCAL_CONTROLS}
    if FLEET_CONTROL in files:
        import mask_fleet as fleet

        raw = fleet.record_bytes(home / FLEET_CONTROL, missing=True)
        try:
            controls[FLEET_CONTROL] = raw.decode('utf-8') if raw is not None else None
        except UnicodeError:
            fleet.invalid('Expected UTF-8 fleet authority.')
    return controls


def check_links(root, record):
    """Rebinding never adopts changed links or follows destination parents."""
    for relative, owned in record['links'].items():
        leaf = root / relative
        c.parents_safe(root, leaf)
        observed = c.kind(leaf)
        if observed not in ('missing', 'symlink'):
            c.fail('target.collision', 'Rebind preserves conflicting content.', 4, path=str(leaf))
        if observed == 'symlink':
            if os.readlink(leaf) != owned['link_text']:
                c.fail('target.drift', 'Owned link changed; rebind refuses it.', 4, path=str(leaf))


def validate_live_observations(candidate):
    for path, reviewed in candidate.observations.items():
        live = observe(path, 'recovery.conflict', 'The reviewed canonical directory is unavailable.', 8)
        reviewed_uuid, live_uuid = reviewed.get('volume_uuid'), live.get('volume_uuid')
        # A returning UUID must already be known. Replay still writes the exact reviewed snapshots.
        volume_matches = live_uuid == reviewed_uuid or (
            reviewed_uuid is None and live_uuid == candidate.known_volumes.get(path))
        if not volume_matches or any(live[key] != reviewed[key] for key in ('device', 'inode')):
            c.fail('recovery.conflict', 'Directory evidence differs from the reviewed rebind.', 8, root=str(path))


def validate_pending(pending, home):
    c.fields(pending, ('schema_version', 'operation', 'root', 'scope', 'before', 'after'),
             ('observations', 'repository'), 'recovery', versions=(1, 2, JOURNAL_VERSION))
    if (pending['operation'] != 'directory.rebind' or pending['scope'] not in ('project', 'user')
            or not isinstance(pending['root'], str)):
        c.fail('recovery.conflict', 'Invalid directory rebind intent.', 8)
    root = Path(pending['root'])
    if not root.is_absolute() or str(root) != pending['root']:
        c.fail('recovery.conflict', 'Noncanonical rebind root.', 8)
    version = pending['schema_version']
    legacy = version == 1
    for side in ('before', 'after'):
        c.fields(pending[side], LOCAL_CONTROLS if legacy else FILES,
                 (FLEET_CONTROL,) if legacy else (), family='recovery', versions=())
    if (pending['before'].keys() != pending['after'].keys()
            or (not legacy and not isinstance(pending.get('observations'), dict))
            or (legacy and 'observations' in pending)
            or ('repository' in pending) != (version == JOURNAL_VERSION)):
        c.fail('recovery.conflict', 'Inconsistent rebind journal controls or observations.', 8)
    before, scope = pending['before'], pending['scope']
    try:
        candidate = transition(before, root, scope, version=version, recorded=None if legacy else pending)
    except c.MaskError as error:
        if legacy or error.exit_code == 8:
            raise
        c.fail('recovery.conflict', str(error), 8, **error.details)
    if (candidate.after != pending['after']
            or not legacy and pending['observations'] != public_observations(candidate.observations)):
        c.fail('recovery.conflict', 'Directory rebind changes unrelated controls.', 8)
    if not legacy:
        validate_live_observations(candidate)
    if version == JOURNAL_VERSION and candidate.repository_boundaries:
        text = before['integration.json']
        policy = c.parse_json(text, 'integration') if text else None
        if approved_boundary_repository(root, scope, policy) != candidate.repository:
            c.fail('recovery.conflict', 'The reviewed repository approval no longer matches the checkout origin.', 8, root=str(root))
    record = c.consumer_records(c.state(c.parse_json(pending['before']['state.json'])))[str(root)]
    check_links(root, record)
    # Older journals contain only the registration and integration controls.
    controls = read_controls(home, pending['before'])
    for name, actual in controls.items():
        if actual not in (pending['before'][name], pending['after'][name]):
            c.fail('recovery.conflict', 'Rebind control changed after preparation.', 8, file=name)
    return controls


def restore(pending, home, side):
    import mask_fs as fs
    controls = validate_pending(pending, home)
    for name in FILES:
        if name not in controls or pending['before'][name] == pending['after'][name]:
            continue
        c.atomic_text(home / name, pending[side][name], controls[name])
        fs.checkpoint('rebind-control')
        controls = validate_pending(pending, home)
    if controls != pending[side]:
        c.fail('recovery.conflict', 'Rebind controls differ from the selected recovery state.', 8)
    fs.clear_pending(home, pending)


def public_observations(observations):
    return {str(path): {**identity, 'volume_uuid': identity.get('volume_uuid')}
            for path, identity in observations.items()}


def rebind(args, output, home):
    import mask_consent as consent
    import mask_fs as fs
    import mask_present as present
    if c.kind(home / 'pending.json') != 'missing':
        c.fail('recovery.required', 'Recover the pending operation before rebinding.', 8)
    before = read_controls(home)
    state = c.state(c.parse_json(before['state.json'], 'state'))
    # consumer() normally rejects identity drift; selection alone is needed here.
    scope = 'user' if getattr(args, 'user', False) else 'project'
    if scope == 'user':
        record = state.get('user')
        if not record:
            c.fail('user.not_registered', 'Personal scope is not registered.', 4)
        root = Path(record['root'])
    else:
        root = c.project_root(getattr(args, 'project', None), registered=state['projects'])
    candidate = transition(before, root, scope)
    after = candidate.after
    record = c.consumer_records(state)[str(root)]
    check_links(root, record)
    observed = public_observations(candidate.observations)
    pending = dict(schema_version=JOURNAL_VERSION, operation='directory.rebind', root=str(root), scope=scope,
                   before=before, after=after, observations=observed, repository=candidate.repository)
    plan_hash = c.digest(pending)
    updated = c.consumer_records(c.state(c.parse_json(after['state.json'], 'state')))[str(root)]['root_identity']
    output['data'] = dict(root=str(root), scope=scope, rebind=dict(before=record['root_identity'], after=updated),
                          observations=observed, plan_hash=plan_hash,
                          files=[name for name in FILES if before[name] != after[name]])
    if candidate.fleet_scopes:
        output['data']['fleet_scopes'] = candidate.fleet_scopes
    if candidate.repository_boundaries:
        output['data']['repository_boundaries'] = candidate.repository_boundaries
    output['would_change'] = before != after
    output['actions'] = [dict(kind='directory.rebind', path=str(root), status='planned')] if before != after else []
    if getattr(args, 'expect_plan_hash', plan_hash) != plan_hash:
        c.fail('plan.stale', 'Rebind inputs changed; preview again.', 4)
    if output['dry_run'] or before == after:
        return
    if not getattr(args, 'expect_plan_hash', None):
        if not consent.interactive(args):
            c.fail('confirmation.required', 'Preview mask register --rebind --dry-run --json, then use --approve-plan HASH.', 4)
        proposal = dict(question='Rebind this unchanged directory and its existing approvals?')
        detail = f"Directory: {present.clean(root)}\n"
        for path, evidence in observed.items():
            uuid = evidence['volume_uuid'] or 'unavailable (device and inode only)'
            detail += f"{present.clean(path)}: volume UUID {uuid}, device {evidence['device']}, inode {evidence['inode']}\n"
        if candidate.fleet_scopes:
            detail += f"{FLEET_CONTROL} scopes: {', '.join(sorted(candidate.fleet_scopes))}\n"
        for line in present.rebind_repository_boundaries(output['data']):
            detail += line + '\n'
        if not consent.ask(proposal, detail):
            c.fail('confirmation.declined', 'Rebind declined; controls were preserved.', 4)
    with c.writer_lock(home):
        if c.kind(home / 'pending.json') != 'missing':
            c.fail('recovery.required', 'Recover the pending operation first.', 8)
        if read_controls(home) != before:
            c.fail('plan.stale', 'Rebind changed during review; nothing applied.', 4)
        if transition(before, root, scope) != candidate:
            c.fail('plan.stale', 'Rebind changed during review; nothing applied.', 4)
        check_links(root, record)
        c.atomic_text(home / 'pending.json', c.text_json(pending), None)
        fs.checkpoint('rebind-intent')
        try:
            restore(pending, home, 'after')
        except (Exception, KeyboardInterrupt):
            output.update(changed=True, transaction='partial')
            c.fail('recovery.required', 'Rebind was interrupted; inspect mask recover.', 8)
    output.update(changed=True, transaction='committed')


def recover(home, output, mode):
    pending = c.read_json(home / 'pending.json', 'recovery')
    validate_pending(pending, home)
    output['data'] = dict(pending=pending, recovery_mode=mode)
    if mode == 'inspect' or output['dry_run']:
        return
    restore(pending, home, 'after' if mode == 'complete' else 'before')
    output.update(changed=True, would_change=True, transaction='committed' if mode == 'complete' else 'rolled_back')
