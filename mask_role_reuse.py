"""Reviewed generated role bytes for an approved physical Git worktree family."""
from __future__ import annotations

from pathlib import Path

import mask_adapters as adapters
import mask_core as c
from mask_provenance import regular_bytes
import mask_resolve as resolve
import mask_store as store
import mask_workflow as workflow

DIRECTORY = 'worktree-roles'
MAX_BYTES = 8 * 1024 * 1024


def digest_key(value):
    return isinstance(value, str) and value.startswith('sha256:') and workflow.HEX_RE.fullmatch(value[7:])


def validate_approvals(values):
    if not isinstance(values, dict):
        c.fail('integration.invalid', 'Reusable role sets must be a map.')
    for coordinate, digest in values.items():
        parts = coordinate.split('/')
        if len(parts) != 2 or not digest_key(digest):
            c.fail('integration.invalid', 'Invalid reusable role approval.')
        for part in parts:
            c.skill_id(part)


def package(record, skill):
    """The one exact locked package a skill deploys; a mutable development link has none."""
    links = [link for link in record.get('links', {}).values() if link['skill'] == skill]
    if not links or any('dev' in link or link['resolution'] != links[0]['resolution'] for link in links):
        return None
    return links[0]['resolution']


def selection(root, record, skill, home, views=None):
    """Identify exactly the package, effective targets and complete inputs for a generated set."""
    selected = package(record, skill)
    if selected is None:
        return None
    package_root = store.location(home, selected['payload_digest'], skill)[1]
    view = (views or {}).get(str(package_root))
    if view is None:
        store.verify(home, selected)
        view = workflow.PackageView(root=package_root)
    contract = workflow.descriptor(view, skill, 'project')
    if contract is None:
        return None
    agents = sorted({link['target'] for link in record['links'].values() if link['skill'] == skill})
    roles = {(agent, name): role for (agent, name), role in contract['roles'].items()
             if agent in agents and 'setup' in role}
    if not roles:
        return None
    inputs = workflow.observe_inputs(root, contract)
    if any(row['state'] not in ('ok', 'absent') for row in inputs):
        return None
    actions = {name: contract['setup'][name] for name in sorted({row['setup'] for row in roles.values()})}
    facts = dict(package=selected, targets=agents, descriptor_sha256=contract['digest'],
                 role_inputs_sha256=workflow.role_inputs(contract), inputs=inputs, actions=actions)
    return facts, roles, contract


def lock_roles(raw, selected):
    facts, roles, contract = selected
    value = c.parse_json(raw, 'workflow')
    lock = workflow.parse_lock(value)
    coordinate = resolve.coordinate(facts['package'])
    inputs = {row['id']: row['path'] for row in facts['inputs']}
    parameters = c.digest({name: action['parameters'] for name, action in facts['actions'].items()})[7:]
    if (lock['contract'] != contract['digest'] or lock['role_inputs'] not in (None, facts['role_inputs_sha256'])
            or value.get('coordinate', coordinate) != coordinate or value.get('input_paths', inputs) != inputs
            or value.get('parameters_sha256', parameters) != parameters
            or 'action' in value and value['action'] not in facts['actions']
            or lock['inputs'] != {row['id']: row['sha256'] for row in facts['inputs']}
            or not roles.keys() <= lock['roles'].keys()):
        return None
    return {key: lock['roles'][key] for key in roles}


def source(root, state, home):
    """A registered source checkout that matches its exact lock, with the observation to recheck afterwards."""
    record = state['projects'].get(str(root))
    if not record or record.get('mode') != 'pinned':
        c.fail('integration.reuse_unavailable', 'Prepare and register the source checkout before reviewing generated roles.', 4, root=str(root))
    c.registered_root(root, record)
    from mask_ensure import workspace_observation
    before = workspace_observation(root)
    declaration, locked = resolve.read_exact_lock(root, 'project', home, c.config(c.read_json(home / 'config.json')), verify=False)
    if before['unsafe'] or locked != record['last_lock'] or declaration != record['last_manifest']:
        c.fail('integration.reuse_unavailable', 'Repair the source checkout against its current exact lock before reviewing roles.', 4, root=str(root))
    return record, before


def coordinates(record, requested):
    known = {resolve.coordinate(link['resolution']) for link in record['links'].values()}
    result = set()
    for name in sorted(set(requested)):
        matches = [coordinate for coordinate in known if name in (coordinate, coordinate.split('/')[1])]
        if len(matches) != 1:
            c.fail('integration.reuse_unavailable', 'Select one locked skill by ID or TAP/ID.', 4, skill=name)
        result.add(matches[0])
    return sorted(result)


def observe(root, requested, state, home):
    from mask_ensure import workspace_observation
    record, before = source(root, state, home)
    result = {}
    for coordinate in coordinates(record, requested):
        skill = coordinate.split('/')[1]
        selected = selection(root, record, skill, home)
        if selected is None:
            c.fail('integration.reuse_unavailable', 'The skill needs generated roles and complete current inputs.', 4, skill=skill)
        facts, roles, contract = selected
        _, _, relative = workflow.read_lock(root, contract)
        raw = c.read_text(root / relative, 'workflow') if relative else None
        expected = lock_roles(raw, selected) if raw is not None else None
        if expected is None:
            c.fail('integration.reuse_unavailable', 'The source needs a coherent portable role lock covering every input and generated role.', 4, skill=skill)
        observed_roles = []
        for (agent, native_name), digest in expected.items():
            path = adapters.role_relative(agent, 'project', native_name)
            owned = (record.get('native_roles') or {}).get(path)
            if (owned != dict(skill=skill, agent=agent, name=native_name, sha256=digest)
                    or c.kind(root / path) != 'file'):
                c.fail('integration.reuse_unavailable', 'A source role needs matching MASK ownership and exact reviewed bytes.', 4, skill=skill, path=path)
            data = regular_bytes(root / path, workflow.ASSET_BYTES)
            if workflow.sha256(data) != digest:
                c.fail('integration.reuse_unavailable', 'A source role was edited after publication.', 4, skill=skill, path=path)
            route = workflow.native(agent, native_name, data, skill)
            content = data.decode('utf-8')
            # The common root appears in some emitters as a literal, escaped path, or file URI.
            if any(spelling in content for spelling in (str(root), root.as_posix(), str(root).replace('\\', '\\\\'), root.as_uri())):
                c.fail('integration.reuse_unavailable', 'A source role embeds its physical checkout path. Use destination-local setup.', 4, skill=skill, path=path)
            observed_roles.append(dict(agent=agent, name=native_name, path=path, sha256=digest, route=route, content=content))
        result[coordinate] = dict(schema_version=1, project_relative='.', facts=facts, lock=raw, roles=observed_roles)
    if workspace_observation(root) != before:
        c.fail('plan.stale', 'Source checkout changed while observing reusable roles.', 4, root=str(root))
    return result


def public(bundle):
    return dict(digest=c.digest(bundle), project_relative=bundle['project_relative'], **bundle['facts'],
                lock_path=workflow.lock_relative(bundle['facts']['package']['id']),
                lock_sha256=workflow.sha256(bundle['lock'].encode('utf-8')),
                roles=[{key: value for key, value in row.items() if key != 'content'} for row in bundle['roles']])


def load(path, digest):
    bundle = c.parse_json(regular_bytes(path, MAX_BYTES), 'integration')
    if c.digest(bundle) != digest:
        c.fail('integration.reuse_invalid', 'Cached reviewed role set failed its content check.', 4, path=str(path))
    c.fields(bundle, ('schema_version', 'project_relative', 'facts', 'lock', 'roles'), family='integration')
    if bundle['project_relative'] != '.' or not isinstance(bundle['facts'], dict) or not isinstance(bundle['lock'], str) or not isinstance(bundle['roles'], list):
        c.fail('integration.reuse_invalid', 'Invalid cached role set.', 4, path=str(path))
    return bundle


def location(home, digest):
    if not digest_key(digest):
        c.fail('integration.reuse_invalid', 'Invalid cached role set identity.', 4)
    return home / DIRECTORY / (digest[7:] + '.json')


def save(home, bundles):
    for bundle in bundles.values():
        raw = c.text_json(bundle)
        if len(raw.encode('utf-8')) > MAX_BYTES:
            c.fail('integration.reuse_invalid', 'Reviewed role set exceeds the cache limit.', 4)
        digest = c.digest(bundle)
        path = location(home, digest)
        if c.kind(path) == 'missing':
            c.atomic_text(path, raw, None)
        else:
            load(path, digest)


def donors(root, policy, grant='reusable_roles'):
    """Approving checkouts, possibly ``root`` itself, whose physical Git boundary still holds."""
    from mask_ensure import common_directory, is_worktree_root
    common = common_directory(root)
    if common is None or not is_worktree_root(root):
        return
    for donor, entry in sorted(policy['approvals'].items()):
        original = Path(donor)
        if (entry.get(grant) and entry.get('linked_worktrees')
                and entry.get('common_dir') == str(common)
                and c.directory_matches(original, entry['identity'])
                and c.directory_matches(common, entry['common_identity'])
                and common_directory(original) == common and is_worktree_root(original)):
            yield donor, entry


def listed(root, policy, home):
    result = []
    for donor, entry in donors(root, policy):
        for coordinate, digest in sorted(entry['reusable_roles'].items()):
            metadata = dict(source_root=donor, common_dir=entry['common_dir'], coordinate=coordinate, digest=digest)
            try:
                metadata.update(public(load(location(home, digest), digest)), state='available')
            except c.MaskError as error:
                metadata.update(state='unavailable', blocker=error.as_dict())
            result.append(metadata)
    return result


def refresh_proposals(home, planned, rows):
    """Include only existing grants on the checkout running reviewed setup."""
    from mask_ensure import policy
    sources = {(row['root'], row['coordinate']) for row in rows
               if row['state'] == 'proposed' and row['scope'] == 'project'}
    if not sources or planned['blockers']:
        return []
    try:
        grants = policy(home)
    except c.MaskError:
        # Explicit setup remains usable without a valid automatic-readiness policy.
        return []
    proposals = []
    for root, coordinate in sorted(sources):
        grant = grants['approvals'].get(root, {})
        digest = grant.get('reusable_roles', {}).get(coordinate)
        if not digest or root not in dict(donors(Path(root), grants)):
            continue
        try:
            bundle = load(location(home, digest), digest)
        except c.MaskError:
            continue  # An unavailable set needs a fresh, explicit approval.
        record = planned['intent']['after_state']['projects'][root]
        selected = selection(Path(root), record, coordinate.split('/')[1], home, planned.get('package_views'))
        if selected is None:
            continue
        facts = selected[0]
        inputs = facts['inputs']
        if inputs == bundle['facts']['inputs'] or facts != dict(bundle['facts'], inputs=inputs):
            continue
        # Predict only the input digests in the new lock. Never publish this
        # prediction. The actual setup must reproduce the entire reviewed set.
        lock = c.parse_json(bundle['lock'], 'workflow')
        lock['inputs'] = {row['id']: row['sha256'] for row in inputs}
        expected = dict(bundle, facts=facts, lock=c.text_json(lock))
        proposals.append(dict(kind='integration.refresh_roles', status='conditional', root=root,
                              common_dir=grant['common_dir'], approval_digest=c.digest(grant),
                              coordinate=coordinate, previous_digest=digest, **public(expected)))
    return proposals


def refresh_after_setup(home, proposals, output):
    """Under the writer lock, publish verified source bytes only on an exact match."""
    from mask_ensure import validate_policy
    path = home / 'integration.json'
    before = c.read_text(path, 'integration')
    grants = validate_policy(c.parse_json(before, 'integration'))
    state = c.state(c.read_json(home / 'state.json', 'state'))
    verified = []
    for proposal in proposals:
        root, coordinate = proposal['root'], proposal['coordinate']
        grant = dict(donors(Path(root), grants)).get(root)
        if grant is None or c.digest(grant) != proposal['approval_digest']:
            c.fail('plan.stale', 'Linked worktree approval changed during setup.', 4, root=root)
        try:
            bundle = observe(Path(root), [coordinate], state, home)[coordinate]
        except c.MaskError as error:
            if error.code != 'integration.reuse_unavailable':
                raise
            bundle = None
        if bundle is None or c.digest(bundle) != proposal['digest']:
            message = (f'Kept the previous linked worktree approval for {coordinate}. '
                       f'From the source checkout, review the new set with '
                       f'mask integration approve --project . --linked-worktrees --reuse-roles {coordinate} --dry-run --json')
            output['warnings'].append(dict(code='integration.refresh_skipped', root=root, coordinate=coordinate, message=message))
            continue
        verified.append((proposal, bundle))
    if not verified:
        return
    for proposal, bundle in verified:
        coordinate = proposal['coordinate']
        save(home, {coordinate: bundle})
        grants['approvals'][proposal['root']]['reusable_roles'][coordinate] = proposal['digest']
    c.atomic_text(path, c.text_json(grants), before)
    for proposal, _ in verified:
        output['actions'].append(dict(kind=proposal['kind'], status='applied', root=proposal['root'],
                                      coordinate=proposal['coordinate'], digest=proposal['digest']))


def matching(root, policy, home, plan, mismatches):
    """Yield only complete sets with safe destinations. The normal planner arbiters producers."""
    from mask_ensure import authorized
    if not authorized(root, policy):
        return
    record = plan['intent']['after_state']['projects'].get(str(root), {})
    for donor, entry in donors(root, policy):
        for coordinate, digest in sorted(entry['reusable_roles'].items()):
            skill = coordinate.split('/')[1]
            try:
                bundle = load(location(home, digest), digest)
            except c.MaskError:
                continue
            selected = selection(root, record, skill, home, plan.get('package_views'))
            if not matches(bundle, selected, coordinate):
                if selected and resolve.coordinate(selected[0]['package']) == coordinate:
                    current, previous = selected[0], bundle['facts']
                    fields = sorted(key for key in current if current[key] != previous.get(key))
                    changed = [row['path'] for row in current['inputs'] if row not in previous.get('inputs', [])]
                    if fields:
                        mismatches.append(dict(root=str(root), source_root=donor, coordinate=coordinate,
                                               fields=fields, changed_inputs=changed))
                continue
            before = local_lock(root, selected[2])
            if before not in (None, bundle['lock']):
                continue
            if any(c.kind(root / row['path']) not in ('file', 'missing')
                   or c.read_text(root / row['path'], 'workflow', missing=True) not in (None, row['content'])
                   for row in bundle['roles']):
                continue
            if before == bundle['lock'] and all(c.kind(root / row['path']) == 'file' for row in bundle['roles']):
                continue
            yield dict(root=str(root), donor=donor, coordinate=coordinate, digest=digest, before=before), bundle


def matches(bundle, selected, coordinate):
    if selected is None or selected[0] != bundle['facts'] or resolve.coordinate(selected[0]['package']) != coordinate:
        return False
    expected = lock_roles(bundle['lock'], selected)
    if expected is None or len(expected) != len(bundle['roles']):
        return False
    seen = set()
    skill = selected[0]['package']['id']
    for row in bundle['roles']:
        agent, name = key = row['agent'], row['name']
        data = row['content'].encode('utf-8')
        if (key in seen or expected.get(key) != workflow.sha256(data) or row['sha256'] != expected[key]
                or row['path'] != adapters.role_relative(agent, 'project', name)
                or row['route'] != workflow.native(agent, name, data, skill)):
            return False
        seen.add(key)
    return True


def local_lock(root, contract):
    # A legacy lock can vouch during ordinary readiness. Preserve an existing legacy
    # lock with different content, including a link or special leaf.
    canonical = root / workflow.lock_relative(contract['skill'])
    legacy = root / workflow.legacy_lock_relative(contract['skill'])
    for path in (canonical, legacy):
        c.parents_safe(root, path)
    if any(c.kind(path) not in ('missing', 'file') for path in (canonical, legacy)):
        return False
    raw = c.read_text(canonical, 'workflow', missing=True)
    if raw is None and c.kind(legacy) == 'file':
        return False
    return raw


def replan(base, policy, home, roots, make_plan):
    selected = {}
    ambiguous = set()
    mismatches = []
    for root in roots:
        for entry, bundle in matching(root, policy, home, base, mismatches):
            key = (entry['root'], entry['coordinate'])
            existing = selected.setdefault(key, (entry, bundle))
            if existing[0]['digest'] != entry['digest']:
                ambiguous.add(key)
    for key in ambiguous:
        del selected[key]
    while selected:
        staged = {}
        for (root, coordinate), (_, bundle) in selected.items():
            skill = coordinate.split('/')[1]
            for row in bundle['roles']:
                staged.setdefault(root, {})[(skill, row['agent'], row['name'])] = row['content'].encode('utf-8')
        fresh = make_plan(staged)
        reports = {(report['root'], skill.get('package', {}).get('coordinate')): skill
                   for report in fresh['workflow_readiness'] for skill in report['skills']}
        rejected = [key for key in selected if not reports.get(key, {}).get('complete')]
        if not rejected:
            base = fresh
            break
        for key in rejected:
            del selected[key]
    if mismatches:
        incomplete = {(report['root'], skill.get('package', {}).get('coordinate'))
                      for report in base['workflow_readiness'] for skill in report['skills'] if not skill['complete']}
        misses = [row for row in mismatches if (row['root'], row['coordinate']) in incomplete]
        if misses:
            base['role_reuse_mismatches'] = misses
    return base, list(selected.values())


def pending_sets(pending, policy, home):
    from mask_ensure import authorized
    seen = set()
    for entry in pending['controls'].get('reused_roles', []):
        c.fields(entry, ('root', 'donor', 'coordinate', 'digest', 'before'), family='recovery', versions=())
        root = Path(entry['root'])
        key = (entry['root'], entry['coordinate'])
        grants = dict(donors(root, policy))
        digest = grants.get(entry['donor'], {}).get('reusable_roles', {}).get(entry['coordinate'])
        if (key in seen or entry['root'] not in pending['selected'] or not authorized(root, policy)
                or digest is None or entry['digest'] != digest):
            c.fail('recovery.conflict', 'Reusable role authority changed or was never granted.', 8, root=str(root))
        seen.add(key)
        bundle = load(location(home, digest), digest)
        skill = entry['coordinate'].split('/')[1]
        record = pending['after_state']['projects'][str(root)]
        selected = selection(root, record, skill, home)
        if not matches(bundle, selected, entry['coordinate']) or entry['before'] not in (None, bundle['lock']):
            c.fail('recovery.conflict', 'Reusable role package or input identity changed.', 8, root=str(root), skill=skill)
        relative = workflow.lock_relative(skill)
        writes = {(row['root'], row['relative']): row for row in pending.get('native_roles', [])}
        for row in bundle['roles']:
            transition = writes.get((str(root), row['path']))
            actual = c.read_text(root / row['path'], 'recovery', missing=True)
            if ((transition is None and actual != row['content'])
                    or (transition is not None and (transition['before'] is not None or transition['after'] != row['content']
                                                    or transition.get('repair') or actual not in (None, row['content'])))):
                c.fail('recovery.conflict', 'A reusable role destination changed.', 8, root=str(root), path=row['path'])
        path = root / relative
        if local_lock(root, selected[2]) not in (entry['before'], bundle['lock']):
            c.fail('recovery.conflict', 'A reusable role lock destination changed.', 8, path=str(path))
        yield path, entry['before'], bundle['lock']


def restore_pending(rows, side):
    for path, before, after in rows:
        wanted = after if side == 'after' else before
        actual = c.read_text(path, 'recovery', missing=True)
        if actual not in (before, after):
            c.fail('recovery.conflict', 'A reusable role lock changed before publication.', 8, path=str(path))
        if wanted is not None:
            c.atomic_text(path, wanted, actual)
        elif actual is not None:
            path.unlink()
