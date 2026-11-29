"""Durable bindings through the public CLI, signed RPC and disposable APFS images."""
import json
import os
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import unittest
import uuid

import mask_core as c
import mask_fleet as fleet
import mask_resolve as resolve
import mask_transport as transport
from tests.public_support import ENTRY
import tests.test_fleet_maintenance as maintenance
from tests.test_fleet_rpc import FleetRpcFixture, URI

VOLUME_A = '12345678-1234-1234-1234-123456789abc'
VOLUME_B = 'abcdef12-1234-1234-1234-123456789abc'
PRE_FLEET_REBIND = 'd291842c7d3f577243405752c58d08f957bbb7f6'

WRAPPER = """
import os, struct, sys
from pathlib import Path

program = Path(os.environ.get('MASK_IDENTITY_FIXTURE_PROGRAM', {candidate!r}))
sys.path.insert(0, str(program.parent))

import mask, mask_core as core, mask_fs

variant = os.environ.get('MASK_IDENTITY_FIXTURE_UUID')
if variant == 'missing':
    core.darwin_volume_uuid = lambda fd: None
elif variant == 'zero':
    core.darwin_volume_uuid = lambda fd: core.volume_uuid_from_attributes(
        struct.pack('=6I16s', 40, core.ATTR_CMN_RETURNED_ATTRS, core.ATTR_VOL_UUID, 0, 0, 0, bytes(16)))
crash = os.environ.get('MASK_IDENTITY_FIXTURE_CRASH')
if crash:
    mask_fs.checkpoint = lambda label: os._exit(91) if label == crash else None

raise SystemExit(mask.main())
"""


class DirectoryIdentityTests(unittest.TestCase):
    def test_darwin_volume_attribute_buffer_requires_valid_uuid(self):
        def packed(length=40, bitmap=c.ATTR_VOL_UUID, volume=VOLUME_A, common=c.ATTR_CMN_RETURNED_ATTRS):
            return struct.pack('=6I16s', length, common, bitmap, 0, 0, 0, uuid.UUID(volume).bytes)

        self.assertEqual(c.volume_uuid_from_attributes(packed()), VOLUME_A)
        for invalid in (packed(length=24), packed(length=44), packed()[:-1],
                        packed(bitmap=c.ATTR_VOL_INFO), packed(common=0), packed(volume=c.ZERO_UUID)):
            self.assertIsNone(c.volume_uuid_from_attributes(invalid))

    def test_stored_evidence_comparison_and_validation(self):
        old = dict(device=1, inode=2)
        durable = dict(old, volume_uuid=VOLUME_A)
        renumbered = dict(durable, device=3)
        fallback = dict(durable, device_fallback=True)
        self.assertTrue(c.identity_matches(old, durable))
        self.assertFalse(c.identity_matches(old, renumbered))
        self.assertTrue(c.identity_matches(durable, renumbered))
        self.assertFalse(c.identity_matches(durable, old))
        self.assertFalse(c.identity_matches(durable, dict(durable, inode=3)))
        self.assertTrue(c.identity_matches(fallback, old))
        self.assertFalse(c.identity_matches(fallback, dict(old, device=3)))
        self.assertFalse(c.identity_matches(fallback, dict(durable, volume_uuid=VOLUME_B)))
        for invalid in (dict(old, device=True), dict(old, device_fallback=True),
                        dict(durable, device_fallback=False), dict(old, volume_uuid=c.ZERO_UUID),
                        dict(old, volume_uuid=VOLUME_A.upper()), dict(old, volume_uuid=None)):
            with self.assertRaises(c.MaskError):
                c.validate_directory_identity(invalid, 'state')


@unittest.skipUnless(sys.platform == 'darwin', 'requires native macOS APFS mounting')
class NativeIdentityFixture(FleetRpcFixture):
    public = maintenance.FleetMaintenanceTests.public

    def personal_directory(self):
        self.primary, self.other = self.base / 'primary', self.base / 'other'
        self.primary.mkdir()
        self.other.mkdir()
        self.images = {label: self.base / f'{label}.dmg' for label in ('A', 'B')}
        self.attached = {}
        self.addCleanup(self.detach_all)
        for label, image in self.images.items():
            self.system('hdiutil', 'create', '-size', '128m', '-fs', 'APFS', '-volname', f'MASK Fixture {label}', image)
        self.attach('A', self.primary)
        self.attach('B', self.other)
        for mount in (self.primary, self.other):
            # Create in the same order so the independent images can reuse both inode numbers.
            (mount / 'project').mkdir()
            if mount == self.other:
                (mount / 'personal').mkdir()
        self.project = self.primary / 'project'
        return self.primary / 'personal'

    def setUp(self):
        import fcntl

        # The test runner may launch both native cases in parallel. Their device slots are shared.
        lease = ENTRY.open('rb')
        self.addCleanup(lease.close)
        fcntl.flock(lease, fcntl.LOCK_EX)
        super().setUp()
        self.cli(self.controller_home, 'tap', 'fixture', URI, '--pin-transport', env=self.env)
        self.cli(self.controller_home, 'tap', 'fetch', 'fixture', env=self.env)
        self.common = self.other / 'common.git'
        self.git(self.project, 'init', '-q', '-b', 'main', '--separate-git-dir', str(self.common))
        maintenance.FleetMaintenanceTests.identity(self, self.project)
        self.device_cli('install', 'fixture/alpha', '--project', self.project, '--no-update')

    def commit_controls(self):
        self.git(self.project, 'add', '-f', '.mask.json', '.mask.lock.json')
        self.git(self.project, 'commit', '-qm', 'Fixture project controls')

    def system(self, *args):
        run = subprocess.run(list(map(str, args)), capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 0, (args, run.stdout, run.stderr))
        return run.stdout

    def attach(self, label, mount):
        self.system('hdiutil', 'attach', '-nobrowse', '-mountpoint', mount, self.images[label])
        self.attached[label] = mount

    def detach(self, label):
        self.system('hdiutil', 'detach', self.attached[label])
        del self.attached[label]

    def detach_all(self):
        for label in reversed(tuple(self.attached)):
            self.detach(label)

    def renumber(self):
        self.detach_all()
        self.attach('B', self.other)
        self.attach('A', self.primary)

    def first_slot(self, label):
        self.detach_all()
        self.attach(label, self.primary)
        if label == 'A':
            self.attach('B', self.other)

    def device_cli(self, *args, code=0, env=None):
        return self.cli(self.device_home, *args, code=code, env=dict(self.env, **(env or {})))

    def state(self):
        return c.state(c.read_json(self.device_home / 'state.json'))

    def signed_enroll(self):
        self.policy['epoch'] += 1
        self.policy['actions'] += ['upgrade-inspect', 'upgrade-apply']
        for name, root in (('personal', self.personal), ('project', self.project)):
            scope = dict(scope='user' if name == 'personal' else 'project', root=str(root),
                         sources={'fixture': dict(repository=URI, forward=True)})
            self.policy['scopes'][name + '-observe'] = scope
            self.policy['scopes'][name] = dict(scope, upgrade=True, **({'commit': True} if name == 'project' else {}))
        self.authorize(self.policy)
        descriptor = self.device_cli('fleet', 'device', 'descriptor')['data']
        self.assertEqual(descriptor['authority']['epoch'], self.policy['epoch'])
        binding = dict(descriptor, schema_version=1, host_key=self.controller['key'],
                       launcher=dict(python=str(Path(sys.executable).resolve()), program=str(self.entrypoint), home=str(self.device_home)))
        proposed, config = self.base / 'binding.json', self.base / 'ssh.conf'
        proposed.write_text(c.text_json(binding))
        config.write_text('Host fixture\n  HostName fixture.invalid\n  User test\n', encoding='utf-8')
        args = ('device', 'enroll', 'laptop', '--binding', proposed, '--ssh-config-alias', 'fixture', '--ssh-config', config)
        preview = self.public(*args, '--dry-run')
        result = self.public(*args, '--approve-plan', preview['data']['plan_hash'])
        self.assertTrue(result['changed'])
        return descriptor, transport.peer_path(self.controller_home, 'laptop').read_bytes()

    @property
    def scopes(self):
        return (('project', self.project, ('--project', self.project)), ('user', self.personal, ('--user',)))

    def observation(self, label, *, common=True):
        paths = [self.project, self.personal, *([self.common] if common else [])]
        values = []
        for root in paths:
            observed = c.directory_identity(root)
            device = self.system('df', '-P', root).decode().splitlines()[-1].split()[0]
            info = plistlib.loads(self.system('diskutil', 'info', '-plist', device))
            self.assertEqual(observed['volume_uuid'], info['VolumeUUID'].lower())
            self.assertEqual(info['FilesystemType'], 'apfs')
            values.append(observed)
        print(label, json.dumps({root.name: value for root, value in zip(paths, values)}, sort_keys=True), flush=True)
        return values

    def controls(self):
        candidates = ('state.json', 'integration.json', 'integrations.json', 'selection-policy.json', 'fleet/authority.json')
        return {name: (self.device_home / name).read_bytes() for name in candidates if (self.device_home / name).is_file()}

    def publish(self, title, *, agents=None):
        content = self.source / 'skills/alpha/SKILL.md'
        content.write_bytes(content.read_bytes() + f'\n{title}.\n'.encode())
        if agents is not None:
            (content.parent / 'mask-skill.json').write_text(c.text_json(dict(schema_version=1, agents=agents)))
        self.git(self.source, 'add', 'skills')
        self.git(self.source, 'commit', '-qm', title)
        self.git(self.source, 'push', '-q', str(self.remote), 'main')
        self.cli(self.controller_home, 'tap', 'fetch', 'fixture', env=self.env)
        return self.git(self.source, 'rev-parse', 'HEAD')

    def fleet_preview(self):
        return self.public('upgrade', '--all', '--dry-run')['data']

    def blocked(self, code_by_scope):
        rows = self.fleet_preview()['plan']['targets']
        for row in rows:
            if row['scope'] in code_by_scope:
                self.assertEqual((row['status'], row['reason']), ('blocked', code_by_scope[row['scope']]), row)
        self.assertTrue(set(code_by_scope) <= {row['scope'] for row in rows})

    def approved(self, *args):
        reviewed = self.device_cli(*args, '--dry-run')['data']
        return self.device_cli(*args, '--approve-plan', reviewed['plan_hash'])

    def verify_fleet_upgrade(self, commit):
        preview = self.fleet_preview()
        self.assertEqual({row['scope']: row['status'] for row in preview['plan']['targets']},
                         {'personal': 'planned', 'project': 'planned'}, preview['plan']['targets'])
        result = self.public('upgrade', '--all', '--approve-plan', preview['plan_hash'])['data']
        self.assertTrue(result['complete'], result)
        self.assertEqual([row['status'] for row in result['device_results']], ['applied_verified'] * 2)
        for scope, root, _ in self.scopes:
            record = c.consumer_records(self.state())[str(root)]
            self.assertEqual(record['last_lock']['packages'][0]['commit'], commit)
            lock = resolve.lock(c.read_json(resolve.lock_path(root, scope, self.device_home), 'lock'))
            self.assertEqual(lock, record['last_lock'])
            text = (root / '.agents/skills/alpha/SKILL.md').read_text()
            self.assertIn('Durable upgrade', text)
        print('signed fleet upgrade', {row['scope']: row['status'] for row in result['device_results']}, flush=True)

    def assert_binding_unchanged(self, binding):
        descriptor, enrollment = binding
        self.assertEqual(self.device_cli('fleet', 'device', 'descriptor')['data'], descriptor)
        self.assertEqual(transport.peer_path(self.controller_home, 'laptop').read_bytes(), enrollment)

    def assert_local_refusal(self, scope, selection):
        code = scope + '.identity_changed'
        self.assertEqual(self.device_cli('register', *selection, code=4)['error']['code'], code)
        status = self.device_cli('status', *selection, '--check', code=7)
        self.assertIn(code, {issue['code'] for issue in status['data']['issues']})
        self.assertEqual(self.device_cli('register', *selection, '--rebind', '--dry-run', code=4)['error']['code'], code)

    def register_replacement(self):
        for _, _, selection in self.scopes:
            self.device_cli('unregister', *selection, '--keep-links')
            self.device_cli('install', 'fixture/alpha', *selection, '--agent', 'codex', '--no-update')
            self.assertTrue(self.device_cli('status', *selection, '--check')['data']['healthy'])

    def assert_replacement_grants_blocked(self):
        before = self.controls()
        for _, _, selection in self.scopes:
            refused = self.device_cli('register', *selection, '--rebind', '--dry-run', code=4)
            self.assertEqual(refused['error']['code'], 'fleet.scope_changed', refused)
        self.blocked({'project': 'fleet.scope_changed', 'personal': 'fleet.scope_changed'})
        self.assertEqual(self.controls(), before)


class NativeDurableIdentityTests(NativeIdentityFixture):
    def test_native_remount_and_replacement(self):
        self.approved('integration', 'approve', '--project', self.project, '--linked-worktrees')
        self.approved('integration', 'enable', '--project', self.project, '--git')
        self.approved('integration', 'enable', '--agent', 'codex')
        for _, root, selection in self.scopes:
            self.approved('compatibility', 'override', 'fixture/alpha', *selection, '--agent', 'claude', '--reason', 'Fixture review')
            self.assertTrue((root / '.claude/skills/alpha').is_symlink())
        self.publish('Specific metadata', agents=['codex', 'gemini'])
        self.device_cli('tap', 'fetch', 'fixture')
        self.device_cli('upgrade', '--all', '--no-update')
        self.commit_controls()
        binding = self.signed_enroll()
        before = self.observation('A first mount')
        self.assertNotEqual(before[0]['volume_uuid'], before[2]['volume_uuid'])
        for _, root, _ in self.scopes:
            record = c.consumer_records(self.state())[str(root)]
            self.assertIn('volume_uuid', record['root_identity'])
        snapshots = self.controls()
        locks = {root: (root / '.mask.lock.json').read_bytes() if scope == 'project'
                 else (self.device_home / 'user.lock.json').read_bytes() for scope, root, _ in self.scopes}

        self.renumber()
        remount = self.observation('A renumbered; common on B')
        for initial, current in zip(before, remount):
            self.assertNotEqual(initial['device'], current['device'])
            self.assertEqual((initial['inode'], initial['volume_uuid']), (current['inode'], current['volume_uuid']))
        for _, root, selection in self.scopes:
            self.assertFalse(self.device_cli('register', *selection)['changed'])
            status = self.device_cli('status', *selection, '--check')
            self.assertTrue(status['data']['healthy'])
            self.assertIn('overridden', {row['status'] for row in status['data']['outcomes']})
            self.assertTrue((root / '.claude/skills/alpha').is_symlink())
            self.assertFalse(self.device_cli('register', *selection, '--dry-run')['would_change'])
        inspection = self.device_cli('integration', 'inspect', '--project', self.project)['data']
        self.assertTrue(inspection['approved'])
        self.assertTrue(inspection['coverage']['git'])
        self.assertTrue(self.device_cli('integration', 'inspect', '--agent', 'codex')['data']['coverage']['agents']['codex']['configured'])
        self.assertEqual(self.controls(), snapshots)
        for scope, root, _ in self.scopes:
            path = root / '.mask.lock.json' if scope == 'project' else self.device_home / 'user.lock.json'
            self.assertEqual(path.read_bytes(), locks[root])
        print('renumbered local registration/status exit 0, overrides and integrations active, controls byte-identical', flush=True)

        commit = self.publish('Durable upgrade native', agents=['claude', 'codex', 'gemini'])
        self.verify_fleet_upgrade(commit)
        self.assert_binding_unchanged(binding)
        snapshots = self.controls()
        for variant in ('canonical path', 'inode'):
            for _, root, _ in self.scopes:
                root.rename(root.with_name(root.name + '-saved'))
                if variant == 'canonical path':
                    root.symlink_to(root.with_name(root.name + '-saved'), target_is_directory=True)
                else:
                    root.mkdir()
            for scope, _, selection in self.scopes:
                self.assert_local_refusal(scope, selection)
            self.blocked({'personal': 'user.identity_changed', 'project': 'project.identity_changed'})
            self.assertEqual(self.controls(), snapshots)
            for _, root, _ in self.scopes:
                root.unlink() if root.is_symlink() else root.rmdir()
                root.with_name(root.name + '-saved').rename(root)
            print(variant, 'register/rebind exit 4, status exit 7, signed upgrade blocked, controls unchanged', flush=True)

        self.first_slot('B')
        replacement = self.observation('B occupying A original path', common=False)
        for initial, current in zip(before, replacement):
            self.assertEqual((initial['device'], initial['inode']), (current['device'], current['inode']))
            self.assertNotEqual(initial['volume_uuid'], current['volume_uuid'])
        for scope, _, selection in self.scopes:
            self.assert_local_refusal(scope, selection)
        self.blocked({'personal': 'user.identity_changed', 'project': 'project.identity_changed'})
        self.assertEqual(self.controls(), snapshots)
        self.assert_binding_unchanged(binding)
        print('native device/inode collision refused in both scopes without consumer effects', flush=True)
        self.register_replacement()
        self.assert_replacement_grants_blocked()
        self.assert_binding_unchanged(binding)
        print('replacement registrations accepted locally while the old grants and rebinds refused', flush=True)


class NativeLegacyIdentityTests(NativeIdentityFixture):
    def personal_directory(self):
        check = subprocess.run(['git', 'cat-file', '-e', PRE_FLEET_REBIND + '^{commit}'],
                               cwd=ENTRY.parent, capture_output=True, timeout=10)
        if check.returncode:
            self.skipTest('the pre-MASK-0152 CLI revision is unavailable in this checkout')
        path = super().personal_directory()
        archive, older, program = self.base / 'older.tar', self.base / 'older', self.base / 'fixture-program'
        older.mkdir()
        program.mkdir()
        self.system('git', '-C', ENTRY.parent, 'archive', '--output', archive, PRE_FLEET_REBIND)
        self.system('tar', '-xf', archive, '-C', older)
        self.entrypoint = program / 'mask.py'
        self.entrypoint.write_text(WRAPPER.format(candidate=str(older / 'mask.py')))
        return path

    def interrupted(self, args, plan, point):
        command = (sys.executable, '-B', str(self.entrypoint), '--home', str(self.device_home),
                   *map(str, args), '--approve-plan', plan, '--json')
        run = subprocess.run(command, env=dict(self.env, MASK_IDENTITY_FIXTURE_CRASH=point),
                             capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 91, (run.stdout, run.stderr))

    def assert_local_ok(self):
        for _, _, selection in self.scopes:
            self.assertFalse(self.device_cli('register', *selection)['changed'])
            self.assertTrue(self.device_cli('status', *selection, '--check')['data']['healthy'])

    def assert_durable_migration(self, scope, root, selection, *, rollback=False):
        args = ('register', *selection, '--rebind')
        preview = self.device_cli(*args, '--dry-run')['data']
        self.assertEqual(preview['files'], ['state.json', 'fleet/authority.json'])
        alias = 'project' if scope == 'project' else 'personal'
        self.assertEqual(set(preview['fleet_scopes']), {alias, alias + '-observe'})
        self.assertEqual(preview['observations'][str(root)], c.directory_identity(root))
        self.assertNotIn('volume_uuid', preview['rebind']['before'])
        self.assertEqual(preview['rebind']['after'], c.directory_identity(root))
        self.assertEqual({row['after']['volume_uuid'] for row in preview['fleet_scopes'].values()},
                         {preview['rebind']['after']['volume_uuid']})
        before = self.controls()
        self.interrupted(args, preview['plan_hash'], 'rebind-control')
        pending = self.device_cli('recover', '--inspect')['data']['pending']
        self.assertEqual(pending['schema_version'], 3)
        self.assertEqual(pending['observations'], preview['observations'])
        if rollback:
            self.assertTrue(self.device_cli('recover', '--rollback')['changed'])
            self.assertEqual(self.controls(), before)
            self.interrupted(args, preview['plan_hash'], 'rebind-control')
        self.assertTrue(self.device_cli('recover', '--complete')['changed'])
        self.assertFalse((self.device_home / 'pending.json').exists())
        for name in preview['files']:
            self.assertEqual(self.controls()[name], pending['after'][name].encode())

    def test_archived_legacy_migration_and_reviewed_unavailable_uuid(self):
        self.commit_controls()
        binding = self.signed_enroll()
        original = self.observation('legacy A first mount')
        for record in c.consumer_records(self.state()).values():
            self.assertNotIn('volume_uuid', record['root_identity'])
        for grant in fleet.current_authority(self.device_home)['scopes'].values():
            self.assertNotIn('volume_uuid', grant['root_identity'])

        snapshots = self.controls()
        self.env['MASK_IDENTITY_FIXTURE_PROGRAM'] = str(ENTRY)
        for variant in ('missing', 'zero', ''):
            self.env['MASK_IDENTITY_FIXTURE_UUID'] = variant
            self.assert_local_ok()
            self.assert_fleet_usable()
            self.assertEqual(self.controls(), snapshots)
        print('legacy exact bindings remained usable with no UUID, zero UUID and readable UUID without writes', flush=True)

        self.renumber()
        shifted = self.observation('legacy A renumbered')
        self.assertNotEqual(shifted[0]['device'], original[0]['device'])
        self.blocked({'project': 'project.identity_changed', 'personal': 'user.identity_changed'})
        for scope, _, selection in self.scopes:
            self.assertEqual(self.device_cli('register', *selection, code=4)['error']['code'], scope + '.identity_changed')
        self.env.pop('MASK_IDENTITY_FIXTURE_PROGRAM')
        personal = ('register', '--user', '--rebind')
        old_preview = self.device_cli(*personal, '--dry-run')['data']
        self.assertEqual(old_preview['files'], ['state.json'])
        self.interrupted(personal, old_preview['plan_hash'], 'rebind-control')
        self.env['MASK_IDENTITY_FIXTURE_PROGRAM'] = str(ENTRY)
        legacy = self.device_cli('recover', '--inspect')['data']['pending']
        self.assertEqual(legacy['schema_version'], 1)
        self.assertNotIn('fleet/authority.json', legacy['before'])
        self.device_cli('recover', '--complete')
        self.assertEqual(self.controls()['fleet/authority.json'], snapshots['fleet/authority.json'])
        self.assertTrue(self.device_cli('status', '--user', '--check')['data']['healthy'])
        self.blocked({'project': 'project.identity_changed', 'personal': 'fleet.scope_changed'})
        print('historical v1 journal completed by current CLI; signed personal preview reproduced fleet.scope_changed', flush=True)

        review = self.device_cli(*personal, '--dry-run')['data']['plan_hash']
        authority = self.device_home / 'fleet/authority.json'
        authority.write_bytes(authority.read_bytes() + b'\n')
        before = self.controls()
        refused = self.device_cli(*personal, '--approve-plan', review, code=4)
        self.assertEqual(refused['error']['code'], 'plan.stale')
        self.assertEqual(self.controls(), before)
        for scope, root, selection in self.scopes:
            self.assert_durable_migration(scope, root, selection, rollback=(scope == 'project'))
        self.assert_binding_unchanged(binding)
        print('reviewed migration updated all four aliases, refused stale approval, completed and rolled back interrupted writes', flush=True)

        self.first_slot('A')
        returned = self.observation('migrated A renumbered again')
        self.assertNotEqual(returned[0]['device'], shifted[0]['device'])
        self.assert_local_ok()
        commit = self.publish('Durable upgrade migrated')
        self.verify_fleet_upgrade(commit)
        self.assert_binding_unchanged(binding)

        self.env['MASK_IDENTITY_FIXTURE_UUID'] = 'missing'
        self.blocked({'project': 'project.identity_changed', 'personal': 'user.identity_changed'})
        for scope, root, selection in self.scopes:
            self.env['MASK_IDENTITY_FIXTURE_UUID'] = 'zero' if scope == 'project' else 'missing'
            self.assertEqual(self.device_cli('register', *selection, code=4)['error']['code'], scope + '.identity_changed')
            args = ('register', *selection, '--rebind')
            preview = self.device_cli(*args, '--dry-run')['data']
            self.assertIsNone(preview['observations'][str(root)]['volume_uuid'])
            expected = dict(c.directory_identity(root), device_fallback=True)
            self.assertEqual(preview['rebind']['after'], expected)
            self.assertEqual({c.digest(row['after']) for row in preview['fleet_scopes'].values()}, {c.digest(expected)})
            self.assertEqual(self.device_cli(*args, '--approve-plan', preview['plan_hash'],
                                             env={'MASK_IDENTITY_FIXTURE_UUID': ''}, code=4)['error']['code'], 'plan.stale')
            self.device_cli(*args, '--approve-plan', preview['plan_hash'])
        fallback = self.controls()
        self.assert_local_ok()
        self.assert_fleet_usable()
        self.assertEqual(self.controls(), fallback)
        self.renumber()
        self.observation('fallback A renumbered')
        self.blocked({'project': 'project.identity_changed', 'personal': 'user.identity_changed'})
        for scope, _, selection in self.scopes:
            self.assertEqual(self.device_cli('register', *selection, code=4)['error']['code'], scope + '.identity_changed')
        self.env.pop('MASK_IDENTITY_FIXTURE_UUID')
        self.assert_local_ok()
        self.assert_fleet_usable()
        self.assertEqual(self.controls(), fallback)
        print('reviewed fallback was pinned to its device and enforced the retained UUID again when readable', flush=True)

        self.first_slot('B')
        self.register_replacement()
        self.assert_replacement_grants_blocked()
        self.assert_binding_unchanged(binding)
        print('readable replacement UUID remained blocked by the old fallback grant', flush=True)

    def assert_fleet_usable(self):
        rows = self.fleet_preview()['plan']['targets']
        self.assertEqual({row['scope'] for row in rows}, {'project', 'personal'})
        for row in rows:
            self.assertIn(row['status'], ('planned', 'not_applicable'), row)
