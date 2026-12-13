"""Complete task commands over the existing engine (RFC-MASK-0018, contract sections 1-2).

``install`` and ``remove`` build one prospective declaration (and, for pinned
consumers, one lock) through the shared resolver, planner and journal, then
activate that single frozen plan. Missing declarations and registration are
folded into the same operation; unrelated bindings, pins, agents and the other
scope are never rewritten. ``list`` is a read-only view derived from the same
plan the mutating commands would use. Nothing here shells out through a second
orchestration layer, and a direct task command asks for no confirmation because
its scoped engine effects are ordinary authority (contract section 3).
"""
from __future__ import annotations

import copy
import os
from pathlib import Path

import mask_adapters as adapters
import mask_core as c
import mask_fs as fs
import mask_pinned as pinned
import mask_resolve as r
import mask_selection as selection
import mask_sources as sources
import mask_store as store

TASKS = ('install', 'remove', 'list')


def machine(home):
    state = c.state(c.read_json(home / 'state.json', 'state', default=c.empty_state()))
    raw = c.read_json(home / 'config.json', default={})
    if not raw:
        c.fail('config.missing', 'Add a skill source before managing skills.')
    return state, c.config(raw)


def consumer(args, state, home, *, creating):
    """Selected root, scope, registry key and record. Project is the default scope."""
    if getattr(args, 'user', False):
        record = state.get('user')
        root = Path(record['root']) if record else Path.home().resolve()
        if not root.is_dir():
            c.fail('user.not_found', 'The personal home must be an existing directory.', 4, root=str(root))
        return root, 'user', str(root), record
    requested = getattr(args, 'project', None)
    if requested is not None:
        root = c.project_root(requested, registered=state['projects'])
    else:
        try:
            root = c.project_root()
        except c.MaskError as error:
            if error.code != 'manifest.missing' or not creating:
                raise
            root = c.project_root(initializing=True)
    for known in state['projects'] if str(root) not in state['projects'] else ():
        if root.is_dir() and Path(known).is_dir() and os.path.samefile(root, known):
            root = Path(known)
            break
    return root, 'project', str(root), state['projects'].get(str(root))


def fresh_declaration(config=None):
    """A new consumer is always an empty v2 selection: the machine's default agents, or every agent before a machine exists."""
    if config is None:
        return dict(schema_version=2, sources={}, skills=[])
    return r.selection(dict(schema_version=2, sources={}, default_agents=config['default_targets'], skills=[]))


def parse_request(identifiers):
    """Requested ``ID`` or ``SOURCE/ID`` operands; duplicates are an invocation error."""
    requested = []
    for raw in identifiers:
        if raw.count('/') > 1 or raw.startswith('/') or raw.endswith('/'):
            c.fail('invocation.invalid', 'Use ID or SOURCE/ID.', 2, operand=raw)
        alias, identifier = raw.split('/') if '/' in raw else (None, raw)
        c.skill_id(identifier)
        if alias is not None:
            sources.alias(alias)
        if (alias, identifier) in requested:
            c.fail('invocation.invalid', 'Each skill may be requested once.', 2, operand=raw)
        requested.append((alias, identifier))
    return requested


def choose_source(identifier, proposal, config, home, args, output, consumer=None):
    """A bare ID resolves only when exactly one relevant approved catalog offers it."""
    bound = sorted({row['source'] for row in proposal['skills'] if row['id'] == identifier})
    if len(bound) == 1:
        return bound[0]
    if len(bound) > 1:
        c.fail('skill.ambiguous', 'The skill is selected from several sources; name one.', 4, skill=identifier, choices=[name + '/' + identifier for name in bound])
    matches, unresolved = [], []
    for name in sorted(config['sources']):
        entry = config['sources'][name]
        probe = dict(schema_version=2, sources={name: dict(repository=entry['repository'], packages=entry['packages'])}, skills=[dict(source=name, id=identifier)])
        try:
            resolve_row(home, r.selection(probe), dict(source=name, id=identifier), entry, config, args, output, consumer=consumer)
        except c.MaskError as error:
            if error.code == 'skill.unknown':
                continue
            if error.code == 'lock.resolution_required':
                unresolved.append(name)
                continue
            raise
        matches.append(name)
    if unresolved:
        c.fail('source.unresolved', 'A bare ID cannot be chosen while an approved catalog is unresolved; fetch it or name SOURCE/ID.', 4,
               skill=identifier, unresolved=unresolved, resolved=matches)
    if len(matches) > 1:
        c.fail('skill.ambiguous', 'The skill exists in more than one approved source; name SOURCE/ID.', 4, skill=identifier, choices=[name + '/' + identifier for name in matches])
    if not matches:
        c.fail('skill.unknown', 'No approved source offers this skill.', 4, skill=identifier, sources=sorted(config['sources']))
    return matches[0]


def resolve_row(home, declaration, binding, entry, config, args, output, payload_views=None, consumer=None):
    """Resolve one new binding from the approved cache; a live install may first acquire the approved source."""
    try:
        return r.resolve_binding(home, declaration, binding, entry, payload_views)
    except c.MaskError as error:
        if error.code != 'lock.resolution_required' or getattr(args, 'offline', False) or output['dry_run'] or getattr(args, 'expect_plan_hash', None):
            raise
    scratch = dict(data={})
    sources.fetch(home, binding['source'], entry, config['git_timeout_seconds'], scratch, consumer=consumer)
    output['data'].setdefault('acquisitions', []).append(dict(source=binding['source'], **scratch['data']))
    return r.resolve_binding(home, declaration, binding, entry, payload_views)


def complete_lock(args, output, home, root, scope, config, proposal, previous, views, *, refresh=(), canonicalize=False):
    """Retain exact rows across ordinary edits, bundle expansion and restoration."""
    entries = r.approved(proposal, config)
    prior = {r.coordinate(row): row for row in previous['packages']} if previous else {}
    rows = []
    for binding in proposal['skills']:
        row = r.retained_row(proposal, binding, prior, refresh=r.coordinate(binding) in refresh)
        if row is None:
            row = resolve_row(home, proposal, binding, entries[binding['source']], config, args, output,
                              views, root if scope == 'project' else None)
        elif canonicalize:
            row = dict(row, repository=sources.repository(row['repository']))
        rows.append(row)
    return r.lock(dict(schema_version=1, resolver='mask-lock-v1', selection_digest=r.selection_digest(proposal),
                       packages=rows), proposal)


def require_controls(record, declaration, previous):
    """An enrollment may start empty. A registered consumer cannot silently restart."""
    if record and declaration is None:
        c.fail('manifest.missing', 'Restore the registered declaration before changing this scope.', 4, root=record['root'])
    if record and previous is None:
        known = {r.coordinate(row) for row in record['last_lock']['packages']}
        missing = [r.coordinate(row) for row in declaration['skills'] if r.coordinate(row) in known
                   and 'commit' not in (r.declared_selector(declaration, row) or {})]
        if missing:
            c.fail('lock.missing', 'Restore the missing lock before changing installed versions.', 4,
                   root=record['root'], skills=missing)


def v2_proposal(args, declaration, config, requested, output, root, scope, home, record):
    """Retain unrelated exact resolutions, sources, conditions and overrides; resolve only new bindings."""
    installing = args.command == 'install'
    if record is not None and record.get('mode') == 'dev-link':
        c.fail('dev_link.active', 'Return to pins explicitly before ordinary task operations.', 4)
    lock_value = r.read_model(r.lock_path(root, scope, home), 'lock', missing=True)[0]
    previous = r.lock(lock_value, declaration) if lock_value is not None else None
    require_controls(record, declaration, previous)
    proposal = copy.deepcopy(declaration)
    ledger = proposal.get('bundle_state')
    agents = sorted(set(r.agents(args.agent))) if installing and getattr(args, 'agent', None) else None
    changed, unchanged = [], []
    for alias, identifier in requested:
        if alias is None and installing:
            alias = choose_source(identifier, proposal, config, home, args, output, root if scope == 'project' else None)
        elif alias is None:
            bound = sorted({row['source'] for row in proposal['skills'] if row['id'] == identifier})
            if len(bound) > 1:
                c.fail('skill.ambiguous', 'The skill is selected from several sources; name one.', 4, skill=identifier, choices=[name + '/' + identifier for name in bound])
            alias = bound[0] if bound else None
        # An unselected bare ID stays bare in the not-selected warning; no source alias is invented for it.
        coordinate = identifier if alias is None else alias + '/' + identifier
        present = next((row for row in proposal['skills'] if r.coordinate(row) == coordinate), None)
        if installing:
            if present is not None:
                if ledger is not None and coordinate not in ledger['manual']:
                    ledger['manual'].append(coordinate)
                    changed.append(coordinate)
                    continue
                unchanged.append(coordinate)
                continue
            entry = sources.selected(config, alias)
            if alias not in proposal['sources']:
                proposal['sources'][alias] = dict(repository=sources.repository(entry['repository']), packages=entry['packages'])
            binding = dict(source=alias, id=identifier)
            if agents:
                binding['agents'] = agents
            proposal['skills'].append(binding)
            if ledger is not None:
                ledger['manual'].append(coordinate)
            changed.append(coordinate)
        elif present is None:
            unchanged.append(coordinate)
            output['warnings'].append(dict(code='selection.not_selected', message='Skill is not selected in this scope; nothing to remove.', skill=coordinate))
        else:
            proposal['skills'] = [row for row in proposal['skills'] if r.coordinate(row) != coordinate]
            if ledger is not None:
                ledger['manual'] = [key for key in ledger['manual'] if key != coordinate]
                for receipt in ledger['bundles'].values():
                    receipt['bindings'] = [row for row in receipt['bindings'] if r.coordinate(row) != coordinate]
            changed.append(coordinate)
    if changed:  # The declaration and lock are written anyway, so they take the canonical spelling (RFC-MASK-0022).
        for entry in proposal['sources'].values():
            entry['repository'] = sources.repository(entry['repository'])
    proposal = r.selection(proposal)
    payload_views = {}
    lock = complete_lock(args, output, home, root, scope, config, proposal, previous, payload_views,
                         canonicalize=bool(changed))
    return proposal, lock, changed, unchanged, payload_views, previous


def mutate(args, output, home):
    """install/remove: one proposal, one plan, one journaled activation."""
    installing = args.command == 'install'
    if c.kind(home / 'pending.json') != 'missing':
        c.fail('recovery.required', 'Inspect and recover the pending operation first.', 8)
    state, config = machine(home)
    requested = parse_request(args.ids)
    root, scope, key, record = consumer(args, state, home, creating=installing)
    if not installing and record is None:
        c.fail(scope + '.not_registered', 'Nothing is deployed for this scope, so there is nothing to remove.', 4, root=key)
    if record:
        c.registered_root(root, record, scope)
    path = c.declaration_path(root, scope, home)
    text = c.read_text(path, 'manifest', missing=True)
    created = text is None
    if text is None:
        if record or not installing:
            c.fail('manifest.missing', 'No declaration exists for this scope.', 4, path=str(path))
    declaration = c.selection_manifest(c.parse_json(text, 'manifest') if text is not None else fresh_declaration(config))
    proposal, lock, changed, unchanged, payload_views, previous = v2_proposal(args, declaration, config, requested, output, root, scope, home, record)
    acquisitions = output['data'].get('acquisitions', [])
    task = dict(root=key, scope=scope, declaration_path=str(path), registered=record is not None, declaration_created=bool(created),
                mode=(record or {}).get('mode', 'pinned'),
                requested=[identifier if alias is None else alias + '/' + identifier for alias, identifier in requested],
                added=changed if installing else [], removed=[] if installing else changed, already=unchanged,
                skills=[r.coordinate(row) for row in proposal['skills']],
                acquisitions=acquisitions, network='fetch' if acquisitions else 'none')
    if getattr(args, 'agent', None):
        task['agents'] = sorted(set(args.agent))
    before = pinned.snapshot(home, [(root, scope)])
    def candidate():
        return fs.plan(config, state, [root], proposals={key: proposal}, lock_proposals={key: lock},
                       register=[key] if record is None else (), operation=args.command, home=home,
                       user_root=root if scope == 'user' else None, payload_views=payload_views,
                       repair_roles=True, retire_files=False)
    def prepare():
        observation = dict(root=key, effects={})
        output['data']['preparation'] = [observation]
        store.ensure(home, proposal, lock, config, offline=True, coordinates=selection.applicable_coordinates(proposal), effects=observation['effects'])
        kept = {r.coordinate(row) for row in lock['packages']}
        retired = [coordinate for coordinate in selection.applicable_coordinates(declaration) if coordinate not in kept] if previous is not None else []
        if retired:
            removal = dict(root=key, effects={})
            output['data']['preparation'].append(removal)
            store.ensure(home, declaration, previous, config, offline=True, coordinates=retired, effects=removal['effects'])
    import mask_lifecycle
    mask_lifecycle.execute(args, output, home, config, [root], before, candidate, prepare, details=task)


def link_state(relative, expected, leaves, registered):
    wanted = expected.get(relative)
    leaf = leaves.get(relative)
    if wanted is None:
        return 'excluded'
    if not registered:
        return 'not deployed'
    if leaf is None:
        return 'unknown'
    if leaf['type'] == 'symlink':
        return 'linked' if leaf['link_text'] == wanted['link_text'] else 'drift'
    if leaf['type'] == 'missing':
        return 'missing'
    return 'collision'


def listing(args, output, home):
    """Selected/deployed skills and per-agent states for one scope, from the shared plan."""
    state, config = machine(home)
    root, scope, key, record = consumer(args, state, home, creating=True)
    path = c.declaration_path(root, scope, home)
    text = c.read_text(path, 'manifest', missing=True)
    data = output['data'] = dict(root=key, scope=scope, declaration_path=str(path), registered=record is not None,
                                 declared=text is not None, agents=sorted(adapters.BY_ID), skills=[], links=dict(expected=0, linked=0),
                                 mode=(record or {}).get('mode'), limitations=['Host loading and workflow setup were not checked by this listing.'])
    if text is None:
        data['mode'] = None
        return
    declaration = c.selection_manifest(c.parse_json(text, 'manifest'))
    data['mode'] = data['mode'] or 'pinned'
    planned = fs.plan(config, state, [root], register=[] if record else [key], home=home, user_root=root if scope == 'user' else None, operation='list')
    for blocker in planned['blockers']:
        output['warnings'].append(dict(code=blocker['code'], message=blocker['message'], details=blocker.get('details')))
    expected = planned['listing'] or {}
    leaves = {leaf['relative']: leaf for entry in planned['projects'] + planned['users'] if entry['root'] == key for leaf in entry['leaves']}
    if planned['blockers']:
        # Planning stops at the first collision. Other safe leaves are still observable.
        for relative in expected:
            try:
                c.parents_safe(root, root / relative)
                leaves[relative] = fs.link_value(root / relative)
            except (c.MaskError, OSError):
                continue
    lock_value = r.read_model(r.lock_path(root, scope, home), 'lock', missing=True)[0]
    from mask_profiles import freshness, layers
    profiles = (record or {}).get('profiles', {})
    if profiles:
        data['profiles'] = freshness(profiles)
    contributions = layers(declaration, lock_value or dict(packages=[]), profiles)
    bindings, rows, origins, taps = {}, {}, {}, set()
    for contribution in contributions:
        selected = contribution['declaration']
        taps.update(selected['sources'])
        for binding in selected['skills']:
            coordinate = r.coordinate(binding)
            bindings.setdefault(coordinate, []).append(binding)
            origins.setdefault(coordinate, set()).add(contribution['origin'])
        for row in contribution['lock']['packages']:
            rows.setdefault(r.coordinate(row), row)
    data['source'] = dict(mode='pinned', sources=sorted(taps))
    linked = 0
    for coordinate, candidates in sorted(bindings.items()):
        alias, identifier = coordinate.split('/')
        states = {}
        row = rows.get(coordinate)
        for agent in data['agents']:
            relative = adapters.relative(agent, scope, identifier)
            wanted = expected.get(relative)
            if wanted is not None and r.coordinate(wanted['resolution']) == coordinate:
                row = wanted['resolution']
                states[agent] = link_state(relative, expected, leaves, record is not None)
            else:
                states[agent] = 'unknown' if planned['listing'] is None else 'excluded'
            linked += states[agent] == 'linked'
        entry = dict(skill=coordinate, id=identifier, source=alias, states=states,
                     pinned=any(binding.get('pinned', False) for binding in candidates))
        if profiles:
            entry['origins'] = sorted(origins[coordinate])
        if row is not None:
            entry.update(commit=row.get('commit'), version=row.get('selector'))
        data['skills'].append(entry)
    data['links'] = dict(expected=len(expected), linked=linked)
    data['shadowing'] = planned['shadowing']
    output['warnings'].extend(fs.shadow_warnings(planned['shadowing']))


def dispatch(args, output, home):
    if args.command == 'list':
        listing(args, output, home)
        return True
    if args.command in ('install', 'remove'):
        mutate(args, output, home)
        return True
    return False
