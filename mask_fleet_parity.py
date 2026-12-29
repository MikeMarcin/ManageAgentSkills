"""Observe published project controls. Inventory is evidence, never a grant."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from types import SimpleNamespace

import mask_bundles as bundles
import mask_core as c
import mask_fleet as fleet
import mask_resolve as resolve
import mask_sources as sources
import mask_upgrade_groups as groups


def inventory(args):
    path = getattr(args, 'inventory', None)
    if path is None:
        return None
    if getattr(args, 'scope', None) or getattr(args, 'project_alias', None) or getattr(args, 'device', None):
        c.fail('invocation.invalid', 'Review the full fleet when using a project inventory.', 2)
    value = c.read_json(Path(path), 'inventory')
    c.fields(value, ('schema_version', 'projects'), ('exceptions',), 'inventory')
    projects, exceptions = value['projects'], value.get('exceptions', [])
    if not isinstance(projects, list) or not projects or not isinstance(exceptions, list):
        c.fail('inventory.invalid', 'Provide a nonempty project list and optional exceptions list.', 2)
    seen, repositories = set(), set()

    def member(item):
        key = (fleet.token(item['device']), fleet.token(item['scope']))
        if key in seen:
            c.fail('inventory.invalid', 'Each device and scope can appear only once.', 2)
        seen.add(key)

    for project in projects:
        c.fields(project, ('checkout', 'repository', 'revision', 'primaries'), family='inventory')
        repo = sources.repository(project['repository'])
        if (repo in repositories or not isinstance(project['checkout'], str) or
                not Path(project['checkout']).is_absolute() or '\0' in project['checkout'] or
                not isinstance(project['revision'], str) or not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', project['revision']) or
                not isinstance(project['primaries'], list) or not project['primaries']):
            c.fail('inventory.invalid', 'Use one absolute checkout, exact revision and primary list per repository.', 2)
        repositories.add(repo)
        for item in project['primaries']:
            c.fields(item, ('device', 'scope'), family='inventory')
            member(item)
    for item in exceptions:
        c.fields(item, ('device', 'scope', 'reason'), family='inventory')
        if not isinstance(item['reason'], str) or not item['reason'].strip():
            c.fail('inventory.invalid', 'An exception needs an explicit reason.', 2)
        member(item)
    if len(seen) > 64:
        c.fail('inventory.invalid', 'An inventory can cover at most 64 scopes.', 2)
    return value


def publication(project, timeout):
    """Only contact the explicitly named controller origin, never URLs from a peer."""
    from mask_fleet_maintenance import network_options, origin

    root, revision = Path(project['checkout']), project['revision']
    report = dict(repository=project['repository'], reviewed=revision, status='unknown')
    try:
        identity, endpoint = origin(root, timeout)
        if identity != sources.repository(project['repository']):
            c.fail('source.identity_mismatch', 'Inventory origin differs from the reviewed repository.', 4)
        answer = c.git(root, *network_options(root, endpoint), 'ls-remote', '--symref', endpoint, 'HEAD',
                       timeout=timeout, max_output=2048)
        match = re.fullmatch(r'ref: refs/heads/([^\s]+)\tHEAD\n([0-9a-f]{40}|[0-9a-f]{64})\tHEAD', answer)
        if not match:
            c.fail('fleet.default_unknown', 'Origin did not advertise a default branch and commit.', 4)
        branch, tip = match.groups()
        report.update(branch=branch, advertised=tip)
        if revision != tip:
            return dict(report, status='revision_mismatch'), None
        if c.peeled_commit(root, revision) != revision:
            c.fail('fleet.fetch_required', 'Fetch the reviewed revision in the controller checkout.', 4)

        def read(filename):
            raw = c.git(root, 'show', revision + ':' + filename, binary=True, timeout=timeout,
                        max_output=resolve.MODEL_BYTES)
            return resolve.parse(raw, 'inventory')

        declaration = resolve.selection(read('.mask.json'))
        locked = resolve.lock(read('.mask.lock.json'), declaration)
        return dict(report, status='published', declaration=c.digest(declaration), lock=c.digest(locked)), (declaration, locked)
    except (c.MaskError, OSError) as error:
        return dict(report, reason=getattr(error, 'code', 'fleet.probe_io_failed')), None


def readiness(home, root, scope):
    """Use the same payload, link, consumer input and role checks as local status."""
    import mask
    output = mask.result('doctor')
    mask.diagnostics(SimpleNamespace(user=scope == 'user', project=str(root)), output, home)
    data = output['data']
    return dict(ready=data['healthy'], issues=sorted({item['code'] for item in data['issues']}),
                deployed=sum(row['status'] == 'deployed' for row in data['outcomes']))


def bundle_drift(home, config, declaration):
    drift = []
    for key, old in declaration.get('bundle_state', {}).get('bundles', {}).items():
        try:
            new = bundles.definition(home, config, key, SimpleNamespace(command='bundle.show'), dict(dry_run=True))
            if not sources.same(old['repository'], new['repository']):
                c.fail('source.identity_mismatch', 'Bundle source differs from the approved catalog.', 4)
            if old['definition_digest'] != new['definition_digest'] or old['bindings'] != new['bindings']:
                previous = {resolve.coordinate(row) for row in old['bindings']}
                current = {resolve.coordinate(row) for row in new['bindings']}
                drift.append(dict(bundle=key, missing=sorted(current - previous), retired=sorted(previous - current),
                                  reviewed_commit=old['commit'], available_commit=new['commit']))
        except c.MaskError as error:
            drift.append(dict(bundle=key, reason=error.code))
    return drift


def facts(observation):
    declaration, locked = observation['declaration'], observation['lock']
    held = {resolve.coordinate(item) for item in declaration['skills'] if item.get('pinned')}
    return dict(declaration=c.digest(declaration), lock=c.digest(locked),
                selected=sorted(resolve.coordinate(item) for item in declaration['skills']),
                pins=sorted(resolve.coordinate(item) for item in locked['packages'] if 'commit' in item['selector']
                            or resolve.coordinate(item) in held))


def compare(row, project, report, controls):
    observation = row['observation']
    git = observation.get('git') or {}
    detail = dict(device=row['name'], scope=row['scope'], head=git.get('head'), branch=git.get('branch'),
                  clean=git.get('clean'), ready=observation.get('deployment', {}).get('ready'),
                  repository_matches=git.get('repository_digest') == c.digest(sources.repository(project['repository'])),
                  revision_matches=git.get('head') == project['revision'], status='unknown')
    if controls is None:
        return detail
    declaration, locked = controls
    expected = {resolve.coordinate(item): item for item in locked['packages']}
    actual = {resolve.coordinate(item): item for item in observation['lock']['packages']}
    detail.update(declaration_matches=observation['declaration'] == declaration, lock_matches=observation['lock'] == locked,
                  missing=sorted(expected.keys() - actual.keys()), extra=sorted(actual.keys() - expected.keys()),
                  payload_changes=sorted(key for key in actual.keys() & expected.keys()
                                         if actual[key]['payload_digest'] != expected[key]['payload_digest']))
    matched = (detail['repository_matches'] and detail['revision_matches'] and detail['branch'] == report['branch']
               and detail['clean'] and not git.get('operation') and detail['ready'] and detail['declaration_matches']
               and detail['lock_matches'] and not row['bundle_drift'])
    detail['status'] = 'matched' if matched else 'review_required'
    return detail


def partitions(rows):
    described = {}
    for index, row in enumerate(rows):
        fact = row.get('observation', {}).get('git')
        if fact and fact['git']:
            key = f'{index:03d}'
            described[key] = dict(fact, root=key, common_dir=row['device'] + '/' + fact['common_dir'])
    grouped = groups.partition(list(described.values()))
    in_group = {fact['root'] for group in grouped for fact in group}
    grouped.extend([fact] for key, fact in described.items() if key not in in_group)
    return grouped


def differences(rows, grouped):
    conflicts = []
    for group in grouped:
        members = [rows[int(fact['root'])] for fact in group]
        controls = [row['controls'] for row in members]
        choices = [set(item['selected']) for item in controls]
        different = [key for key in ('declaration', 'lock') if len({item[key] for item in controls}) > 1]
        if len({item['head'] for item in group}) > 1:
            different.append('revision')
        if different:
            conflicts.append(dict(repository=groups.identity(group), differences=different,
                                  disputed=sorted(set.union(*choices) - set.intersection(*choices)),
                                  members=[[row['name'], row['scope']] for row in members]))
    return conflicts


def review(home, config, rows, inventory, timeout):
    """Separate signed local evidence, peer agreement and live publication."""
    observed = {}
    by_key = {(row['name'], row['scope']): row for row in rows}
    for key, row in by_key.items():
        observation = row.get('observation')
        if not observation or observation['scope_type'] != 'project':
            continue
        row['controls'] = facts(observation)
        row['bundle_drift'] = bundle_drift(home, config, observation['declaration'])
        observed[key] = row

    projects = (inventory or {}).get('projects', [])
    coverage, publications, assigned = [], [], set()
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = executor.map(lambda project: publication(project, timeout), projects)
        for project, (report, controls) in zip(projects, results):
            publications.append(report)
            for item in project['primaries']:
                key = item['device'], item['scope']
                assigned.add(key)
                row = by_key.get(key)
                if key in observed:
                    detail = compare(row, project, report, controls)
                    row['parity'] = detail['status']
                else:
                    status = 'ungranted' if row is None else row['status']
                    detail = dict(item, status='wrong_scope' if status == 'observed' else status)
                coverage.append(dict(detail, repository=project['repository']))
    for item in (inventory or {}).get('exceptions', []):
        key = item['device'], item['scope']
        assigned.add(key)
        if key in observed:
            observed[key]['parity'] = 'exception'
        deployment = observed.get(key, {}).get('observation', {}).get('deployment', {})
        coverage.append(dict(item, status='exception' if deployment.get('ready') else 'unverified_exception'))
    for key, row in by_key.items():
        if key not in assigned and (key in observed or row['status'] not in ('observed', 'not_applicable')):
            coverage.append(dict(device=key[0], scope=key[1], status='unlisted' if key in observed else row['status']))
    matched = sum(item['status'] == 'matched' for item in coverage)
    grouped = partitions(rows)
    return grouped, dict(
        inventory='provided' if inventory else 'unknown', publications=publications, coverage=coverage,
        peer_differences=differences(rows, grouped), matched=matched,
        expected=sum(len(project['primaries']) for project in projects),
        converged=bool(projects) and all(item['status'] in ('matched', 'exception') for item in coverage))
