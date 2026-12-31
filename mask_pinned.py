"""Pinned model and orchestration seams for the ordinary MASK engine."""
from __future__ import annotations

import copy
from pathlib import Path

import mask_core as c
import mask_resolve as r
import mask_adapters as adapters


def is_pinned(record):
    return isinstance(record, dict) and record.get('mode') in ('pinned', 'dev-link')


def validate_record(record):
    c.fields(record, ('root', 'root_identity', 'last_manifest', 'last_manifest_digest', 'last_source_revision', 'links', 'mode', 'last_lock'), ('dev_links', 'native_roles', 'discovery_manifests', 'profiles'), family='state')
    if record['last_source_revision'] is not None:
        c.fail('state.invalid', 'Pinned records require exact lock identities, not a shared revision.')
    declaration = r.selection(record['last_manifest'])
    resolved = r.lock(record['last_lock'], declaration)
    if record['last_manifest_digest'] != r.selection_digest(declaration):
        c.fail('state.invalid', 'Pinned cached selection digest differs.')
    rows = {r.coordinate(row): row for row in resolved['packages']}
    devs = record.get('dev_links', {})
    if not isinstance(devs, dict) or bool(devs) != (record['mode'] == 'dev-link'):
        c.fail('state.invalid', 'Development mode requires explicit selected authoring overrides.')
    for key, value in devs.items():
        validate_dev(value)
        if key not in rows or key != value['source'] + '/' + value['id']:
            c.fail('state.invalid', 'Development override is outside the cached selection.')
    layers = [rows]
    if 'profiles' in record:
        from mask_profiles import subscriptions
        for receipt in subscriptions(record['profiles']).values():
            layers.append({r.coordinate(row): row for row in receipt['lock']['packages']})
    if not isinstance(record['links'], dict):
        c.fail('state.invalid', 'Invalid pinned ownership map.')
    for link in record['links'].values():
        c.fields(link, ('skill', 'target', 'link_text', 'resolution'), ('dev',), family='state')
        row = link['resolution']
        if not isinstance(row, dict) or 'source' not in row or 'id' not in row:
            c.fail('state.invalid', 'Pinned link resolution needs a source and ID.')
        c.skill_id(row['source'])
        c.skill_id(row['id'])
        if not any(layer.get(r.coordinate(row)) == row for layer in layers) or link['skill'] != row['id']:
            c.fail('state.invalid', 'Pinned link resolution differs from its cached lock.')
        if link.get('dev') != devs.get(r.coordinate(row)):
            c.fail('state.invalid', 'Development link differs from its scope override.')
    return declaration


def target(link, config, home):
    """The directory an owned link names: a store payload, or the approved authoring package of an explicit dev link."""
    import mask_store as store
    if 'dev' in link:
        validate_dev(link['dev'], config)
        return Path(link['dev']['root']) / link['dev']['path']
    if 'resolution' in link:
        return store.location(home, link['resolution']['payload_digest'], link['skill'])[1]
    c.fail('state.invalid', 'A link record names neither a store payload nor a development checkout.', skill=link['skill'])


def simple_targets(declaration):
    """Display the requested supported agent union; compatibility is evaluated separately."""
    declaration = r.selection(declaration)
    requested = set()
    for binding in declaration['skills']:
        agents = binding.get('agents', declaration['default_agents'])
        requested.update(c.ADAPTERS if agents == 'all' else agents)
    return sorted(requested)


def metadata_supported(home, row, payload=None, *, config=None, verified=None):
    """Read verified passive metadata; absence and publisher assertions remain distinct."""
    import mask_store as store
    from mask_provenance import regular_bytes
    if verified is not None:
        verified[r.coordinate(row)] = False
    if payload is not None:
        store.checked_payload(payload, row)
        if c.kind(store.location(home, row['payload_digest'], row['id'])[0]) != 'missing':
            store.verify(home, row)
            if verified is not None:
                verified[r.coordinate(row)] = True
        raw = next((item.data for item in payload.files if item.path == 'mask-skill.json'), None)
    else:
        artifact, target = store.location(home, row['payload_digest'], row['id'])
        if c.kind(artifact) != 'missing':
            store.verify(home, row)
            if verified is not None:
                verified[r.coordinate(row)] = True
            raw = regular_bytes(target / 'mask-skill.json', r.METADATA_BYTES) if c.kind(target / 'mask-skill.json') != 'missing' else None
        elif row['metadata_digest'] == c.digest(b'null'):
            raw = None
        elif config is not None:
            import mask_sources as sources
            entry = sources.selected(config, row['source'])
            payload = r.verify_resolution(home, row['source'], entry, row)
            raw = next((item.data for item in payload.files if item.path == 'mask-skill.json'), None)
        else:
            c.fail('metadata.unavailable', 'Applicable metadata requires a verified artifact or exact cached payload.', 4)
    value = r.metadata(raw)
    if c.digest(r.canonical(value, 'metadata')) != row['metadata_digest']:
        c.fail('lock.digest_mismatch', 'Verified metadata differs from its locked digest.', 4)
    return value


def effective_selection(home, declaration, resolved, config, *, root, scope, payload_views=None, policy_value=None, devs=None, profiles=None, physical_identity=None):
    import mask_selection as selection
    from mask_profiles import layers
    policy_value = selection.read_policy(home)[0] if policy_value is None else selection.policy(policy_value)
    facts = selection.device()
    contributions = layers(declaration, resolved, profiles or {})
    metadata, verified = {}, {}
    for contribution in contributions:
        applicable = set(selection.applicable_coordinates(contribution['declaration'], facts))
        for row in contribution['lock']['packages']:
            key, exact = r.coordinate(row), r.payload_key(row)
            if key not in applicable or exact in metadata:
                continue
            if contribution['origin'] == 'local' and (devs or {}).get(key) is not None:
                _, payload = observe_dev(devs[key], config, with_payload=True)
                raw = next((item.data for item in payload.files if item.path == 'mask-skill.json'), None)
                metadata[exact] = r.metadata(raw)
                verified[key] = True
            else:
                metadata[exact] = metadata_supported(home, row, (payload_views or {}).get(exact), config=config, verified=verified)
    evaluated = selection.evaluate(contributions, metadata, facts=facts, enabled_agents=policy_value['enabled_agents'], scope=scope,
                                   root=str(root), identity=physical_identity if physical_identity is not None else c.directory_identity(root),
                                   overrides=policy_value['overrides'])
    for outcome in evaluated['outcomes']:
        outcome['target_verified'] = verified.get(outcome['coordinate'], False)
    return evaluated


def expected_links(home, declaration, resolved, config, payload_views=None, *, root=None, scope='project', policy_value=None, devs=None, outcomes=None, profiles=None, physical_identity=None):
    import mask_store as store
    import mask_fs as fs
    r.approved(declaration, config)
    for receipt in (profiles or {}).values():
        r.approved(receipt['declaration'], config)
    evaluated = effective_selection(home, declaration, resolved, config, root=root or home, scope=scope,
                                    payload_views=payload_views, policy_value=policy_value, devs=devs, profiles=profiles,
                                    physical_identity=physical_identity)
    if outcomes is not None:
        outcomes.extend(evaluated['outcomes'])
    import mask_selection as selection
    selection.require_compatible(evaluated)
    expected = {}
    for deployment in evaluated['deployable']:
        row, agent = deployment['resolution'], deployment['agent']
        relative = adapters.relative(agent, scope, row['id'])
        if relative in expected and expected[relative]['resolution'] != row:
            c.fail('target.collision', 'Different coordinates share one agent invocation path.', 4, path=relative)
        expected[relative] = dict(skill=row['id'], target=agent, resolution=row,
                                 link_text=fs.creation_link_text(store.location(home, row['payload_digest'], row['id'])[1]))
    return expected


def file_path(entry, home):
    role, root = entry['role'], Path(entry['root'])
    if role == 'selection_policy' and root == home:
        return home / 'selection-policy.json'
    if role == 'project_declaration':
        return root / '.mask.json'
    if role == 'project_lock':
        return root / '.mask.lock.json'
    if role == 'user_declaration':
        return home / 'user.json'
    if role == 'user_lock':
        return home / 'user.lock.json'
    c.fail('recovery.conflict', 'Unknown typed consumer file role.', 8)


def verify_artifacts(state, selected, home):
    seen = set()
    for root, record in c.consumer_records(state).items():
        if root in selected:
            verify_record(record, home, seen)


def verify_record(record, home, seen):
    """Share successful immutable checks across roots, keeping failures local."""
    import mask_store as store
    if not is_pinned(record):
        return
    for link in record['links'].values():
        if 'dev' in link:
            observe_dev(link['dev'], c.config(c.read_json(home / 'config.json')))
            continue
        row = link['resolution']
        key = (row['payload_digest'], row['id'], row['metadata_digest'], row.get('provenance_digest'))
        if key not in seen:
            store.verify(home, row)
            seen.add(key)


def validate_files(pending, home):
    seen = set()
    for entry in pending.get('files', []):
        c.fields(entry, ('root', 'role', 'before', 'after'), family='recovery')
        if entry['role'] == 'selection_policy':
            change = pending.get('selection_change', {})
            if entry != dict(root=str(home), role='selection_policy', before=change.get('policy_before'), after=change.get('policy_after')):
                c.fail('recovery.conflict', 'Selection policy role differs from its explicit transition.', 8)
            continue
        key = (entry['root'], entry['role'])
        if key in seen or entry['root'] not in pending['selected']:
            c.fail('recovery.conflict', 'Duplicate or unselected typed file.', 8)
        seen.add(key)
        state = pending['before_state'] if entry['root'] in c.consumer_records(pending['before_state']) else pending['after_state']
        scope = c.consumer_scope(state, entry['root'])
        if entry['role'] not in (scope + '_declaration', scope + '_lock'):
            c.fail('recovery.conflict', 'Typed role does not match consumer scope.', 8)
        file_path(entry, home)
        for side in ('before', 'after'):
            text = entry[side]
            record = c.consumer_records(pending[side + '_state']).get(entry['root'])
            if side == 'before':
                observed = next(item for item in pending['pinned']['workspaces'] if item['root'] == entry['root'])
                field = 'lock' if entry['role'].endswith('_lock') else 'manifest'
                if text != observed.get(field):
                    c.fail('recovery.conflict', 'Typed before bytes differ from the live workspace observation.', 8)
            if text is None:
                if side == 'after' and record is not None:
                    c.fail('recovery.conflict', 'Active consumer cannot lose a required control.', 8)
                continue
            if not isinstance(text, str):
                c.fail('recovery.conflict', 'Typed control needs exact UTF-8 text or absence.', 8)
            value = r.parse(text, 'lock' if entry['role'].endswith('_lock') else 'manifest')
            parsed = r.lock(value) if entry['role'].endswith('_lock') else c.selection_manifest(value)
            if side == 'before' and entry['role'].endswith('_lock'):
                declaration = c.selection_manifest(r.parse(observed['manifest'], 'manifest'))
                validate_live_lock(parsed, declaration, pending, entry['root'])
            if side == 'after' and record is not None:
                expected = record.get('last_lock') if entry['role'].endswith('_lock') else record['last_manifest']
                if parsed != expected:
                    c.fail('recovery.conflict', 'Typed control bytes disagree with recorded state.', 8)
    for observed in pending['pinned']['workspaces']:
        root = observed['root']
        record = c.consumer_records(pending['after_state']).get(root)
        if not is_pinned(record):
            continue
        if pending['operation'] == 'ensure.deactivate' and observed['manifest'] is None:
            old = c.consumer_records(pending['before_state']).get(root)
            if record['links'] or not is_pinned(old) or any(record[name] != old[name] for name in ('last_manifest', 'last_lock')):
                c.fail('recovery.conflict', 'Inactive pinned ownership must retain its cached controls without active links.', 8)
            continue
        scope = c.consumer_scope(pending['after_state'], root)
        for role, field, expected in (('declaration', 'manifest', record['last_manifest']), ('lock', 'lock', record['last_lock'])):
            transition = next((entry for entry in pending['files'] if entry['root'] == root and entry['role'] == scope + '_' + role), None)
            text = transition['after'] if transition is not None else observed.get(field)
            if not isinstance(text, str):
                c.fail('recovery.conflict', 'Pinned after state requires complete declaration and lock controls.', 8)
            value = r.parse(text, field)
            actual = r.lock(value, record['last_manifest']) if role == 'lock' else c.selection_manifest(value)
            if actual != expected:
                c.fail('recovery.conflict', 'Effective after controls disagree with pinned ownership state.', 8)


def observe(roots, state, home, *, user_root=None, blockers=None):
    import mask_ensure as readiness
    observations = []
    for root in roots:
        try:
            scope = 'user' if root == user_root else c.consumer_scope(state, root)
            record = c.consumer_records(state).get(str(root))
            observed = readiness.workspace_observation(root, scope=scope, home=home)
            if record:
                binding = record['root_identity']
                if not c.identity_matches(binding, observed['identity']):
                    c.fail(scope + '.identity_changed', 'Registered directory identity changed.', 4, root=str(root))
                observed['identity'] = binding
            observations.append(observed)
        except c.MaskError as error:
            if blockers is None:
                raise
            detail = error.as_dict()
            if not any(item['code'] == detail['code'] and item['details'].get('root') == str(root) for item in blockers):
                blockers.append(detail)
    return observations


def unrelated_upgrade_head(pending, root, expected, actual):
    """A forward, control-free commit cannot alter an immutable link/lock upgrade.

    Setup, development, branch retirement and Git-writing operations retain their
    original guards. Setup after an upgrade takes a fresh input snapshot.
    """
    import re
    if pending['operation'] != 'upgrade' or any(pending.get(key) for key in
            ('setup', 'git', 'launcher', 'controls', 'development', 'selection_change', 'native_roles', 'retired_files')):
        return False
    old, new = expected['head'], actual['head']
    if old == new or any(not isinstance(oid, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', oid) for oid in (old, new)):
        return False
    # Do not relax observation of the running program's own checkout.
    if any(entry.get('program_root') == str(root) for entry in pending['before_state'].get('launchers', {}).values()):
        return False
    if c.git_frozen(root, 'merge-base', '--is-ancestor', old, new, optional=True) is None:
        return False
    # Protect workflow inputs and the exact managed destinations, not unrelated
    # user-authored skills elsewhere in the same agent discovery directory.
    paths = {'.mask.json', '.mask.lock.json', '.mask', 'AGENTS.md', 'GEMINI.md',
             '.codex/config.toml', '.claude/settings.json', '.claude/settings.local.json',
             '.agents/hooks.json', '.agents/skills.json'}
    for side in ('before_state', 'after_state'):
        record = c.consumer_records(pending[side]).get(str(root), {})
        paths.update(record.get('links', {}))
        paths.update(record.get('native_roles', {}))
        paths.update(record.get('discovery_manifests', {}))
    # Walk the range, not just endpoints: reverted relevant changes still refuse.
    changed = c.git_frozen(root, 'log', '--format=%H', '--full-history', old + '..' + new,
                           '--', *(':(literal)' + path for path in sorted(paths)))
    return not changed


def align_withdrawn_registration(pending, side, expected, actual):
    """Rolling back a first registration only removes MASK's own new links and manifests.

    The branch, index, declaration and lock decide what to create, so none of them
    can change what this rollback removes. A worktree whose branch switched during
    registration would otherwise block every later operation on the machine.
    Completion, existing registrations and every other effect keep their guards, and
    each link or manifest must still hold the exact bytes MASK wrote.
    """
    fields = ('head', 'index', 'manifest', 'lock')
    if side != 'before' or expected.get('scope', 'project') != 'project' or all(
            actual.get(field) == expected.get(field) for field in fields):
        return
    root = expected['root']
    if root in c.consumer_records(pending['before_state']) or pending.get('controls', {}).get('reused_roles') or any(
            pending.get(key) for key in ('manifests', 'files', 'setup', 'git', 'launcher', 'development',
                                         'selection_change', 'native_roles', 'retired_files', 'fleet')):
        return
    created = [entry for entry in pending['links'] + pending.get('discovery_manifests', []) if entry['root'] == root]
    if any(entry['before'] is not None for entry in created):
        return
    # The new branch may track one of these paths. Removing it would edit the user's files.
    if created and c.git_frozen(Path(root), 'ls-files', '--', *(':(literal)' + entry['relative'] for entry in created)):
        return
    for field in fields:
        if field in expected:
            actual[field] = expected[field]
        else:
            actual.pop(field, None)


def check_observations(pending, home, *, affected=None, side='after'):
    """Check all roots at transaction boundaries and the affected root just before each write."""
    import mask_ensure as readiness
    from mask_setup import frozen_publication, check_frozen_inputs
    frozen = frozen_publication(pending)
    if frozen:
        check_frozen_inputs(pending)
    observations = pending['pinned']['workspaces']
    if 'home_identity' in pending['pinned'] and c.identity(home) != pending['pinned']['home_identity']:
        c.fail('recovery.conflict', 'Pinned machine home identity changed.', 8)
    policy_before = pending['pinned'].get('selection_policy_text')
    import mask_selection as selection
    try:
        current_policy = selection.read_policy(home)[1]
    except c.MaskError as error:
        c.fail('recovery.conflict', 'Local selection policy is no longer readable.', 8, cause=error.as_dict())
    if current_policy not in (policy_before, pending.get('selection_change', {}).get('policy_after', policy_before)):
        c.fail('recovery.conflict', 'Local selection policy changed.', 8)
    config_after = pending['pinned']['config_text']
    if c.read_text(home / 'config.json', missing=True) not in (pending['pinned']['config_text'], config_after) or c.read_text(home / 'integration.json', missing=True) not in (pending['pinned']['policy_text'], pending.get('controls', {}).get('policy_after', pending['pinned']['policy_text'])):
        c.fail('recovery.conflict', 'Pinned configuration or authority changed.', 8)
    for expected in observations:
        if affected is not None and expected['root'] != affected:
            continue
        root = Path(expected['root'])
        if not root.is_dir() or root.resolve() != root:
            c.fail('recovery.conflict', 'Pinned consumer root changed.', 8)
        actual = readiness.workspace_observation(root, scope=expected.get('scope', 'project'), home=home)
        readiness.align_workspace_identities(expected, actual)
        if frozen:
            # These outputs were generated from exact inputs and immutable locks,
            # not the checkout's HEAD or staging state. All other guards still apply.
            actual['head'], actual['index'] = expected['head'], expected['index']
        for entry in pending.get('files', []):
            if entry['root'] == str(root) and entry['role'] not in ('selection_policy', 'machine_config'):
                field = 'lock' if entry['role'].endswith('_lock') else 'manifest'
                if actual.get(field) not in (entry['before'], entry['after']):
                    c.fail('recovery.conflict', 'Typed consumer control changed.', 8)
                if field in expected:
                    actual[field] = expected[field]
                else:
                    actual.pop(field, None)
        if actual.get('head') != expected.get('head') and unrelated_upgrade_head(pending, root, expected, actual):
            actual['head'] = expected['head']
        align_withdrawn_registration(pending, side, expected, actual)
        if actual != expected:
            c.fail('recovery.conflict', 'Pinned workspace, index or branch changed.', 8,
                   root=str(root), changed_fields=sorted(key for key in actual.keys() | expected.keys() if actual.get(key) != expected.get(key)))


def validate_observations(pending, home):
    import mask_ensure as readiness
    value = pending['pinned']
    c.fields(value, ('workspaces', 'config_text', 'policy_text'), ('selection_policy_text', 'home_identity'), family='recovery')
    if not isinstance(value['workspaces'], list) or sorted(item.get('root', '') for item in value['workspaces'] if isinstance(item, dict)) != sorted(pending['selected']):
        c.fail('recovery.conflict', 'Pinned observations must cover selected consumers exactly.', 8)
    if not isinstance(value['config_text'], str) or c.config(c.parse_json(value['config_text'])) != c.config(pending['config']):
        c.fail('recovery.conflict', 'Pinned config observation differs from intent.', 8)
    if value.get('selection_policy_text') is not None:
        import mask_selection as selection
        selection.policy(c.parse_json(value['selection_policy_text'], 'selection_policy'))
    if value['policy_text'] is not None:
        readiness.validate_policy(c.parse_json(value['policy_text'], 'integration'))
    for item in value['workspaces']:
        c.fields(item, ('root', 'identity', 'head', 'git_dir', 'git_identity', 'index', 'unsafe', 'manifest'), ('scope', 'lock'), 'recovery')
        readiness.validate_workspace_identities(item)
        state = pending['before_state'] if item['root'] in c.consumer_records(pending['before_state']) else pending['after_state']
        if item.get('scope', 'project') != c.consumer_scope(state, item['root']) or item['identity'] != c.consumer_records(state)[item['root']]['root_identity']:
            c.fail('recovery.conflict', 'Pinned observation ownership differs.', 8)
    try:
        for side in ('before', 'after'):
            for root, record in c.consumer_records(pending[side + '_state']).items():
                if root in pending['selected'] and is_pinned(record):
                    r.approved(record['last_manifest'], pending['config'])
                    for receipt in record.get('profiles', {}).values():
                        r.approved(receipt['declaration'], pending['config'])
        for item in value['workspaces']:
            if item['manifest'] is None:
                creation = any(entry['root'] == item['root'] and entry['role'].endswith('_declaration') and entry['before'] is None and entry['after'] is not None for entry in pending.get('files', []))
                if pending['operation'] != 'ensure.deactivate' and not (creation and pending['operation'] in ('install', 'ensure', 'profile.subscribe') and item['root'] not in c.consumer_records(pending['before_state'])):
                    c.fail('recovery.conflict', 'Absent declaration requires typed enrollment or proven inactive readiness.', 8)
                continue
            declaration = c.selection_manifest(r.parse(item['manifest'], 'manifest'))
            if declaration['schema_version'] == 2:
                if item.get('lock') is None:
                    creation = any(entry['root'] == item['root'] and entry['role'].endswith('_lock') and entry['before'] is None and entry['after'] is not None for entry in pending.get('files', []))
                    if not creation or pending['operation'] not in ('install', 'ensure', 'profile.subscribe'):
                        c.fail('recovery.conflict', 'An absent lock requires a typed installation transition.', 8)
                else:
                    validate_live_lock(r.parse(item['lock'], 'lock'), declaration, pending, item['root'])
                r.approved(declaration, pending['config'])
    except c.MaskError as error:
        c.fail('recovery.conflict', 'Pinned journal controls or source authority are inconsistent.', 8, cause=error.as_dict())
    validate_files(pending, home)


def selected_consumers(args, state, home):
    command = args.command
    if command.startswith('user.') or getattr(args, 'user', False):
        record = state.get('user')
        root = Path(record['root']) if record else Path(getattr(args, 'user_home', Path.home())).expanduser().resolve()
        return [(root, 'user')]
    if getattr(args, 'all', False) or command in ('upgrade', 'inventory', 'skill.where-used') or command == 'doctor' and not getattr(args, 'project', None):
        return [(Path(root), c.consumer_scope(state, root)) for root in c.consumer_records(state)]
    requested = getattr(args, 'project', getattr(args, 'path', None))
    result = []
    try:
        result.append((c.project_root(requested, registered=state['projects']), 'project'))
    except c.MaskError as error:
        if command != 'ensure' or error.code not in ('manifest.missing', 'project.not_found'):
            raise
    if command == 'ensure' and getattr(args, 'event', 'manual') == 'startup' and state.get('user'):
        result.append((Path(state['user']['root']), 'user'))
    if command == 'ensure' and getattr(args, 'event', '').startswith('post-') and requested is None:
        boundary = c.project_root(initializing=True)
        result.extend((Path(root), 'project') for root in state['projects'] if Path(root).is_relative_to(boundary) and (Path(root), 'project') not in result)
    return result


def snapshot(home, consumers):
    import mask_ensure as readiness
    import mask_selection as selection
    controls = {name: c.read_text(home / name, missing=True) for name in ('config.json', 'state.json', 'pending.json', 'integration.json')}
    controls['selection-policy.json'] = selection.read_policy(home)[1]
    return dict(home_identity=c.identity(home), controls=controls,
                workspaces=[readiness.workspace_observation(root, scope=scope, home=home) for root, scope in consumers])


def prepare_dispatch(args, output, home):
    """Prepare outside writer; return a frozen snapshot to recheck after reacquisition."""
    import mask_ensure as readiness
    import mask_store as store
    command = args.command
    if command not in ('apply', 'ensure', 'project.register', 'user.register') or output['dry_run'] or getattr(args, 'check', False):
        return None
    if command.endswith('.register') and not getattr(args, 'apply', False):
        return None
    if c.kind(home / 'pending.json') != 'missing':
        c.fail('recovery.required', 'Recover the pending operation before preparation.', 8)
    state = c.state(c.read_json(home / 'state.json', 'state', default=c.empty_state()))
    consumers = selected_consumers(args, state, home)
    selected = []
    for root, scope in consumers:
        value = c.read_json(c.declaration_path(root, scope, home), 'manifest', default={})
        if value.get('schema_version') == 2:
            selected.append((root, scope))
    if not selected:
        return None
    records = c.consumer_records(state)
    for root, scope in consumers:
        if str(root) in records:
            # A moved or replaced registered root refuses typed, as plan, doctor and upgrade do, before it is observed.
            c.registered_root(root, records[str(root)], scope)
    before = snapshot(home, consumers)
    config = c.config(c.parse_json(before['controls']['config.json']))
    policy = readiness.policy(home)
    effects = output['data']['preparation'] = []
    for root, scope in selected:
        record = records.get(str(root))
        if record is not None and record.get('mode') == 'dev-link':
            c.fail('dev_link.active', 'Return to pins explicitly before ordinary reconciliation.', 4)
        if command == 'apply' and record is None:
            c.fail(scope + '.not_registered', 'Register this consumer explicitly before apply.', 4)
        # Same rule as readiness itself: events need approval, while manual readiness reaches its one-time consent.
        # An unapproved root still has no locked-fetch grant, so preparation can only use the local cache.
        if command == 'ensure' and scope == 'project' and not readiness.authorized(root, policy) and not getattr(args, 'repair', False) and getattr(args, 'event', 'manual') != 'manual':
            c.fail('integration.approval_required', 'Approve the physical project before readiness.', 4)
        declaration, resolved = r.read_exact_lock(root, scope, home, config, verify=False)
        simple_targets(declaration)
        allowed = policy['approvals'].get(str(root), {}).get('allow_locked_fetch', []) if command == 'ensure' and scope == 'project' and not getattr(args, 'offline', False) else []
        if command == 'ensure' and getattr(args, 'repair', False) and not getattr(args, 'offline', False):
            allowed = {row['source'] for row in resolved['packages']}
        import mask_selection as selection
        applicable = set(selection.applicable_coordinates(declaration))
        for row in resolved['packages']:
            if r.coordinate(row) not in applicable:
                continue
            item = dict(root=str(root), scope=scope, skill=r.coordinate(row), effects={})
            effects.append(item)
            store.ensure(home, declaration, resolved, config, offline=row['source'] not in allowed, coordinates=[r.coordinate(row)], effects=item['effects'])
        from mask_profiles import prepare_layers
        profiles = (record or {}).get('profiles', {})
        prepare_layers(home, profiles, config, effects, root=root)
        evaluated = effective_selection(home, declaration, resolved, config, root=root, scope=scope, profiles=profiles)
        selection.require_compatible(evaluated)
    return dict(before=before, consumers=consumers, effects=effects)


def recheck_preparation(preparation, home):
    if preparation is not None and snapshot(home, preparation['consumers']) != preparation['before']:
        c.fail('plan.stale', 'Consumer, generation, root, branch or authority changed during unlocked preparation.', 4)


def verify_transition(pending, home, entry=None, *, journaled=True):
    """Deduplicate a complete preflight, or verify only one link's old/new bytes.

    Before its journal exists (``journaled=False``) an unverifiable artifact refuses with its own typed error.
    """
    import mask_store as store
    from mask_setup import frozen_publication
    frozen = frozen_publication(pending)
    seen = set()
    try:
        for side in ('before', 'after'):
            records = c.consumer_records(pending[side + '_state'])
            roots = [entry['root']] if entry is not None else pending['selected']
            for root in roots:
                record = records.get(root)
                if not is_pinned(record):
                    continue
                links = [record['links'].get(entry['relative'])] if entry is not None else record['links'].values()
                for link in links:
                    if link is None or 'dev' in link:
                        continue
                    row = link['resolution']
                    key = (row['payload_digest'], row['id'], row['metadata_digest'], row.get('provenance_digest'))
                    if key not in seen:
                        store.verify(home, row, frozen_recovery=frozen)
                        seen.add(key)
    except c.MaskError as error:
        if not journaled:
            raise
        c.fail('recovery.conflict', 'A retained old/new artifact failed integrity verification; pending effects remain recoverable after explicit repair.', 8, cause=error.as_dict())


def merge_preparation(output, *, completed):
    """Retained preparation effects survive every consumer failure boundary.

    MASK-owned store and cache effects set ``changed`` and are summarized in ``data.retained_preparation``, apart from the
    consumer transaction (MASK-0112): a completed consumer no-op becomes ``committed``, a refusal before any consumer
    effect stays ``not_started`` (no journal, nothing to recover), and ``committed``, ``rolled_back`` or ``partial`` is kept.
    """
    effects = output.get('data', {}).get('preparation', [])
    retained = dict(artifacts=[], directories=[], acquisitions=[])
    network = False
    for observation in effects:
        item = observation['effects']
        network |= item.get('network_attempted', False)
        for row in item.get('artifacts', []):
            retained['artifacts'] += [row['path']] if row.get('created') else []
            retained['directories'] += row.get('retained_directories', [])
        retained['acquisitions'] += [dict(cache=row.get('path'), commit=row.get('commit')) for row in item.get('acquisitions', [])
                                     if row.get('cache_created') or row.get('acquired') or row.get('retained_objects_possible')]
    if effects:
        output['data']['network'] = 'locked_fetch' if network else output['data'].get('network', 'none')
    if any(retained.values()):
        output['data']['retained_preparation'] = retained
        output['changed'] = True
        output['would_change'] = True
        if output['transaction'] in ('not_needed', 'not_started'):
            output['transaction'] = 'committed' if completed else 'not_started'


def validate_live_lock(value, declaration, pending, root):
    """An additive repair must reproduce the exact before rows on the after side."""
    import mask_sources as sources
    if pending['operation'] == 'ensure':
        locked = r.restore_base(value, declaration)
        if locked['selection_digest'] != r.selection_digest(declaration):
            record = c.consumer_records(pending['after_state'])[root]
            after = {r.coordinate(row): row for row in record['last_lock']['packages']}
            if record['last_manifest'] != declaration or any(after.get(r.coordinate(row)) != row for row in locked['packages']):
                c.fail('recovery.conflict', 'An additive repair must preserve every locked binding.', 8)
        return locked
    if pending['operation'] != 'upgrade':
        return r.lock(value, declaration)
    locked = r.lock(value)
    for row in locked['packages']:
        entry = sources.selected(pending['config'], row['source'])
        if not sources.same(row['repository'], entry['repository']):
            c.fail('recovery.conflict', 'Before disk lock contains an unapproved source identity.', 8)
    return locked


def validate_dev(value, config=None):
    import mask_sources as sources
    c.fields(value, ('source', 'id', 'root', 'identity', 'path'), family='state')
    c.skill_id(value['source'])
    c.skill_id(value['id'])
    r.path(value['path'])
    # Legacy bindings hold device and inode; durable ones add the volume UUID (MASK-0155).
    c.validate_directory_identity(value['identity'], 'state')
    if not isinstance(value['root'], str) or not Path(value['root']).is_absolute() or str(Path(value['root'])) != value['root']:
        c.fail('state.invalid', 'Development source requires canonical physical ownership.')
    if config is not None:
        entry = sources.selected(config, value['source'])
        if entry['authoring'] != value['root']:
            c.fail('source.identity_mismatch', 'Development source is not the approved authoring root.', 4)
    return value


def dev_root_identity(root):
    """The authoring root's durable directory identity, or None when it is not a canonical directory."""
    try:
        return c.directory_identity(Path(root))
    except (OSError, RuntimeError):
        return None


def rebound_identity(expected, observed):
    """RFC-MASK-0027's reviewed rebind rule for one canonical directory.

    Returns the identity to record, or None for a replaced inode or a conflicting volume UUID.
    A known UUID the filesystem no longer supplies is kept as a device-bound fallback.
    """
    if observed['inode'] != expected['inode']:
        return None
    volume = expected.get('volume_uuid')
    if volume is None:
        return dict(observed)
    if 'volume_uuid' in observed:
        return dict(observed) if observed['volume_uuid'] == volume else None
    return dict(observed, volume_uuid=volume, device_fallback=True)


def observe_dev(value, config, *, with_payload=False, guard=False, rebind=False):
    """Observe development bytes under the tap's line-ending policy; ``guard`` refuses an exact tap's Git-converted copies.

    Ordinary use compares the authoring root with the shared durable identity rule. ``rebind`` applies the
    reviewed rebind rule instead, only to a binding an explicit ``skill dev-link`` replaces or retires.
    """
    import mask_provenance as provenance
    import mask_packages as packages
    import mask_sources as sources
    validate_dev(value, config)
    root, target, observed = provenance.destination(config, value['source'], value['id'])
    recorded, current = value['identity'], dev_root_identity(root)
    renumbered = current is not None and rebound_identity(recorded, current) is not None
    accepted = renumbered if rebind else current is not None and c.identity_matches(recorded, current)
    if not accepted or observed['path'] != value['path']:
        details = dict(coordinate=value['source'] + '/' + value['id'], root=value['root'],
                       recorded=dict(identity=recorded, path=value['path']), observed=dict(identity=current, path=observed['path']))
        if renumbered and observed['path'] == value['path']:
            # Same directory with a new device number or unavailable volume evidence.
            c.fail('source.identity_mismatch', 'Development source needs a reviewed rebind; return it with skill dev-link '
                   '--to-pinned or re-link the same --authoring-root.', 4, rebindable=True, **details)
        c.fail('source.identity_mismatch', 'Development source identity or package path changed.', 4, rebindable=False, **details)
    # Preserve tracked logical executable modes on Windows; new files default regular.
    committed = {item.path: item for item in packages.validate(root, observed['head'], value['path'], value['id']).files}
    payload = provenance.authoring_payload(root, target, value['id'], commit=observed['head'], path=value['path'], committed=committed,
                                           policy=sources.line_endings(sources.selected(config, value['source'])),
                                           source=value['source'] if guard else None)
    result = dict(binding=value, observation=observed, payload_digest=payload.digest)
    return (result, payload) if with_payload else result


def _bindings(state, selected):
    return {c.digest(value): value for root, record in c.consumer_records(state).items()
            if root in selected for value in record.get('dev_links', {}).values()}


EXPLICIT_DEV_TRANSITIONS = ('source.dev-link', 'project.unregister', 'user.unregister')


def replaced_bindings(before, after, selected, operation):
    """Digests of bindings an explicit development or retirement operation replaces; they take the rebind rule."""
    if operation not in EXPLICIT_DEV_TRANSITIONS:
        return set()
    return set(_bindings(before, selected)) - set(_bindings(after, selected))


def development_observations(before, after, selected, config, operation=None):
    values = {**_bindings(before, selected), **_bindings(after, selected)}
    replaced = replaced_bindings(before, after, selected, operation)
    return [observe_dev(values[key], config, rebind=key in replaced) for key in sorted(values)]


def validate_development(pending, home):
    actual = pending.get('development')
    if not isinstance(actual, list) or len(actual) > 4096 or 'pinned' not in pending:
        c.fail('recovery.conflict', 'Development transitions require bounded pinned observations.', 8)
    wanted = {}
    for state in (pending['before_state'], pending['after_state']):
        for root, record in c.consumer_records(state).items():
            if root in pending['selected']:
                for value in record.get('dev_links', {}).values():
                    validate_dev(value, pending['config'])
                    wanted[c.digest(value)] = value
    seen = {}
    for item in actual:
        c.fields(item, ('binding', 'observation', 'payload_digest'), family='recovery')
        validate_dev(item['binding'], pending['config'])
        seen[c.digest(item['binding'])] = item['binding']
    if seen != wanted or len(seen) != len(actual):
        c.fail('recovery.conflict', 'Development observations must cover exact old/new authoring identities.', 8)
    for root in pending['selected']:
        before = c.consumer_records(pending['before_state']).get(root, {})
        after = c.consumer_records(pending['after_state']).get(root, {})
        if before.get('dev_links', {}) != after.get('dev_links', {}) and pending['operation'] not in EXPLICIT_DEV_TRANSITIONS:
            c.fail('recovery.conflict', 'Only explicit development/retirement operations may change live overrides.', 8)


def check_development(pending, *, side='after'):
    # Rollback of a new development binding stops consuming its mutable bytes.
    # Keep its identity/checkout guards, and keep full checks for bindings restored
    # by rollback (including a dev-link -> pinned transition).
    retained = set(_bindings(pending['before_state'], pending['selected']))
    # A binding the operation replaced keeps the reviewed rebind rule it was planned under (MASK-0155).
    replaced = replaced_bindings(pending['before_state'], pending['after_state'], pending['selected'], pending['operation'])
    try:
        for item in pending['development']:
            retiring = (side == 'before' and pending['operation'] == 'source.dev-link'
                        and c.digest(item['binding']) not in retained)
            if retiring:
                import mask_provenance as provenance
                validate_dev(item['binding'], pending['config'])
                _, _, observation = provenance.destination(pending['config'], item['binding']['source'], item['binding']['id'])
                observed = dict(item, observation=observation)
            else:
                observed = observe_dev(item['binding'], pending['config'], rebind=c.digest(item['binding']) in replaced)
            if observed != item:
                c.fail('recovery.conflict', 'Development source changed since the frozen operation.', 8)
    except c.MaskError as error:
        c.fail('recovery.conflict', 'Development authoring input changed; inspect pending recovery.', 8, cause=error.as_dict())


def dev_dispatch(args, output, home):
    import mask
    import mask_fs as fs
    import mask_provenance as provenance
    import mask_store as store
    if c.kind(home / 'pending.json') != 'missing':
        c.fail('recovery.required', 'Recover pending effects before development changes.', 8)
    if '/' not in args.id or not any(getattr(args, key, None) for key in ('project', 'user')):
        c.fail('invocation.invalid', 'Development links require SOURCE/ID and an explicit project/user scope.', 2)
    if not getattr(args, 'authoring_root', None) and not getattr(args, 'to_pinned', False):
        c.fail('invocation.invalid', 'Choose --authoring-root or explicit --to-pinned.', 2)
    config = c.config(c.read_json(home / 'config.json'))
    state = c.state(c.read_json(home / 'state.json'))
    root = mask.selected_roots(args, state)[0]
    scope = c.consumer_scope(state, root)
    record = c.consumer_records(state).get(str(root))
    c.registered_root(root, record, scope)
    declaration, locked = r.read_exact_lock(root, scope, home, config, verify=False)
    if args.id not in {r.coordinate(row) for row in locked['packages']}:
        c.fail('skill.unknown', 'Development binding is outside the selected lock.', 4)
    before = snapshot(home, [(root, scope)])
    devs = copy.deepcopy(record.get('dev_links', {}))
    if getattr(args, 'to_pinned', False):
        devs.pop(args.id, None)
    else:
        name, identifier = args.id.split('/', 1)
        authoring, target, observation = provenance.destination(config, name, identifier)
        if Path(args.authoring_root).expanduser().resolve() != authoring:
            c.fail('source.identity_mismatch', 'Explicit development root must match approved authoring identity.', 4)
        identity = dev_root_identity(authoring)
        if identity is None:
            c.fail('source.identity_mismatch', 'Authoring checkout is not a canonical directory.', 4, root=str(authoring))
        previous = devs.get(args.id)
        if previous is not None and previous['root'] == str(authoring):
            # Re-linking the same root is the reviewed rebind: keep a known volume, refuse a replacement.
            rebound = rebound_identity(previous['identity'], identity)
            if rebound is None:
                c.fail('source.identity_mismatch', 'Authoring checkout was replaced; rebind refuses a different directory.', 4,
                       coordinate=args.id, root=str(authoring), recorded=previous['identity'], observed=identity)
            identity = rebound
        devs[args.id] = dict(source=name, id=identifier, root=str(authoring), identity=identity, path=observation['path'])
        # A new development link of an exact tap refuses Git-converted copies of committed files (MASK-0109).
        observe_dev(devs[args.id], config, guard=True)
    planned = fs.plan(config, state, [root], home=home, operation='source.dev-link', dev_proposals={str(root): devs})
    fs.public_plan(planned, output)
    fs.ensure_applicable(planned, getattr(args, 'expect_plan_hash', None))
    import mask_sources as sources
    output['data'].update(mode='dev-link' if devs else 'pinned', reproducible=not bool(devs), fleet_eligible=not bool(devs), writeback=False,
                          line_endings=sources.line_endings(sources.selected(config, args.id.split('/', 1)[0])),
                          development=[dict(coordinate=item['binding']['source'] + '/' + item['binding']['id'], root=item['binding']['root'],
                                            payload_digest=item['payload_digest']) for item in planned['intent'].get('development', [])])
    if output['dry_run']:
        return
    if not devs:
        effects = output['data']['preparation'] = [dict(root=str(root), effects={})]
        store.ensure(home, declaration, locked, config, offline=True, effects=effects[0]['effects'])
    with c.writer_lock(home):
        if snapshot(home, [(root, scope)]) != before:
            c.fail('plan.stale', 'Consumer controls changed during development preparation.', 4)
        fs.execute(planned, home, output)
