"""Observational reconciliation plans and bounded, owned filesystem effects."""
from __future__ import annotations

import copy
import os
from pathlib import Path

import mask_core as c
import mask_adapters as adapters
import mask_pinned as pinned
import mask_resolve as resolve
import mask_workflow as workflow


WINERROR_UNTRUSTED_MOUNT_POINT = 448
ANTIGRAVITY = adapters.BY_ID['gemini']
PROJECT_DISCOVERY_LIMITS = {
    'outside_workspace': ('target.discovery_outside_workspace', 'Antigravity skips development skills outside the checkout.'),
    'workspace_root_package': ('target.discovery_root_package', 'Antigravity needs the development package in a subdirectory of the checkout.'),
}


def link_value(path):
    observed = c.kind(path)
    return dict(type=observed, link_text=os.readlink(path) if observed == 'symlink' else None)


def link_traversal_error(leaf):
    # Probe through the link. Its directory entry and readlink value can still be readable.
    try:
        (leaf / 'SKILL.md').stat()
    except OSError as error:
        return error
    return None


def normalized_link(path, raw):
    if os.name == 'nt':
        if raw.startswith('\\\\?\\UNC\\'):
            raw = '\\\\' + raw[8:]
        elif raw.startswith('\\\\?\\'):
            raw = raw[4:]
    return Path(os.path.abspath(path.parent / raw))


def creation_link_text(source):
    raw = str(source)
    if os.name == 'nt' and not raw.startswith('\\\\?\\'):
        return '\\\\?\\UNC\\' + raw[2:] if raw.startswith('\\\\') else '\\\\?\\' + raw
    return raw


def project_artifact_location(root, row):
    import mask_store as store
    return store.location(root, row['payload_digest'], row['id'], store_path=ANTIGRAVITY.project_skill_store,
                          check_parents=False)


def project_discovery_entries(root, record, config, home):
    """Derive the relative manifest and its exact package inputs from owned links."""
    by_parent, rows, live, excluded = {}, [], [], []
    for _, link in sorted(record['links'].items()):
        if link['target'] != ANTIGRAVITY.id:
            continue
        if 'dev' in link:
            target = pinned.target(link, config, home)
            if target == root or not target.is_relative_to(root):
                excluded.append((link, 'workspace_root_package' if target == root else 'outside_workspace'))
                continue
            live.append(target)
        else:
            row = link['resolution']
            target = project_artifact_location(root, row)[1]
            rows.append(row)
        by_parent.setdefault(target.parent.relative_to(root).as_posix(), set()).add(target.name)
    entries = [dict(path=parent, include_only=sorted(names)) for parent, names in sorted(by_parent.items())]
    return entries, rows, live, excluded


def check_project_discovery_development(root, live):
    for target in live:
        c.parents_safe(root, target)
        if c.kind(target) != 'directory' or target.resolve() != target:
            c.fail('target.discovery_outside_workspace', 'Antigravity needs a real development package inside the checkout.', 4,
                   path=str(target), root=str(root))


def missing_project_artifacts(root, rows):
    import mask_store as store
    for row in rows:
        artifact, target = project_artifact_location(root, row)
        c.parents_safe(root, artifact)
        if c.kind(artifact) == 'missing':
            yield dict(path=str(target), resolution=row)
        else:
            store.verify_tree(artifact, row)


def journaled_project_discovery(pending, home, side):
    """Find the exact projects whose manifest receipt uses the checkout-local layout.

    Old journals and link-only adoption can leave legacy manifest ownership. Its
    hash differs from the derived layout, so journal replay preserves its meaning.
    """
    state = pending[side + '_state']
    relative = ANTIGRAVITY.manifest_path('project', 'skills')
    for key in pending['selected']:
        record = state['projects'].get(key, {})
        owned = record.get('discovery_manifests', {}).get(relative)
        if not owned:
            continue
        root = Path(key)
        entries, rows, live, _ = project_discovery_entries(root, record, pending['config'], home)
        content = c.text_json(dict(entries=entries))
        if entries and owned['sha256'] == workflow.sha256(content.encode('utf-8')):
            yield root, relative, content, rows, live


def project_discovery_preflight(pending, home):
    changing = {(entry['root'], entry['relative']) for entry in pending.get('discovery_manifests', [])}
    missing = []
    for root, relative, content, rows, live in journaled_project_discovery(pending, home, 'after'):
        if (str(root), relative) not in changing:
            target = root / relative
            c.parents_safe(root, target)
            if c.read_text(target, 'recovery', missing=True) != content:
                c.fail('recovery.conflict', 'Retained Antigravity discovery manifest changed before applying.', 8, path=str(target))
        check_project_discovery_development(root, live)
        missing.extend((root, item['resolution']) for item in missing_project_artifacts(root, rows))
    return missing


def retained_project_artifacts(pending, home):
    import mask_store as store
    active = {project_artifact_location(root, row)[1]
              for root, _, _, rows, _ in journaled_project_discovery(pending, home, 'before') for row in rows}
    retained = []
    for root, _, _, rows, _ in journaled_project_discovery(pending, home, 'after'):
        for row in rows:
            artifact, target = project_artifact_location(root, row)
            if target in active:
                continue
            try:
                c.parents_safe(root, artifact)
                if c.kind(artifact) != 'missing':
                    store.verify_tree(artifact, row)
                    retained.append(str(target))
            except (c.MaskError, OSError):
                # Rollback may safely unreference an unverified artifact without deleting it.
                continue
    return retained


def desired_discovery_manifests(root, scope, next_record, config, home, *, project_entries):
    """Build deterministic Antigravity discovery manifests for adapters that declare them."""
    desired = {}
    for adapter in adapters.BUILTINS:
        skills_rel = adapter.manifest_path(scope, 'skills')
        if skills_rel is not None:
            if scope == 'project' and adapter == ANTIGRAVITY:
                entries = project_entries
            else:
                by_parent = {}
                for link in next_record['links'].values():
                    if link['target'] == adapter.id:
                        target = pinned.target(link, config, home)
                        by_parent.setdefault(str(target.parent), set()).add(target.name)
                entries = [dict(path=parent, include_only=sorted(names)) for parent, names in sorted(by_parent.items())]
            if entries:
                content = c.text_json(dict(entries=entries))
                desired[skills_rel] = dict(agent=adapter.id, kind='skills', content=content, sha256=workflow.sha256(content.encode('utf-8')))
        agents_rel = adapter.manifest_path(scope, 'agents')
        if agents_rel is not None and any(role['agent'] == adapter.id for role in next_record.get('native_roles', {}).values()):
            entry_path = adapter.roles_path if scope == 'project' else str(root / adapter.roles_path)
            content = c.text_json(dict(entries=[dict(path=entry_path)]))
            desired[agents_rel] = dict(agent=adapter.id, kind='agents', content=content, sha256=workflow.sha256(content.encode('utf-8')))
    return desired


def manifest_ancestors(root, relative):
    result = []
    current = Path(root)
    for part in Path(relative).parts[:-1]:
        current = current / part
        result.append(current)
    return result


def plan(config, state, roots, *, proposals=None, register=(), unregister=(), keep_links=False, operation='apply', home=None, user_root=None, register_only=False, inactive=(), lock_proposals=None, dev_proposals=None, payload_views=None, selection_policy=None, staged_roles=None, repair_roles=False, repair_links=False, workflow_profiles=None, workflow_agent=None, retire_files=None, profile_proposals=None):
    """One observational plan; every owned link text names a store payload or an explicit dev link.

    """
    proposals = proposals or {}
    lock_proposals = lock_proposals or {}
    dev_proposals = dev_proposals or {}
    profile_proposals = profile_proposals or {}
    after = copy.deepcopy(state)
    links, actions, blockers, observations = [], [], [], []
    import mask_selection as selection
    import mask_store as store
    policy_value = selection.policy(selection_policy) if selection_policy is not None else selection.read_policy(home)[0] if home is not None else selection.policy()
    typed_files, uses_pinned = [], selection_policy is not None
    role_files, workflow_reports, released_roles, retired_files = [], [], [], []
    discovery_manifest_writes, project_materializations = [], []
    outcomes, package_views = [], {}
    drifted = set()
    listing = None
    for root in sorted(roots, key=str):
        key = str(root)
        action_start = len(actions)
        record = c.consumer_records(state).get(key)
        # A registration plans the scope it requests: a root recorded in the other scope refuses target.overlap, never a retarget.
        scope = 'user' if user_root == root else 'project' if key in register else c.consumer_scope(state, root)
        manifest_path = c.declaration_path(root, scope, home)
        try:
            if record is None and key not in register:
                c.fail(scope + '.not_registered', 'Consumer is not registered.', 4, root=key)
            if key in unregister and keep_links:
                c.set_consumer(after, root, None, scope)
                actions.extend(dict(kind='link.abandon', status='planned', path=str(root / rel)) for rel in record['links'])
                actions.extend(dict(kind='discovery_manifest.abandon', status='planned', path=str(root / rel)) for rel in record.get('discovery_manifests', {}))
                observations.append(dict(root=key, scope=scope, abandoned=record))
                continue
            if record:
                observed_identity = c.registered_root(root, record, scope)
            elif not root.is_dir():
                c.fail('project.unavailable', 'Project is unavailable.', 4, root=key)
            else:
                observed_identity = c.directory_identity(root)
            if key in register:
                c.registration_safe(root, home, state, scope)
            binding = record['root_identity'] if record else observed_identity
            before_text = c.read_text(manifest_path, 'manifest', missing=key in inactive or key in proposals)
            if key in inactive:
                if before_text is not None or record is None:
                    c.fail('readiness.blocked', 'Inactive transition requires an absent declaration and existing registration.', 4)
                current = desired = record['last_manifest']
            else:
                current = c.selection_manifest(c.parse_json(before_text, 'manifest')) if before_text is not None else None
                desired = c.selection_manifest(proposals.get(key, current))
            old_links = record['links'] if record else {}
            expected = {}
            uses_pinned = True
            if key in inactive:
                locked, lock_before = record['last_lock'], None
            else:
                lock_value, lock_raw = resolve.read_model(resolve.lock_path(root, scope, home), 'lock', missing=key in lock_proposals)
                locked = resolve.lock(lock_proposals.get(key, lock_value), desired)
                lock_before = lock_raw.decode('utf-8') if lock_raw is not None else None
            profiles = profile_proposals.get(key, (record or {}).get('profiles', {}))
            if scope != 'user' and any('fleet_controller' not in receipt for receipt in profiles.values()):
                c.fail('profile.invalid', 'Subscriptions require personal scope.', 4)
            devs = dev_proposals.get(key, (record or {}).get('dev_links', {}))
            if devs and profiles:
                c.fail('dev_link.active', 'Return to pins before composing profile subscriptions.', 4)
            if devs and operation in ('apply', 'upgrade', 'ensure'):
                c.fail('dev_link.active', 'Explicit dev-link is unpinned; use skill dev-link --to-pinned before ordinary reconciliation.', 4)
            if key not in unregister and key not in inactive:
                expected = pinned.expected_links(home, desired, locked, config, payload_views, root=root, scope=scope, policy_value=policy_value, devs=devs, outcomes=outcomes, profiles=profiles, physical_identity=observed_identity)
                for link in expected.values():
                    dev = devs.get(resolve.coordinate(link['resolution']))
                    if dev is not None:
                        # The only link text outside the store: an explicit source dev-link to its approved authoring package.
                        pinned.observe_dev(dev, config)
                        link['dev'] = dev
                        link['link_text'] = creation_link_text(pinned.target(link, config, home))
            if operation == 'list':
                listing = expected
            next_record = dict(root=key, root_identity=binding, mode='pinned', last_manifest=desired,
                               last_manifest_digest=resolve.selection_digest(desired), last_source_revision=None,
                               last_lock=locked, links={})
            if profiles:
                next_record['profiles'] = profiles
            if devs:
                next_record.update(mode='dev-link', dev_links=devs)
            if key not in inactive:
                for role, before_raw, after_raw in (('declaration', before_text, c.text_json(desired)), ('lock', lock_before, c.text_json(locked))):
                    changed = desired != current if role == 'declaration' else lock_value != locked
                    if changed:
                        if len(after_raw.encode('utf-8')) > resolve.MODEL_BYTES:
                            c.fail('lock.limit' if role == 'lock' else 'selection.limit', 'Serialized pinned control exceeds the 4 MiB model limit.', 4)
                        typed_files.append(dict(root=key, role=scope + '_' + role, before=before_raw, after=after_raw))
                        actions.append(dict(kind=role + '.write', status='planned', path=str(c.declaration_path(root, scope, home) if role == 'declaration' else resolve.lock_path(root, scope, home))))
            if register_only:
                expected = old_links
            elif operation == 'remove':
                # Uninstalling withdraws requested contributions without reconciling retained skills onto newly available adapters.
                expected = {relative: link for relative, link in expected.items() if relative in old_links}
            next_record['links'] = {}
            leaves = []
            for relative in sorted(set(old_links) | set(expected)):
                leaf = root / relative
                c.parents_safe(root, leaf)
                actual = link_value(leaf)
                leaves.append(dict(relative=relative, **actual))
                old = old_links.get(relative)
                wanted = expected.get(relative)
                if actual['type'] not in ('missing', 'symlink'):
                    c.fail('target.collision', 'A real or special entry occupies the target.', 4, path=str(leaf), existing_type=actual['type'])
                old_target = pinned.target(old, config, home) if old else None
                if old and normalized_link(leaf, old['link_text']) != old_target:
                    c.fail('state.invalid', 'Ownership value does not name the configured source.', path=str(leaf))
                if actual['type'] == 'symlink':
                    if old is None:
                        c.fail('target.unmanaged_link', 'A symlink has no ownership record; inspect explicit adoption.', 4, path=str(leaf))
                    if actual['link_text'] != old['link_text']:
                        c.fail('target.drift', 'Owned link changed since it was recorded.', 4, path=str(leaf))
                before = actual['link_text'] if actual['type'] == 'symlink' else None
                if wanted:
                    after_raw = old['link_text'] if old and normalized_link(leaf, old['link_text']) == pinned.target(wanted, config, home) else wanted['link_text']
                    next_record['links'][relative] = dict(wanted, link_text=after_raw)
                else:
                    after_raw = None
                recreate = (repair_links and before is not None and before == after_raw
                            and getattr(link_traversal_error(leaf), 'winerror', None) == WINERROR_UNTRUSTED_MOUNT_POINT)
                if before != after_raw or recreate:
                    entry = dict(root=key, relative=relative, skill=(wanted or old)['skill'], target=(wanted or old)['target'], before=before, after=after_raw)
                    kind = 'link.create' if after_raw else 'link.remove'
                    if recreate:
                        entry['recreate'] = True
                        kind = 'link.replace'
                    links.append(entry)
                    actions.append(dict(kind=kind, status='planned', path=str(leaf), skill=entry['skill'], target=entry['target'], source=after_raw))
            # Declared native roles follow the selected bindings; observation never touches the destinations.
            bindings, targets, coordinates = {}, {}, {}
            for link in next_record['links'].values():
                bindings.setdefault(link['skill'], set()).add(link['target'])
                if link['skill'] not in targets:
                    location = pinned.target(link, config, home)
                    if c.kind(location) == 'directory':
                        targets[link['skill']] = workflow.PackageView(root=location)
                    else:
                        # An absent store artifact is examined from its exact locked bytes, supplied or read from the approved
                        # cache without fetching, so a preview plans the roles and setup the materializing run binds (MASK-0111).
                        row = link['resolution']
                        payload = None if 'dev' in link else (payload_views or {}).get(resolve.payload_key(row)) or store.cached_payload(home, row, config)
                        targets[link['skill']] = None if payload is None else workflow.PackageView(root=location, payload=payload)
                        if payload is not None:
                            package_views[str(location)] = targets[link['skill']]
                    coordinates[link['skill']] = resolve.coordinate(link['resolution'])
            roles = workflow.requirements(root, scope, record, bindings, targets, coordinates=coordinates, staged=(staged_roles or {}).get(key), repair=repair_roles, profiles=workflow_profiles, profile_agent=workflow_agent)
            from mask_repair import retired_files as plan_retired
            retired = plan_retired(root, roles['reports'], repair_roles if retire_files is None else retire_files)
            retired_files.extend(retired)
            actions.extend(dict(kind='retired_file.remove', status='planned', path=str(root / entry['relative']), skill=entry['skill']) for entry in retired)
            if roles['owned']:
                next_record['native_roles'] = roles['owned']
            else:
                next_record.pop('native_roles', None)
            for entry in roles['writes']:
                role_files.append(entry)
                actions.append(dict(kind='native_role.write' if entry['after'] is not None else 'native_role.remove', status='planned', path=str(root / entry['relative']), skill=entry['skill'], target=entry['agent'], name=entry['name']))
            old_manifests = (record or {}).get('discovery_manifests', {})
            project_discovery = {}
            if register_only:
                next_manifests = copy.deepcopy(old_manifests)
            else:
                entries, missing = [], []
                if scope == 'project' and key not in unregister and key not in inactive:
                    entries, artifact_rows, live, excluded = project_discovery_entries(root, next_record, config, home)
                    check_project_discovery_development(root, live)
                    missing = list(missing_project_artifacts(root, artifact_rows))
                    for link, reason in excluded:
                        if bindings[link['skill']] == {ANTIGRAVITY.id}:
                            code, message = PROJECT_DISCOVERY_LIMITS[reason]
                            c.fail(code, message, 4, root=key, skill=link['skill'])
                        project_discovery[link['skill']] = reason
                wanted_manifests = {} if (key in unregister or key in inactive) else desired_discovery_manifests(root, scope, next_record, config, home, project_entries=entries)
                next_manifests = {}
                for relative in sorted(set(old_manifests) | set(wanted_manifests)):
                    path = root / relative
                    c.parents_safe(root, path)
                    observed = c.kind(path)
                    if observed not in ('missing', 'file'):
                        c.fail('target.collision', 'A non-file entry occupies the discovery manifest target.', 4, path=str(path), existing_type=observed)
                    before = c.read_text(path, 'manifest', missing=True)
                    old_item = old_manifests.get(relative)
                    wanted_item = wanted_manifests.get(relative)
                    if before is not None:
                        if old_item is None:
                            c.fail('target.collision', 'An unmanaged discovery manifest occupies the target; preserve it and inspect.', 4, path=str(path))
                        if workflow.sha256(before.encode('utf-8')) != old_item['sha256']:
                            c.fail('target.drift', 'An owned discovery manifest changed outside MASK; preserve it and inspect.', 4, path=str(path))
                    after_text = wanted_item['content'] if wanted_item is not None else None
                    if wanted_item is not None:
                        next_manifests[relative] = dict(agent=wanted_item['agent'], kind=wanted_item['kind'], sha256=wanted_item['sha256'])
                    if before != after_text or (old_item is not None and wanted_item is None):
                        meta = wanted_item or old_item
                        discovery_manifest_writes.append(dict(root=key, relative=relative, agent=meta['agent'], kind=meta['kind'], before=before, after=after_text))
                        actions.append(dict(kind='discovery_manifest.write' if after_text is not None else 'discovery_manifest.remove', status='planned', path=str(path), target=meta['agent'], manifest_kind=meta['kind']))
                    if scope == 'project' and relative == ANTIGRAVITY.skill_manifest_project and wanted_item is not None:
                        waiting = {item['resolution']['id'] for item in missing}
                        for skill, agents in bindings.items():
                            if ANTIGRAVITY.id in agents and skill not in project_discovery:
                                project_discovery[skill] = 'configured' if before == after_text and skill not in waiting else 'pending'
                for item in missing:
                    project_materializations.append(dict(root=key, **item))
                    actions.append(dict(kind='artifact.materialize', status='planned', path=item['path'],
                                        skill=item['resolution']['id'], target=ANTIGRAVITY.id))
            if next_manifests:
                next_record['discovery_manifests'] = next_manifests
            else:
                next_record.pop('discovery_manifests', None)
            released_roles.extend(dict(item, root=key) for item in roles['released'])
            workflow_reports.append(dict(root=key, scope=scope, skills=roles['reports'], complete=all(item['complete'] for item in roles['reports'])))
            for outcome in outcomes:
                if outcome['root'] != key:
                    continue
                if outcome['agent'] == ANTIGRAVITY.id and outcome['skill'] in project_discovery:
                    outcome['discovery'] = project_discovery[outcome['skill']]
                    if outcome['discovery'] != 'configured':
                        continue  # Ownership of a link alone does not provide project discovery.
                relative = adapters.relative(outcome['agent'], scope, outcome['skill']) if outcome.get('agent') in adapters.BY_ID else ''
                owned = next_record['links'].get(relative)
                if outcome['status'] == 'selected' and outcome.get('target_verified', False) and owned is not None and link_value(root / relative) == dict(type='symlink', link_text=owned['link_text']):
                    outcome['status'] = 'deployed'
            observations.append(dict(root=key, scope=scope, identity=binding, manifest=desired, manifest_path=str(manifest_path), manifest_bytes=c.digest(before_text.encode()) if before_text is not None else None, leaves=leaves))
            if operation == 'list':
                listing = next_record['links']
            c.set_consumer(after, root, None if key in unregister else next_record, scope)
            if len(actions) != action_start or next_record != record:
                drifted.add(key)
        except c.MaskError as error:
            drifted.add(key)
            blockers.append(error.as_dict())
    if after != state:
        actions.append(dict(kind='state.record', status='planned'))
        after['generation'] = state['generation'] + 1
    # No plan reads a checkout; the retired live-source facts keep the plan's shape and hash, always empty.
    source_data = dict(root=None, revision=None, dirty=None, fingerprint=c.digest({}))
    pinned_controls = dict(workspaces=pinned.observe(roots, state, home, user_root=user_root, blockers=blockers), config_text=c.read_text(home / 'config.json'), policy_text=c.read_text(home / 'integration.json', missing=True), selection_policy_text=selection.read_policy(home)[1], home_identity=c.identity(home)) if uses_pinned else None
    payload = dict(protocol=1, adapters=c.ADAPTERS, operation=operation, config=config, generation=state['generation'],
                   state=state, observations=observations, source=source_data, links=links, manifests=[],
                   register=sorted(register), unregister=sorted(unregister), keep_links=keep_links, register_only=register_only, inactive=sorted(inactive))
    if uses_pinned:
        payload.update(files=typed_files, pinned=pinned_controls)
    if role_files:
        # Only planned role effects bind the hash; an observation that merely differs in detail must not stale a reviewed plan.
        payload['native_roles'] = role_files
    if discovery_manifest_writes:
        payload['discovery_manifests'] = discovery_manifest_writes
    if project_materializations:
        payload['project_materializations'] = project_materializations
    if retired_files:
        payload['retired_files'] = retired_files
    development = pinned.development_observations(state, after, [str(root) for root in roots], config, operation) if uses_pinned else []
    if development:
        payload['development'] = development
    if profile_proposals:
        payload['profile_proposals'] = profile_proposals
    payload['selection_policy'] = policy_value
    shadowing = scope_shadowing(after, config, home, {str(root) for root in roots})
    result = dict(outcomes=outcomes, shadowing=shadowing, applicable=not blockers, blockers=blockers, plan_hash=c.digest(payload), source=source_data,
                projects=[entry for entry in observations if entry['scope'] == 'project'],
                users=[entry for entry in observations if entry['scope'] == 'user'], actions=actions, would_change=bool(actions),
                intent=dict(operation=operation, selected=[str(root) for root in roots], links=links, manifests=[],
                            before_state=state, after_state=after, config=config))
    if operation == 'list':
        result['listing'] = listing
    if operation == 'ensure.check':
        observed = {row['root'] for row in pinned_controls['workspaces']} if pinned_controls else set()
        result['drifted_roots'] = sorted(drifted | {str(root) for root in roots if str(root) not in observed})
    if uses_pinned:
        result['intent'].update(files=typed_files, pinned=pinned_controls)
    if workflow_reports:
        result.update(workflow_readiness=workflow_reports, released_roles=released_roles)
    if package_views:
        result['package_views'] = package_views  # For setup proposals only; public_plan never publishes it.
    if role_files:
        result['intent']['native_roles'] = role_files
    if discovery_manifest_writes:
        result['intent']['discovery_manifests'] = discovery_manifest_writes
    if retired_files:
        result['intent']['retired_files'] = retired_files
    if development or operation == 'source.dev-link':
        result['intent']['development'] = development
    return result


def scope_shadowing(state, config, home, selected):
    """Report owned/proposed discovery-name overlap without predicting host precedence."""
    user = state.get('user')
    if user is None:
        return []
    edges = {}
    for key, record in c.consumer_records(state).items():
        root = Path(key)
        scope = c.consumer_scope(state, root)
        try:
            c.registered_root(root, record, scope)
            for relative, link in record['links'].items():
                leaf = root / relative
                c.parents_safe(root, leaf)
                target = pinned.target(link, config, home)
                observed = (link_value(leaf) == dict(type='symlink', link_text=link['link_text'])
                            and normalized_link(leaf, link['link_text']) == target and c.kind(target) == 'directory')
                if not observed and key not in selected:
                    continue
                row = link.get('resolution')
                edge = dict(root=key, scope=scope, agent=link['target'], name=link['skill'], path=str(leaf),
                            coordinate=resolve.coordinate(row) if row else None,
                            payload_digest=row['payload_digest'] if row else None,
                            status='observed' if observed else 'planned')
                edges.setdefault((link['target'], link['skill']), []).append((str(target), edge))
        except c.MaskError:
            # An unavailable unrelated consumer is not evidence of an actual overlap.
            continue
    result = []
    for (agent, name), rows in sorted(edges.items()):
        users = [row for row in rows if row[1]['scope'] == 'user']
        projects = [row for row in rows if row[1]['scope'] == 'project']
        for personal_target, personal in users:
            for project_target, project in projects:
                if personal['root'] in selected or project['root'] in selected:
                    # An overlap whose scopes resolve to one directory stays observable, but precedence
                    # cannot change which bytes a host would load, so it raises no warning.
                    result.append(dict(agent=agent, name=name, user=personal, project=project,
                                       same_target=personal_target == project_target,
                                       host_precedence='not_assumed', host_load='not_verified'))
    return result


def released_message(reason):
    """A deleted managed role is gone, so it must not be reported as preserved."""
    if reason.startswith('deleted'):
        return 'A managed native role file was deleted outside MASK; it is no longer managed.'
    return 'A managed native role file changed outside MASK; it is preserved and no longer managed.'


def shadow_warnings(rows):
    return [dict(code='target.scope_shadowing', message='User and project discovery names overlap; host precedence is not assumed.', **row)
            for row in rows if not row['same_target']]


def public_plan(planned, output):
    output['data'] = {key: value for key, value in planned.items() if key not in ('intent', 'actions', 'would_change', 'released_roles', 'package_views')}
    output['actions'] = planned['actions']
    output['would_change'] = planned['would_change']
    output['warnings'].extend(shadow_warnings(planned.get('shadowing', [])))
    for item in planned.get('released_roles', []):
        output['warnings'].append(dict(code='native_role.released', message=released_message(item['reason']), **item))
    for row in planned.get('outcomes', []):
        if row['status'] == 'overridden':
            output['warnings'].append(dict(code='compatibility.local_override', message=row['reason'], coordinate=row['coordinate'], root=row['root'], agent=row['agent']))
        if row.get('discovery') in PROJECT_DISCOVERY_LIMITS:
            code, message = PROJECT_DISCOVERY_LIMITS[row['discovery']]
            output['warnings'].append(dict(code=code, message=message, coordinate=row['coordinate'], root=row['root'], agent=row['agent']))
    if not planned['projects'] and not planned.get('users') and not planned['blockers']:
        output['warnings'].append(dict(code='project.empty_registry', message='No registered projects selected.'))


def ensure_applicable(planned, expected=None):
    if expected is not None and expected != planned['plan_hash']:
        c.fail('plan.stale', 'Plan inputs changed; inspect and preview again.', 4)
    if planned['blockers']:
        first = planned['blockers'][0]
        raise c.MaskError(first['code'], first['message'], 4, details=first['details'])


def checkpoint(label):
    """Internal failure-injection boundary used by local tests."""


def required_directories(intent):
    directories = set()
    for entry in intent['links']:
        if entry['after'] is not None:
            root = Path(entry['root'])
            leaf = root / entry['relative']
            for parent in (leaf.parent.parent, leaf.parent):
                if c.kind(parent) == 'missing':
                    directories.add(str(parent))
    for entry in intent.get('discovery_manifests', []):
        if entry['after'] is not None:
            for parent in manifest_ancestors(entry['root'], entry['relative']):
                if c.kind(parent) == 'missing':
                    directories.add(str(parent))
    directories.update(workflow.role_directories(intent))
    from mask_ensure import workflow_lock
    for entry in intent.get('controls', {}).get('reused_roles', []):
        path = Path(entry['root']) / workflow_lock(entry['coordinate'])
        directories.update(str(parent) for parent in (path.parent, path.parent.parent, path.parent.parent.parent)
                           if c.kind(parent) == 'missing')
    return sorted(directories)


def make_pending(planned, home):
    import uuid
    intent = copy.deepcopy(planned['intent'])
    version = max(intent['before_state']['schema_version'], intent['after_state']['schema_version'])
    if any(key in intent for key in ('controls', 'selection_change', 'native_roles', 'discovery_manifests', 'retired_files')):
        version = 3
    intent.update(schema_version=version, transaction_id=str(uuid.uuid4()), phase='prepared',
                  base_generation=intent['before_state']['generation'],
                  before_state_text=c.read_text(home / 'state.json', 'state', missing=True),
                  after_state_text=c.text_json(intent['after_state']),
                  directories=required_directories(intent))
    return intent


def validate_pending(pending, home):
    import mask_selection as selection
    c.fields(pending, ('schema_version', 'transaction_id', 'phase', 'operation', 'base_generation', 'selected',
                      'links', 'manifests', 'before_state', 'after_state', 'config', 'before_state_text', 'after_state_text', 'directories'),
             ('git', 'launcher', 'controls', 'files', 'pinned', 'development', 'selection_change', 'native_roles', 'discovery_manifests', 'setup', 'retired_files', 'fleet'), 'recovery', versions=(1, 2, 3))
    if pending['operation'] not in {'selection-policy.set', 'selection-policy.clear', 'compatibility.override', 'compatibility.clear', 'project.set-agents', 'user.set-agents', 'source.dev-link', 'ensure', 'ensure.deactivate', 'apply', 'project.register', 'project.unregister', 'project.set-targets', 'user.register', 'user.unregister', 'user.set-targets', 'upgrade', 'update', 'self.install', 'self.uninstall', 'install', 'remove', 'profile.subscribe', 'profile.unsubscribe'}:
        c.fail('recovery.conflict', 'Unknown pending operation.', 8)
    if pending['operation'].startswith('ensure') and pending['schema_version'] != 3:
        c.fail('recovery.conflict', 'Readiness requires v3 control observations.', 8)
    if 'files' in pending and not isinstance(pending['files'], list):
        c.fail('recovery.conflict', 'Typed pending files must be a list.', 8)
    for field in ('selected', 'links', 'manifests', 'directories'):
        if not isinstance(pending[field], list):
            c.fail('recovery.conflict', 'Invalid pending collection.', 8)
    if any(not isinstance(item, str) for item in pending['selected'] + pending['directories']) or any(not isinstance(item, dict) for item in pending['links'] + pending['manifests'] + pending.get('files', [])):
        c.fail('recovery.conflict', 'Invalid pending collection item.', 8)
    if not isinstance(pending['transaction_id'], str) or pending['phase'] not in ('prepared', 'git_started', 'git_advanced'):
        c.fail('recovery.conflict', 'Invalid pending transaction identity or phase.', 8)
    if 'git' in pending:
        from mask_git import validate_git_intent
        validate_git_intent(pending['git'], Path(__file__).resolve().parent)
    before, after = c.state(pending['before_state']), c.state(pending['after_state'])
    if pending['schema_version'] != (3 if any(key in pending for key in ('controls', 'selection_change', 'native_roles', 'discovery_manifests', 'retired_files')) else max(before['schema_version'], after['schema_version'])):
        c.fail('recovery.conflict', 'Journal version disagrees with its states.', 8)
    if before['schema_version'] != after['schema_version'] and not (pending['operation'] in ('user.register', 'install') and before['schema_version'] == 1 and after['schema_version'] == 2 and before.get('user') is None and after.get('user') is not None) and not (before['schema_version'] < 3 and after['schema_version'] == 3 and 'pinned' in pending):
        c.fail('recovery.conflict', 'Only user registration may upgrade the state schema.', 8)
    before_records, after_records = c.consumer_records(before), c.consumer_records(after)
    if type(pending['base_generation']) is not int or pending['base_generation'] != before['generation'] or after['generation'] not in (before['generation'], before['generation'] + 1):
        c.fail('recovery.conflict', 'Invalid pending generation.', 8)
    current_config = c.read_json(home / 'config.json', default={})
    if pending['config'] is None:
        if pending['operation'] not in ('self.install', 'self.uninstall', 'update') or current_config:
            c.fail('recovery.conflict', 'Unexpected missing machine configuration.', 8)
    elif c.config(pending['config']) != c.config(current_config):
        c.fail('recovery.conflict', 'Machine configuration changed since the pending operation.', 8)
    if not isinstance(pending['selected'], list) or len(set(pending['selected'])) != len(pending['selected']):
        c.fail('recovery.conflict', 'Invalid pending project selection.', 8)
    selected = set(pending['selected'])
    if 'pinned' not in pending:
        for root in selected:
            old, new = before_records.get(root), after_records.get(root)
            if not (pinned.is_pinned(old) or pinned.is_pinned(new)):
                continue
            # Keep-links unregister only abandons ownership; it has no root effects.
            abandoned = (pinned.is_pinned(old) and new is None
                         and pending['operation'] == c.consumer_scope(before, root) + '.unregister'
                         and not any(entry.get('root') == root for entry in pending['links'] + pending['manifests'] + pending.get('files', []))
                         and not any(name in pending for name in ('git', 'launcher', 'controls')))
            if not abandoned:
                c.fail('recovery.conflict', 'Selected pinned ownership requires pinned journal observations.', 8)
    needs_development = any(record.get('dev_links') for state in (before, after) for root, record in c.consumer_records(state).items() if root in selected) and 'pinned' in pending
    if 'development' in pending or pending['operation'] == 'source.dev-link' or needs_development:
        pinned.validate_development(pending, home)
    needs_selection_change = pending['operation'] in {'selection-policy.set', 'selection-policy.clear', 'compatibility.override', 'compatibility.clear', 'project.set-agents', 'user.set-agents'} or pending['operation'] in {'project.set-targets', 'user.set-targets'} and any(pinned.is_pinned(before_records.get(root)) for root in selected)
    if 'selection_change' in pending or needs_selection_change:
        try:
            selection.validate_change(pending, home)
        except c.MaskError as error:
            c.fail('recovery.conflict', 'Invalid selection authority transition.', 8, cause=error.as_dict())
    if 'controls' in pending:
        from mask_ensure import validate_controls
        validate_controls(pending, home)
    if 'pinned' in pending:
        if pending['schema_version'] != 3 or not isinstance(pending.get('files'), list):
            c.fail('recovery.conflict', 'Pinned journals require typed files and version 3.', 8)
        pinned.validate_observations(pending, home)
    elif 'files' in pending or max(before['schema_version'], after['schema_version']) < 3 and pending['schema_version'] == 3 and 'controls' not in pending and 'native_roles' not in pending and 'discovery_manifests' not in pending:
        c.fail('recovery.conflict', 'Unexpected journal extension.', 8)
    if 'native_roles' in pending:
        if not isinstance(pending['native_roles'], list) or not pending['native_roles'] or any(not isinstance(item, dict) for item in pending['native_roles']):
            c.fail('recovery.conflict', 'Typed native role journal entries must be a nonempty list.', 8)
        workflow.validate_pending_roles(pending, before, after)
    manifest_keys = set()
    if 'discovery_manifests' in pending:
        if not isinstance(pending['discovery_manifests'], list) or not pending['discovery_manifests'] or any(not isinstance(item, dict) for item in pending['discovery_manifests']):
            c.fail('recovery.conflict', 'Discovery manifest journal entries must be a nonempty list.', 8)
        for entry in pending['discovery_manifests']:
            c.fields(entry, ('root', 'relative', 'agent', 'kind', 'before', 'after'), family='recovery')
            if entry['root'] not in selected or entry['agent'] not in adapters.BY_ID or entry['kind'] not in ('skills', 'agents'):
                c.fail('recovery.conflict', 'Unsafe pending discovery manifest target.', 8)
            entry_scope = c.consumer_scope(before if entry['root'] in before_records else after, entry['root'])
            if entry['relative'] != adapters.BY_ID[entry['agent']].manifest_path(entry_scope, entry['kind']):
                c.fail('recovery.conflict', 'Unsafe pending discovery manifest path.', 8)
            mkey = (entry['root'], entry['relative'])
            if mkey in manifest_keys:
                c.fail('recovery.conflict', 'Duplicate pending discovery manifest transition.', 8)
            manifest_keys.add(mkey)
            for side, state in (('before', before), ('after', after)):
                raw = entry[side]
                if raw is not None and not isinstance(raw, str):
                    c.fail('recovery.conflict', 'Invalid pending discovery manifest bytes.', 8)
                owned = c.consumer_records(state).get(entry['root'], {}).get('discovery_manifests', {}).get(entry['relative'])
                if raw is not None:
                    if not owned or owned['agent'] != entry['agent'] or owned['kind'] != entry['kind'] or owned['sha256'] != workflow.sha256(raw.encode('utf-8')):
                        c.fail('recovery.conflict', 'Pending discovery manifest disagrees with ownership state.', 8)
                elif side == 'after' and owned is not None:
                    c.fail('recovery.conflict', 'Pending discovery manifest omits its desired ownership target.', 8)
            if entry['before'] is None and entry['after'] is None:
                old_owned = (before_records.get(entry['root']) or {}).get('discovery_manifests', {}).get(entry['relative'])
                new_owned = (after_records.get(entry['root']) or {}).get('discovery_manifests', {}).get(entry['relative'])
                if not old_owned or new_owned is not None or old_owned['agent'] != entry['agent'] or old_owned['kind'] != entry['kind']:
                    c.fail('recovery.conflict', 'Pending discovery manifest release requires retiring existing ownership.', 8)
    for root in selected:
        old_dm = (before_records.get(root) or {}).get('discovery_manifests', {})
        new_dm = (after_records.get(root) or {}).get('discovery_manifests', {})
        for relative in old_dm.keys() | new_dm.keys():
            if old_dm.get(relative) != new_dm.get(relative) and (root, relative) not in manifest_keys:
                if not (pending['operation'] == c.consumer_scope(before, root) + '.unregister' and after_records.get(root) is None and not pending['links'] and not pending.get('discovery_manifests')):
                    c.fail('recovery.conflict', 'Journal omits an owned discovery manifest transition.', 8)
    if 'setup' in pending:
        from mask_setup import validate_journal
        validate_journal(pending)
    if 'retired_files' in pending:
        from mask_repair import validate_retired
        validate_retired(pending)
    if not selected <= before_records.keys() | after_records.keys():
        c.fail('recovery.conflict', 'Pending project is absent from recorded registry.', 8)
    if 'launcher' in pending:
        from mask_install import validate_launcher_intent
        validate_launcher_intent(pending)
    elif before['launchers'] != after['launchers']:
        c.fail('recovery.conflict', 'Link operations cannot change launcher ownership.', 8)
    for root in before_records.keys() | after_records.keys():
        if root in before_records and root in after_records:
            if c.consumer_scope(before, root) != c.consumer_scope(after, root):
                c.fail('recovery.conflict', 'A journal cannot change a consumer scope.', 8)
            if before_records[root]['root_identity'] != after_records[root]['root_identity']:
                c.fail('recovery.conflict', 'An ordinary journal cannot change registered directory identity.', 8)
        if root not in selected and before_records.get(root) != after_records.get(root):
            c.fail('recovery.conflict', 'Pending state changes an unselected project.', 8)
    previous_user, next_user = before.get('user') or {}, after.get('user') or {}
    old_profiles, new_profiles = previous_user.get('profiles', {}), next_user.get('profiles', {})
    if pending['operation'] in ('profile.subscribe', 'profile.unsubscribe'):
        changed_profiles = {name for name in old_profiles.keys() | new_profiles.keys() if old_profiles.get(name) != new_profiles.get(name)}
        subscribing = pending['operation'] == 'profile.subscribe'
        if selected != {next_user.get('root')} or len(changed_profiles) != 1 or any((name in new_profiles) != subscribing for name in changed_profiles):
            c.fail('recovery.conflict', 'Profile policy transitions must affect one named personal subscription.', 8)
        if previous_user and pending['files']:
            c.fail('recovery.conflict', 'Profile subscriptions cannot change existing local selection controls.', 8)
        selection.validate_after_links(pending, home, selection.read_policy(home)[0])
    elif old_profiles != new_profiles and 'fleet' not in pending and not (pending['operation'] == 'user.unregister' and not next_user):
        c.fail('recovery.conflict', 'Unrelated operations cannot change personal subscription policy.', 8)
    allowed_directories = {str(Path(pending['launcher']['path']).parent)} if 'launcher' in pending else set()
    for key in selected:
        record = before_records.get(key) or after_records[key]
        # Explicit keep-links may abandon an unavailable root without effects.
        touches = any(entry.get('root') == key for entry in pending['links'] + pending['manifests'] + pending.get('files', []) + pending.get('discovery_manifests', []))
        if touches or pending['operation'] in ('project.register', 'user.register', 'ensure', 'ensure.deactivate'):
            selected_state = before if key in before_records else after
            c.registered_root(Path(key), record, c.consumer_scope(selected_state, key))
        selected_state = before if key in before_records else after
        for adapter in adapters.paths(c.consumer_scope(selected_state, key)).values():
            allowed_directories.update((str(Path(key) / Path(adapter).parent), str(Path(key) / adapter)))
        for _, _, rel in adapters.manifest_paths(c.consumer_scope(selected_state, key)):
            allowed_directories.update(str(parent) for parent in manifest_ancestors(key, rel))
        allowed_directories.update(workflow.allowed_directories(key, c.consumer_scope(selected_state, key)))
        from mask_ensure import workflow_lock
        for entry in pending.get('controls', {}).get('reused_roles', []):
            if entry['root'] == key:
                path = Path(key) / workflow_lock(entry['coordinate'])
                allowed_directories.update(str(parent) for parent in (path.parent, path.parent.parent, path.parent.parent.parent))
    if not isinstance(pending['directories'], list) or not set(pending['directories']) <= allowed_directories:
        c.fail('recovery.conflict', 'Unsafe pending directory intent.', 8)
    link_keys = set()
    for entry in pending['links']:
        c.fields(entry, ('root', 'relative', 'skill', 'target', 'before', 'after'), ('recreate',), family='recovery')
        if 'recreate' in entry and (entry['recreate'] is not True or entry['before'] is None or
                                    entry['before'] != entry['after'] or pending['operation'] != 'ensure' or
                                    'pinned' not in pending):
            c.fail('recovery.conflict', 'Invalid owned link recreation intent.', 8)
        c.skill_id(entry['skill'])
        if entry['root'] not in selected or entry['target'] not in c.ADAPTERS or entry['relative'] != adapters.relative(entry['target'], c.consumer_scope(before if entry['root'] in before_records else after, entry['root']), entry['skill']):
            c.fail('recovery.conflict', 'Unsafe pending link path.', 8)
        leaf = Path(entry['root']) / entry['relative']
        key = (entry['root'], entry['relative'])
        if key in link_keys:
            c.fail('recovery.conflict', 'Duplicate pending link transition.', 8)
        link_keys.add(key)
        for side, state in (('before', before), ('after', after)):
            consumer = c.consumer_records(state).get(entry['root'], {})
            record = consumer.get('links', {}).get(entry['relative'])
            raw = entry[side]
            if raw is not None and (not record or not isinstance(raw, str) or record['link_text'] != raw):
                c.fail('recovery.conflict', 'Pending link disagrees with ownership state.', 8)
            if raw is not None and normalized_link(leaf, raw) != pinned.target(record, pending['config'], home):
                c.fail('recovery.conflict', 'Pending link disagrees with ownership state.', 8)
            if entry.get('recreate') and (not record.get('resolution') or 'dev' in record):
                c.fail('recovery.conflict', 'Link recreation requires an owned pinned payload.', 8)
            if side == 'after' and raw != (record['link_text'] if record else None):
                c.fail('recovery.conflict', 'Pending link omits its desired ownership target.', 8)
    for root in selected:
        old, new = before_records.get(root), after_records.get(root)
        if not (pinned.is_pinned(old) or pinned.is_pinned(new)) or 'pinned' not in pending:
            continue
        old_links, new_links = (old or {}).get('links', {}), (new or {}).get('links', {})
        for relative in old_links.keys() | new_links.keys():
            if old_links.get(relative, {}).get('link_text') != new_links.get(relative, {}).get('link_text') and (root, relative) not in link_keys:
                c.fail('recovery.conflict', 'Pinned journal omits an owned link transition.', 8)
    for entry in pending['manifests']:
        c.fields(entry, ('root', 'before', 'after'), family='recovery')
        if entry['root'] not in selected:
            c.fail('recovery.conflict', 'Unselected manifest intent.', 8)
        for side in ('before', 'after'):
            if not isinstance(entry[side], str):
                c.fail('recovery.conflict', 'Invalid pending manifest bytes.', 8)
            c.selection_manifest(c.parse_json(entry[side], 'manifest'))
    for side, expected in (('before', before), ('after', after)):
        text = pending[side + '_state_text']
        if text is None and side == 'before' and expected == c.empty_state():
            continue
        if not isinstance(text, str) or c.state(c.parse_json(text, 'state')) != expected:
            c.fail('recovery.conflict', 'Pending state text disagrees with intent.', 8)
    if 'fleet' in pending:
        import mask_fleet_journal
        try:
            mask_fleet_journal.validate_journal(pending)
            if 'contribution' in pending['fleet']['before']:
                selection.validate_after_links(pending, home, selection.read_policy(home)[0])
        except c.MaskError as error:
            c.fail('recovery.conflict', 'Invalid fleet receipt journal binding.', 8, cause=error.as_dict())
    return pending


def pending_manifest_path(pending, entry, home):
    root = entry['root']
    selected_state = pending['before_state'] if root in c.consumer_records(pending['before_state']) else pending['after_state']
    return c.declaration_path(root, c.consumer_scope(selected_state, root), home)


def check_current(pending, home, *, side='after'):
    """Preflight every recoverable before/after state before any recovery effect."""
    validate_pending(pending, home)
    if 'fleet' in pending:
        import mask_fleet_journal
        mask_fleet_journal.check_journal(home, pending)
    if 'development' in pending:
        pinned.check_development(pending, side=side)
    if 'pinned' in pending:
        pinned.check_observations(pending, home, side=side)
        pinned.verify_transition(pending, home)
    if 'controls' in pending:
        from mask_ensure import check_controls, check_reused_roles
        check_controls(pending, home, side=side)
        check_reused_roles(pending, home)
    if 'launcher' in pending:
        from mask_install import check_launcher
        check_launcher(pending)
    for entry in pending['links']:
        leaf = Path(entry['root']) / entry['relative']
        c.parents_safe(Path(entry['root']), leaf)
        actual = link_value(leaf)
        if not recoverable_link(actual, entry):
            c.fail('recovery.conflict', 'A pending link was replaced or edited.', 8, path=str(leaf))
    for entry in pending['manifests']:
        path = pending_manifest_path(pending, entry, home)
        if c.read_text(path, 'manifest') not in (entry['before'], entry['after']):
            c.fail('recovery.conflict', 'A pending manifest was edited.', 8, path=str(path))
    for entry in pending.get('files', []):
        if c.read_text(pinned.file_path(entry, home), missing=True) not in (entry['before'], entry['after']):
            c.fail('recovery.conflict', 'A typed pending control was edited.', 8)
    workflow.check_roles(pending)
    for entry in pending.get('discovery_manifests', []):
        path = Path(entry['root']) / entry['relative']
        c.parents_safe(Path(entry['root']), path)
        if c.kind(path) not in ('missing', 'file'):
            c.fail('recovery.conflict', 'A pending discovery manifest was replaced by a non-file.', 8, path=str(path))
        if c.read_text(path, 'recovery', missing=True) not in (entry['before'], entry['after']):
            c.fail('recovery.conflict', 'A pending discovery manifest was edited.', 8, path=str(path))
    from mask_repair import check_retired
    check_retired(pending)
    if 'setup' in pending:
        from mask_setup import check_journal
        check_journal(pending)
    actual = c.read_text(home / 'state.json', 'state', missing=True)
    if actual not in (pending['before_state_text'], pending['after_state_text']):
        c.fail('recovery.conflict', 'Registry changed after the pending operation.', 8)
    if side == 'after':
        try:
            return project_discovery_preflight(pending, home)
        except c.MaskError as error:
            if error.code == 'recovery.conflict':
                raise
            c.fail('recovery.conflict', 'A pending Antigravity discovery target failed verification.', 8, cause=error.as_dict())
    return []


def recoverable_link(actual, entry):
    # A scheduled replacement may stop after unlink and before symlink creation.
    return (actual['type'] in ('missing', 'symlink')
            and (actual['link_text'] in (entry['before'], entry['after'])
                 or actual['type'] == 'missing' and (entry['before'] != entry['after'] or entry.get('recreate'))))


def set_link(entry, side, *, inject=False):
    root = Path(entry['root'])
    leaf = root / entry['relative']
    c.parents_safe(root, leaf)
    actual = link_value(leaf)
    wanted = entry[side]
    if not recoverable_link(actual, entry):
        c.fail('recovery.conflict', 'Link precondition changed immediately before effect.', 8, path=str(leaf))
    recreate = side == 'after' and entry.get('recreate')
    if actual['link_text'] == wanted:
        error = link_traversal_error(leaf) if recreate else None
        if error is None:
            return
        if getattr(error, 'winerror', None) != WINERROR_UNTRUSTED_MOUNT_POINT:
            raise error
    if actual['type'] == 'symlink':
        leaf.unlink()
        if inject:
            checkpoint('link_unlinked')
    if wanted is not None:
        leaf.parent.mkdir(parents=True, exist_ok=True)
        c.parents_safe(root, leaf)
        if c.kind(leaf) != 'missing':
            c.fail('target.collision', 'Target appeared before link creation.', 4, path=str(leaf))
        try:
            leaf.symlink_to(wanted, target_is_directory=True)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                c.fail('target.symlink_unsupported', 'Native Windows directory symlink privileges are required.', 5)
            raise
        if recreate:
            error = link_traversal_error(leaf)
            if getattr(error, 'winerror', None) == WINERROR_UNTRUSTED_MOUNT_POINT:
                c.fail('target.untrusted_mount_point', 'Windows still refuses to follow the recreated skill link.', 5, path=str(leaf))
            if error is not None:
                raise error


def retained_link_repairs(pending):
    """Rollback restores the recorded target, so successful same-target repairs can remain readable."""
    retained = []
    for entry in pending['links']:
        if entry.get('recreate'):
            leaf = Path(entry['root']) / entry['relative']
            if link_traversal_error(leaf) is None:
                retained.append(str(leaf))
    return retained


def restore(pending, home, side, *, inject=False, project_artifacts=None):
    import mask_store as store
    missing = check_current(pending, home, side=side)
    if side == 'after':
        for root, row in missing:
            observation = {}
            if project_artifacts is not None:
                project_artifacts.append(observation)
            store.materialize(root, row, store.verify(home, row, as_payload=True), effects=observation,
                              store_path=ANTIGRAVITY.project_skill_store)
        from mask_repair import save_backups
        save_backups(pending, home)
    if 'launcher' in pending:
        from mask_install import restore_launcher
        restore_launcher(pending, side)
        if inject:
            checkpoint('launcher')
    entries = pending['links'] if side == 'after' else reversed(pending['links'])
    for entry in entries:
        if 'development' in pending:
            pinned.check_development(pending, side=side)
        if 'pinned' in pending:
            pinned.check_observations(pending, home, affected=entry['root'], side=side)
            pinned.verify_transition(pending, home, entry)
        if 'controls' in pending:
            from mask_ensure import check_controls
            check_controls(pending, home, side=side)
        set_link(entry, side, inject=inject)
        if inject:
            checkpoint('link')
    for entry in pending['manifests']:
        path = pending_manifest_path(pending, entry, home)
        actual = c.read_text(path, 'manifest')
        if actual not in (entry['before'], entry['after']):
            c.fail('recovery.conflict', 'Manifest changed immediately before replacement.', 8)
        c.atomic_text(path, entry[side], actual)
        if inject:
            checkpoint('manifest')
    for entry in pending.get('files', []):
        affected = entry['root'] if entry['role'] not in ('selection_policy', 'machine_config') else None
        pinned.check_observations(pending, home, affected=affected, side=side)
        path = pinned.file_path(entry, home)
        actual = c.read_text(path, missing=True)
        if actual not in (entry['before'], entry['after']):
            c.fail('recovery.conflict', 'Typed control changed before replacement.', 8)
        wanted = entry[side]
        if wanted is None:
            if actual is not None:
                path.unlink()
        else:
            c.atomic_text(path, wanted, actual)
        if inject:
            checkpoint('selection_policy' if entry['role'] == 'selection_policy' else 'config' if entry['role'] == 'machine_config' else 'lock' if entry['role'].endswith('_lock') else 'manifest')
    for entry in (pending.get('native_roles', []) if side == 'after' else reversed(pending.get('native_roles', []))):
        workflow.set_role(entry, side)
        if inject:
            checkpoint('native_role')
    for entry in (pending.get('discovery_manifests', []) if side == 'after' else reversed(pending.get('discovery_manifests', []))):
        path = Path(entry['root']) / entry['relative']
        c.parents_safe(Path(entry['root']), path)
        actual = c.read_text(path, 'recovery', missing=True)
        if actual not in (entry['before'], entry['after']):
            c.fail('recovery.conflict', 'Discovery manifest changed immediately before replacement.', 8, path=str(path))
        wanted = entry[side]
        if wanted is None:
            if actual is not None:
                path.unlink()
        else:
            c.atomic_text(path, wanted, actual)
        if inject:
            checkpoint('discovery_manifest')
    if 'setup' in pending:
        from mask_setup import restore_journal
        restore_journal(pending, side)
        if inject:
            checkpoint('native_role_lock')
    if pending.get('controls', {}).get('reused_roles'):
        from mask_ensure import check_reused_roles
        from mask_role_reuse import restore_pending
        restore_pending(check_reused_roles(pending, home), side)
        if inject:
            checkpoint('native_role_lock')
    from mask_repair import restore_retired
    restore_retired(pending, side)
    if inject and pending.get('retired_files'):
        checkpoint('retired_file')
    if side == 'after' and 'pinned' in pending:
        for root, record in c.consumer_records(pending['after_state']).items():
            if root not in pending['selected'] or not pinned.is_pinned(record):
                continue
            for relative, link in record['links'].items():
                leaf = Path(root) / relative
                c.parents_safe(Path(root), leaf)
                if link_value(leaf) != dict(type='symlink', link_text=link['link_text']):
                    c.fail('recovery.conflict', 'Pinned after ownership is not present on disk.', 8, path=str(leaf))
    if 'controls' in pending:
        from mask_ensure import restore_controls
        restore_controls(pending, home, side)
    check_final_controls(pending, home, side)
    text = pending[side + '_state_text']
    path = home / 'state.json'
    if text is not None:
        actual = c.read_text(path, 'state', missing=True)
        if actual not in (pending['before_state_text'], pending['after_state_text']):
            c.fail('recovery.conflict', 'Registry changed immediately before replacement.', 8)
        c.atomic_text(path, text, actual)
    elif c.kind(path) != 'missing':
        # Only remove the newly created regular registry with exact after bytes.
        if c.read_text(path, 'state') != pending['after_state_text']:
            c.fail('recovery.conflict', 'Registry changed before rollback.', 8)
        path.unlink()
    if inject:
        checkpoint('state')
    if 'fleet' in pending:
        import mask_fleet_journal
        mask_fleet_journal.restore_journal(home, pending, side)
        if inject:
            checkpoint('fleet-receipt')


def check_final_controls(pending, home, side):
    if 'pinned' not in pending:
        return
    pinned.check_observations(pending, home, side=side)
    for entry in pending.get('files', []):
        if c.read_text(pinned.file_path(entry, home), missing=True) != entry[side]:
            c.fail('recovery.conflict', 'Final typed control bytes differ from the selected transaction side.', 8)


def clear_pending(home, pending, side='after'):
    check_final_controls(pending, home, side)
    if 'fleet' in pending:
        import mask_fleet_journal
        if mask_fleet_journal.check_journal(home, pending) != mask_fleet_journal.journal_record(pending, side):
            c.fail('recovery.conflict', 'Fleet receipt is not committed for the recovered side.', 8)
    path = home / 'pending.json'
    if c.read_json(path, 'recovery') != pending:
        c.fail('recovery.conflict', 'Pending journal changed before cleanup.', 8)
    path.unlink()
    if 'setup' in pending:
        from mask_setup import discard_stage
        discard_stage(home, pending)


def failure_detail(error):
    """Keep actionable failure facts without dumping arbitrary exception text or payloads."""
    if isinstance(error, c.MaskError):
        return dict(code=error.code, message=str(error), details=error.details)
    if isinstance(error, OSError):
        return dict(code='filesystem.failed', message=error.strerror or 'Filesystem operation failed',
                    details={key: value for key, value in dict(errno=error.errno, path=error.filename).items() if value is not None})
    return dict(code='invocation.interrupted' if isinstance(error, KeyboardInterrupt) else 'internal.invariant',
                message='Interrupted' if isinstance(error, KeyboardInterrupt) else 'An internal operation failed', details={})


def execute(planned, home, output, *, pending=None):
    ensure_applicable(planned)
    if not planned['would_change'] and pending is None:
        return
    pending = pending or make_pending(planned, home)
    validate_pending(pending, home)
    journaled = c.kind(home / 'pending.json') != 'missing'
    if not journaled and 'pinned' in pending:
        # Recovery verifies both artifact sides (RFC-MASK-0008); one that cannot be verified refuses typed before any journal exists.
        pinned.verify_transition(pending, home, journaled=False)
    from mask_repair import backup_records
    backups = backup_records(pending, home)
    if backups:
        output['data'].setdefault('backups', []).extend(backups)
    if not journaled:
        c.atomic_text(home / 'pending.json', c.text_json(pending), None)
    checkpoint('intent')
    project_artifacts = []
    try:
        restore(pending, home, 'after', inject=True, project_artifacts=project_artifacts)
        clear_pending(home, pending)
        output.update(changed=planned['would_change'], transaction='committed')
        for action in output['actions']:
            action['status'] = 'applied'
        for entry in output['data'].get('workflow_readiness', []):
            for report in entry['skills']:
                for row in report['roles']:
                    if row.get('action') in ('create', 'update'):
                        row.update(state='ok', ownership='package-managed', observed_sha256=row['expected_sha256'], deployed=True)
                removed = {(item['root'], item['relative']) for item in pending.get('retired_files', [])}
                for row in report.get('retired_files', []):
                    if (entry['root'], row['path']) in removed:
                        row.update(state='removed')
        for outcome in output['data'].get('outcomes', []):
            if outcome['status'] not in ('selected', 'overridden') or outcome.get('discovery') in PROJECT_DISCOVERY_LIMITS:
                continue
            record = c.consumer_records(pending['after_state']).get(outcome['root'], {})
            relative = adapters.relative(outcome['agent'], outcome['scope'], outcome['skill'])
            owned = record.get('links', {}).get(relative)
            if owned is not None and link_value(Path(outcome['root']) / relative) == dict(type='symlink', link_text=owned['link_text']):
                if outcome.get('discovery') == 'pending':
                    outcome['discovery'] = 'configured'
                outcome['deployed'] = True
                outcome['target_verified'] = True
                if outcome['status'] == 'selected':
                    outcome['status'] = 'deployed'
    except (Exception, KeyboardInterrupt) as error:
        if pending.get('git'):
            output.update(changed=True, transaction='partial')
            c.fail('recovery.required', 'Git update may have effects; inspect and complete recovery.', 8)
        try:
            restore(pending, home, 'before')
            clear_pending(home, pending, 'before')
            residual = [path for path in pending['directories'] if c.kind(Path(path)) != 'missing']
            residual.extend(path for item in project_artifacts for path in item.get('retained_directories', []))
            artifacts = [item['path'] for item in project_artifacts if item.get('created')]
            repaired = retained_link_repairs(pending)
            output.update(changed=bool(residual or repaired or artifacts), transaction='rolled_back')
            output['data']['retained_directories'] = residual
            if artifacts:
                output['data']['retained_project_artifacts'] = artifacts
            if repaired:
                output['data']['retained_link_repairs'] = repaired
            for action in output['actions']:
                action['status'] = 'applied' if action.get('path') in repaired or action.get('path') in artifacts else 'rolled_back'
        except (Exception, KeyboardInterrupt) as rollback_error:
            output.update(changed=True, transaction='partial')
            for action in output['actions']:
                action.update(status='failed', effects='unknown')
            c.fail('recovery.required', 'Could not finish or roll back this operation; its journal is retained.', 8,
                   cause=failure_detail(error), rollback=failure_detail(rollback_error))
        if isinstance(error, (c.MaskError, KeyboardInterrupt)):
            raise error
        c.fail('filesystem.failed', 'Filesystem operation failed; core effects were rolled back.', 5)
    finally:
        from mask_repair import backup_status
        backup_status(backups)


def recover(home, output, mode):
    raw = c.read_text(home / 'pending.json', 'recovery', missing=True)
    if raw is None:
        output['data'] = dict(pending=None)
        return
    pending = c.parse_json(raw, 'recovery')
    validate_pending(pending, home)
    output['data'] = dict(pending=pending, recovery_mode=mode)
    if 'setup' in pending:
        # Package script side effects are never inspected or undone; only MASK's own staged/published files are.
        output['data']['setup'] = dict(phase=pending['setup']['phase'], skill=pending['setup']['skill'], script_effects='unknown')
    if mode == 'inspect':
        return
    check_current(pending, home, side='after' if mode == 'complete' else 'before')
    if mode == 'complete' and pending.get('setup', {}).get('phase') == 'launched':
        c.fail('setup.unverified', 'Package setup was launched but never validated; MASK does not rerun package code from a journal.', 8)
    if pending.get('git'):
        from mask_git import recover_git
        recover_git(pending, home, output, mode)
    output['would_change'] = True
    if output['dry_run']:
        return
    try:
        restore(pending, home, 'after' if mode == 'complete' else 'before')
        clear_pending(home, pending, 'after' if mode == 'complete' else 'before')
    except (Exception, KeyboardInterrupt):
        output.update(changed=True, transaction='partial')
        raise
    residual = [path for path in pending['directories'] if c.kind(Path(path)) != 'missing']
    output.update(changed=True, transaction='committed' if mode == 'complete' else 'rolled_back')
    output['data']['retained_directories'] = residual
    if mode == 'rollback':
        repaired = retained_link_repairs(pending)
        if repaired:
            output['data']['retained_link_repairs'] = repaired
        artifacts = retained_project_artifacts(pending, home)
        if artifacts:
            output['data']['retained_project_artifacts'] = artifacts


def adopt(config, state, root, identifier, target, expected_source, output, home, guard=None):
    c.skill_id(identifier)
    if target not in c.ADAPTERS:
        c.fail('config.invalid', 'Unknown agent target.')
    scope = c.consumer_scope(state, root)
    record = c.consumer_records(state).get(str(root))
    if record is None:
        c.fail('project.not_registered', 'Adoption requires registration.', 4)
    c.registered_root(root, record, scope)
    if record['mode'] == 'dev-link':
        c.fail('dev_link.active', 'Return to pins explicitly before adopting additional links.', 4)
    declaration, locked = resolve.read_exact_lock(root, scope, home, config, verify=False)
    if declaration != record['last_manifest'] or locked != record['last_lock']:
        c.fail('target.adoption_stale', 'Reconcile changed pinned selection/lock through apply before adopting its links.', 4)
    expected_links = pinned.expected_links(home, declaration, locked, config, root=root, scope=scope)
    wanted = expected_links.get(adapters.relative(target, scope, identifier))
    if wanted is None:
        c.fail('target.unmanaged_link', 'Adoption requires a selected pinned skill and target.', 4)
    import mask_store as store
    expected = store.verify(home, wanted['resolution'])
    package = wanted['resolution']
    if not Path(expected_source).is_absolute() or Path(expected_source).resolve() != expected:
        c.fail('target.unmanaged_link', 'Expected source does not match the configured package.', 4)
    relative = adapters.relative(target, scope, identifier)
    leaf = root / relative
    c.parents_safe(root, leaf)
    current = link_value(leaf)
    if current['type'] != 'symlink' or normalized_link(leaf, current['link_text']) != expected:
        c.fail('target.unmanaged_link', 'Only an exact directory symlink can be adopted.', 4)
    owned = record['links'].get(relative)
    if owned and owned['link_text'] != current['link_text']:
        c.fail('target.drift', 'Adoption cannot repair mismatched ownership.', 4)
    plan_hash = c.digest(dict(config=config, state=state, scope=scope, manifest_path=str(c.declaration_path(root, scope, home)), manifest=declaration, identity=c.identity(root), package=package, leaf=current))
    output['data'] = dict(root=str(root), scope=scope, plan_hash=plan_hash, path=str(leaf), link_text=current['link_text'])
    if guard and guard != plan_hash:
        c.fail('plan.stale', 'Adoption inputs changed since preview.', 4)
    if owned:
        return
    output['would_change'] = True
    output['actions'] = [dict(kind='link.adopt', status='planned', path=str(leaf))]
    if not output['dry_run']:
        c.parents_safe(root, leaf)
        if link_value(leaf) != current:
            c.fail('target.drift', 'Link changed before adoption.', 4)
        after = copy.deepcopy(state)
        consumer = c.consumer_records(after)[str(root)]
        consumer['links'][relative] = dict(wanted, link_text=current['link_text'])
        c.save_state(home, state, after)
        output.update(changed=True, transaction='committed')
