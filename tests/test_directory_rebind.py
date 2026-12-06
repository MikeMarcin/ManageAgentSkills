"""MASK-0115: actual public recovery, private fixtures only."""
import json
import os
import shutil
import subprocess
import sys
import unittest

import mask_core as c
from tests.public_support import ENTRY, PublicFixture


PRE_INHERITED_REBIND = '975c83ea66acd45d41476d962a4431ce0e76ce04'


class DirectoryRebind(PublicFixture):
    def setUp(self):
        super().setUp()
        self.assertTrue(self.machine('install', 'alpha', '--no-update')['ok'])
        self.assertTrue(self.machine('integration', 'approve', '--project', self.project, '--linked-worktrees')['ok'])

    def controls(self):
        return {name: (self.home / name).read_bytes() for name in ('state.json', 'integration.json')}

    def renumber(self, *, user=False):
        path = self.home / 'state.json'
        state = json.loads(path.read_text())
        record = state['user'] if user else state['projects'][str(self.project)]
        record['root_identity'] = self.renumbered(record['root_identity'])
        path.write_text(c.text_json(state))
        if not user:
            path = self.home / 'integration.json'
            policy = json.loads(path.read_text())
            entry = policy['approvals'][str(self.project)]
            for key in ('identity', 'common_identity'):
                entry[key] = self.renumbered(entry[key])
            path.write_text(c.text_json(policy))

    @staticmethod
    def renumbered(binding):
        return dict(device=binding['device'] + 1, inode=binding['inode'])

    def approved(self, *scope):
        preview = self.machine('register', *scope, '--rebind', '--dry-run')
        self.assertTrue(preview['ok'], preview)
        done = self.machine('register', *scope, '--rebind', '--approve-plan', preview['data']['plan_hash'])
        self.assertTrue(done['ok'], done)
        return done

    def test_reviewed_rebind_then_all_repair_and_unregister(self):
        self.renumber()
        before = self.controls()
        drift = self.machine('status', '--check')
        self.assertEqual(drift['error']['code'], 'state.drift')
        refused = self.raw('register', '--rebind', '--json')
        self.assertEqual(refused.returncode, 4)
        self.assertEqual(json.loads(refused.stdout)['error']['code'], 'confirmation.required')
        self.assertEqual(self.controls(), before)
        preview = self.machine('register', '--rebind', '--dry-run')
        self.assertEqual(self.controls(), before)
        done = self.machine('register', '--rebind', '--approve-plan', preview['data']['plan_hash'])
        self.assertTrue(done['ok'], done)
        state = json.loads((self.home / 'state.json').read_text())
        policy = json.loads((self.home / 'integration.json').read_text())
        self.assertEqual(state['projects'][str(self.project)]['root_identity'], c.directory_identity(self.project))
        entry = policy['approvals'][str(self.project)]
        self.assertEqual(entry['identity'], c.directory_identity(self.project))
        self.assertEqual(entry['common_identity'], c.directory_identity(self.project / '.git'))
        self.assertTrue(entry['linked_worktrees'])
        self.assertTrue(self.machine('repair', '--all')['ok'])
        self.assertTrue(self.machine('status', '--check')['ok'])
        self.assertTrue(self.machine('integration', 'inspect', '--project', self.project)['data']['approved'])
        self.assertFalse((self.home / 'pending.json').exists())
        self.renumber()
        self.approved()
        unregistered = self.machine('unregister')
        self.assertTrue(unregistered['ok'], unregistered)
        self.assertFalse((self.project / '.agents/skills/alpha').exists())

    def test_personal_rebind_is_one_reviewed_step(self):
        self.assertTrue(self.machine('install', 'alpha', '--user', '--no-update')['ok'])
        self.renumber(user=True)
        self.approved('--user')
        self.assertTrue(self.machine('repair', '--all')['ok'])
        self.assertTrue(self.machine('status', '--user', '--check')['ok'])
        self.assertTrue(self.machine('unregister', '--user')['ok'])

    def test_real_replacement_and_common_directory_replacement_refuse(self):
        original = self.project.with_name('original retained')
        self.project.rename(original)
        shutil.copytree(original, self.project, symlinks=True)
        before = self.controls()
        refused = self.machine('register', '--rebind', '--dry-run')
        self.assertEqual(refused['error']['code'], 'project.identity_changed')
        self.assertEqual(self.controls(), before)
        shutil.rmtree(self.project)
        original.rename(self.project)
        oldgit = self.project / 'original-git'
        (self.project / '.git').rename(oldgit)
        shutil.copytree(oldgit, self.project / '.git')
        self.renumber()
        refused = self.machine('register', '--rebind', '--dry-run')
        self.assertEqual(refused['error']['code'], 'integration.drift')

    def test_collision_and_stale_approval_preserve_controls(self):
        self.renumber()
        preview = self.machine('register', '--rebind', '--dry-run')
        path = self.home / 'integration.json'
        policy = json.loads(path.read_text())
        policy['approvals'][str(self.project)]['inactive_branches'] = True
        path.write_text(c.text_json(policy))
        before = self.controls()
        stale = self.machine('register', '--rebind', '--approve-plan', preview['data']['plan_hash'])
        self.assertEqual(stale['error']['code'], 'plan.stale')
        self.assertEqual(self.controls(), before)

        leaf = self.project / '.agents/skills/alpha'
        leaf.unlink()
        leaf.mkdir()
        collision = self.machine('register', '--rebind', '--dry-run')
        self.assertEqual(collision['error']['code'], 'target.collision')
        self.assertEqual(self.controls(), before)

    def test_installed_integration_and_compatibility_authority_follow_rebind(self):
        common = self.project / '.git'
        installed = dict(root=str(self.project), identity=c.identity(self.project), common=str(common),
                         common_identity=c.identity(common), mode='directory', interpreter=str(sys.executable),
                         program=str(self.entrypoint.parent), home=str(self.home))
        installed['identity']['device'] += 1
        installed['common_identity']['device'] += 1
        path = self.home / 'integrations.json'
        path.write_text(c.text_json(dict(schema_version=1, installations={str(self.project): installed})))
        self.renumber()
        old = json.loads((self.home / 'state.json').read_text())['projects'][str(self.project)]['root_identity']
        override = dict(root=str(self.project), identity=old, coordinate='agentskills/alpha', reason='fixture', agents=['codex'])
        path = self.home / 'selection-policy.json'
        path.write_text(c.text_json(dict(schema_version=1, enabled_agents=['claude', 'codex'], overrides=[override])))
        self.approved()
        actual = json.loads((self.home / 'integrations.json').read_text())['installations'][str(self.project)]
        self.assertEqual(actual, dict(installed, identity=c.directory_identity(self.project), common_identity=c.directory_identity(common)))
        actual = json.loads(path.read_text())['overrides'][0]
        self.assertEqual(actual, dict(override, identity=c.directory_identity(self.project)))

    def test_interrupted_controls_complete_or_rollback_without_new_authority(self):
        wrapper = self.base / 'interrupt.py'
        wrapper.write_text('import sys, os\n' + f'sys.path.insert(0, {str(ENTRY.parent)!r})\n' +
                           'import mask, mask_fs\n' +
                           'mask_fs.checkpoint = lambda label: os._exit(79) if label == "rebind-control" else None\n' +
                           'sys.exit(mask.main())\n')
        for mode in ('rollback', 'complete'):
            with self.subTest(mode=mode):
                self.renumber()
                before = self.controls()
                preview = self.machine('register', '--rebind', '--dry-run')
                self.entrypoint = wrapper
                try:
                    crash = self.raw('register', '--rebind', '--approve-plan', preview['data']['plan_hash'], '--json')
                finally:
                    self.entrypoint = ENTRY
                self.assertEqual(crash.returncode, 79)
                pending_path = self.home / 'pending.json'
                self.assertTrue(pending_path.is_file())
                self.assertTrue(self.machine('recover', '--inspect')['ok'])
                recovered = self.machine('recover', '--' + mode)
                self.assertTrue(recovered['ok'], recovered)
                self.assertFalse((self.home / 'pending.json').exists())
                if mode == 'rollback':
                    self.assertEqual(self.controls(), before)
                    self.approved()
                self.assertTrue(self.machine('status', '--check')['ok'])

    def test_ordinary_journal_cannot_replace_the_registered_binding(self):
        original = self.entrypoint
        wrapper = self.base / 'interrupt-install.py'
        wrapper.write_text('import os, sys\n' + f'sys.path.insert(0, {str(original.parent)!r})\n' +
                           'import mask, mask_fs\n' +
                           'mask_fs.checkpoint = lambda label: os._exit(79) if label == "intent" else None\n' +
                           'sys.exit(mask.main())\n')
        self.entrypoint = wrapper
        try:
            run = self.raw('install', 'beta', '--no-update', '--json')
        finally:
            self.entrypoint = original
        self.assertEqual(run.returncode, 79, (run.stdout, run.stderr))
        pending = self.home / 'pending.json'
        exact = pending.read_bytes()
        journal = json.loads(exact)
        binding = journal['after_state']['projects'][str(self.project)]['root_identity']
        if 'volume_uuid' in binding:
            del binding['volume_uuid']
        else:
            binding['device'] += 1
        journal['after_state_text'] = c.text_json(journal['after_state'])
        pending.write_text(c.text_json(journal))
        result = self.machine('recover', '--complete')
        self.assertEqual(result['error']['code'], 'recovery.conflict')
        self.assertFalse((self.project / '.agents/skills/beta').exists())
        pending.write_bytes(exact)
        self.assertTrue(self.machine('recover', '--rollback')['ok'])

    def test_new_override_observes_the_directory_of_a_legacy_registration(self):
        state_path = self.home / 'state.json'
        state = c.read_json(state_path)
        state['projects'][str(self.project)]['root_identity'] = c.identity(self.project)
        state_path.write_text(c.text_json(state))
        before = state_path.read_bytes()
        command = ('compatibility', 'override', 'agentskills/alpha', '--project', self.project,
                   '--agent', 'claude', '--reason', 'Fixture override')
        self.assertTrue(self.machine(*command)['ok'])
        [override] = c.read_json(self.home / 'selection-policy.json')['overrides']
        self.assertEqual(override['identity'], c.directory_identity(self.project))
        self.assertEqual(state_path.read_bytes(), before)
        self.assertFalse(self.machine(*command)['changed'])

    @unittest.skipIf(os.name == 'nt', 'POSIX terminal required')
    def test_terminal_decline_and_confirmation(self):
        self.renumber()
        before = self.controls()
        code, text = self.terminal('register', '--rebind', answer=b'n\n')
        self.assertEqual(code, 4, text)
        self.assertEqual(self.controls(), before)
        code, text = self.terminal('register', '--rebind', answer=b'y\n')
        self.assertEqual(code, 0, text)
        self.assertEqual(text.count('[y/N]'), 1)
        self.assertTrue(self.machine('status', '--check')['ok'])


class ReviewedRebindRecovery(PublicFixture):
    volume = '12345678-1234-1234-1234-123456789abc'
    other_volume = 'abcdef12-1234-1234-1234-123456789abc'

    def setUp(self):
        super().setUp()
        self.entrypoint = self.base / 'rebind-fixture.py'
        self.entrypoint.write_text(f"""
import os, sys
sys.path.insert(0, os.environ.get('MASK_FIXTURE_PROGRAM_ROOT', {str(ENTRY.parent)!r}))

import mask, mask_core, mask_fs

observe = mask_core.directory_identity

def fixture_identity(path):
    actual = observe(path)
    result = dict(device=actual['device'] + int(os.environ['MASK_FIXTURE_DEVICE_SHIFT']), inode=actual['inode'])
    volume = ({self.other_volume!r} if str(path) == os.environ.get('MASK_FIXTURE_OTHER_VOLUME_AT')
              else os.environ['MASK_FIXTURE_VOLUME'])
    if volume:
        result['volume_uuid'] = volume
    return result

mask_core.directory_identity = fixture_identity
if os.environ.get('MASK_FIXTURE_INTERRUPT'):
    mask_fs.checkpoint = lambda label: os._exit(79) if label == 'rebind-control' else None
raise SystemExit(mask.main())
""")
        self.observation = dict(MASK_FIXTURE_DEVICE_SHIFT='0', MASK_FIXTURE_VOLUME=self.volume)
        self.assertTrue(self.machine('install', 'alpha', '--no-update')['ok'])

    def environment(self, extra=None):
        return super().environment(dict(getattr(self, 'observation', {}), **(extra or {})))

    def approve(self, *args):
        preview = self.machine(*args, '--dry-run')
        self.assertTrue(preview['ok'], preview)
        result = self.machine(*args, '--approve-plan', preview['data']['plan_hash'])
        self.assertTrue(result['ok'], result)

    def controls(self):
        return {name: (self.home / name).read_bytes() for name in ('state.json', 'integration.json')}

    def interrupt(self, preview, **env):
        result = self.raw('register', '--rebind', '--approve-plan', preview['plan_hash'], '--json',
                          env=dict(env, MASK_FIXTURE_INTERRUPT='1'))
        self.assertEqual(result.returncode, 79, (result.stdout, result.stderr))
        return self.home / 'pending.json'

    def assert_recovery_refuses(self, pending, **env):
        controls, journal = self.controls(), pending.read_bytes()
        for mode in ('inspect', 'complete', 'rollback'):
            with self.subTest(mode=mode):
                run = self.raw('recover', '--' + mode, '--json', env=env)
                self.assertEqual(run.returncode, 8, run.stdout)
                self.assertEqual(run.stderr, '')
                self.assertEqual(json.loads(run.stdout)['error']['code'], 'recovery.conflict')
                self.assertEqual(self.controls(), controls)
                self.assertEqual(pending.read_bytes(), journal)

    def test_reviewed_fallback_recovers_when_the_known_uuid_returns(self):
        self.approve('integration', 'approve', '--project', self.project)
        before = self.controls()
        self.observation.update(MASK_FIXTURE_DEVICE_SHIFT='1', MASK_FIXTURE_VOLUME='')
        for mode in ('rollback', 'complete'):
            with self.subTest(mode=mode):
                result = self.machine('register', '--rebind', '--dry-run')
                self.assertTrue(result['ok'], result)
                preview = result['data']
                self.assertIsNone(preview['observations'][str(self.project)]['volume_uuid'])
                self.assertEqual(preview['rebind']['after']['volume_uuid'], self.volume)
                self.assertTrue(preview['rebind']['after']['device_fallback'])
                pending = self.interrupt(preview)
                self.assertNotEqual(self.controls()['state.json'], before['state.json'])
                self.assertEqual(self.controls()['integration.json'], before['integration.json'])
                matching = {'MASK_FIXTURE_VOLUME': self.volume}
                inspection = self.machine('recover', '--inspect', env=matching)
                self.assertTrue(inspection['ok'], inspection)
                journal = inspection['data']['pending']
                self.assertEqual(journal['observations'], preview['observations'])
                self.assert_recovery_refuses(pending, MASK_FIXTURE_VOLUME=self.other_volume)
                self.assert_recovery_refuses(pending, MASK_FIXTURE_DEVICE_SHIFT='2', **matching)
                recovered = self.machine('recover', '--' + mode, env=matching)
                self.assertTrue(recovered['ok'], recovered)
                self.assertFalse(pending.exists())
                expected = before if mode == 'rollback' else {name: journal['after'][name].encode() for name in before}
                self.assertEqual(self.controls(), expected)

    def test_fallback_cannot_accept_a_previously_unknown_uuid_during_recovery(self):
        self.assertTrue(self.machine('unregister')['ok'])
        self.observation['MASK_FIXTURE_VOLUME'] = ''
        self.assertTrue(self.machine('register')['ok'])
        self.approve('integration', 'approve', '--project', self.project)
        self.observation['MASK_FIXTURE_DEVICE_SHIFT'] = '1'
        preview = self.machine('register', '--rebind', '--dry-run')['data']
        self.assertNotIn('volume_uuid', preview['rebind']['before'])
        pending = self.interrupt(preview)
        self.assert_recovery_refuses(pending, MASK_FIXTURE_VOLUME=self.volume)
        self.assertTrue(self.machine('recover', '--rollback')['ok'])
        self.assertFalse(pending.exists())

    def test_recovery_after_origin_added_without_reviewed_repository_edits(self):
        self.approve('integration', 'approve', '--repository', self.upstream, '--under', self.base)
        before = self.controls()
        project_files = [self.project / name for name in ('.mask.json', '.mask.lock.json')]
        project_bytes = [path.read_bytes() for path in project_files]
        skill_link = self.project / '.agents/skills/alpha'
        link_text = os.readlink(skill_link)
        self.observation.update(MASK_FIXTURE_DEVICE_SHIFT='1', MASK_FIXTURE_VOLUME='')
        for mode, transaction in (('rollback', 'rolled_back'), ('complete', 'committed')):
            preview = self.machine('register', '--rebind', '--dry-run')['data']
            self.assertEqual(preview['files'], ['state.json'])
            self.assertNotIn('repository_boundaries', preview)
            pending = self.interrupt(preview)
            journal_bytes = pending.read_bytes()
            journal = json.loads(journal_bytes)
            self.assertIsNone(journal['repository'])
            after = {name: journal['after'][name].encode() for name in before}
            self.assertNotEqual(after['state.json'], before['state.json'])
            self.assertEqual(after['integration.json'], before['integration.json'])
            self.assertEqual(self.controls(), after)

            self.git(self.project, 'remote', 'add', 'origin', str(self.upstream))
            inspection = self.machine('recover', '--inspect')
            self.assertEqual(self.controls(), after)
            self.assertEqual(pending.read_bytes(), journal_bytes)
            recovered = self.machine('recover', '--' + mode)
            self.assertTrue(recovered['ok'], (mode, recovered))
            self.assertEqual(recovered['transaction'], transaction)
            self.assertTrue(inspection['ok'], inspection)
            self.assertEqual(inspection['data']['pending'], journal)
            self.assertEqual(self.controls(), before if mode == 'rollback' else after)
            self.assertFalse(pending.exists())
            self.assertEqual(self.git(self.project, 'remote', 'get-url', 'origin'), str(self.upstream))
            self.assertEqual([path.read_bytes() for path in project_files], project_bytes)
            self.assertEqual(os.readlink(skill_link), link_text)
            self.git(self.project, 'remote', 'remove', 'origin')

    def test_recovery_after_origin_changed_with_unchanged_reviewed_boundary(self):
        self.git(self.project, 'remote', 'add', 'origin', str(self.upstream))
        self.observation.update(MASK_FIXTURE_DEVICE_SHIFT='1', MASK_FIXTURE_VOLUME='')
        self.approve('integration', 'approve', '--repository', self.upstream, '--under', self.base)
        before = self.controls()
        preview = self.machine('register', '--rebind', '--dry-run')['data']
        self.assertEqual(preview['files'], ['state.json'])
        self.assertNotIn('repository_boundaries', preview)
        pending = self.interrupt(preview)
        journal = json.loads(pending.read_bytes())
        self.assertEqual(journal['repository'], str(self.upstream))
        self.assertIn(str(self.base), journal['observations'])

        self.git(self.project, 'remote', 'set-url', 'origin', str(self.source))
        self.assert_recovery_refuses(pending, MASK_FIXTURE_OTHER_VOLUME_AT=str(self.base))
        self.assertTrue(self.machine('recover', '--rollback')['ok'])
        self.assertEqual(self.controls(), before)
        self.assertFalse(pending.exists())

    def test_project_rebind_migrates_matching_ancestor_repository_boundaries(self):
        self.git(self.project, 'remote', 'add', 'origin', str(self.upstream))
        sibling = self.base / 'sibling'
        self.git(self.base, 'clone', '-q', str(self.upstream), str(sibling))
        fixtures = ((self.upstream, self.base), (self.source, self.base),
                    (self.source, self.project), (self.upstream, self.personal))
        for repository, boundary in fixtures:
            self.approve('integration', 'approve', '--repository', repository, '--under', boundary)
        self.assertTrue(self.machine('integration', 'inspect', '--project', self.project)['data']['approved'])
        before = self.controls()
        self.observation.update(MASK_FIXTURE_DEVICE_SHIFT='1', MASK_FIXTURE_VOLUME='')
        self.assertFalse(self.machine('integration', 'inspect', '--project', self.project)['data']['approved'])
        self.assertFalse(self.machine('integration', 'inspect', '--project', sibling)['data']['approved'])
        result = self.machine('register', '--rebind', '--dry-run')
        self.assertTrue(result['ok'], result)
        preview = result['data']
        self.assertEqual(self.controls(), before)
        self.assertEqual(preview['files'], ['state.json', 'integration.json'])
        self.assertEqual(set(preview['observations']), {str(self.project), str(self.base)})
        self.assertNotEqual(preview['observations'][str(self.base)]['inode'], preview['observations'][str(self.project)]['inode'])
        [change] = preview['repository_boundaries']
        self.assertEqual((change['repository'], change['under']), (str(self.upstream), str(self.base)))
        self.assertEqual(change['after'], dict(preview['observations'][str(self.base)],
                                               volume_uuid=self.volume, device_fallback=True))
        human = self.human('register', '--rebind', '--dry-run')
        self.assertEqual(human.returncode, 0, human.stderr)
        self.assertIn(str(self.upstream), human.stdout)
        self.assertIn('other checkouts', human.stdout)
        self.git(self.project, 'remote', 'set-url', 'origin', str(self.source))
        stale = self.machine('register', '--rebind', '--approve-plan', preview['plan_hash'])
        self.assertEqual(stale['error']['code'], 'plan.stale', stale)
        self.assertEqual(self.controls(), before)
        self.git(self.project, 'remote', 'set-url', 'origin', str(self.upstream))
        pending = self.interrupt(preview)
        self.assertEqual(self.controls()['integration.json'], before['integration.json'])
        self.git(self.project, 'remote', 'set-url', 'origin', str(self.source))
        self.assert_recovery_refuses(pending)
        self.git(self.project, 'remote', 'set-url', 'origin', str(self.upstream))
        self.assert_recovery_refuses(pending, MASK_FIXTURE_OTHER_VOLUME_AT=str(self.base))
        self.assertTrue(self.machine('recover', '--complete')['ok'])
        self.assertFalse(pending.exists())
        self.assertTrue(self.machine('integration', 'inspect', '--project', self.project)['data']['approved'])
        self.assertTrue(self.machine('status', '--project', self.project, '--check')['ok'])
        self.assertTrue(self.machine('integration', 'inspect', '--project', sibling)['data']['approved'])
        previous = json.loads(before['integration.json'])['repositories']
        updated = json.loads(self.controls()['integration.json'])['repositories']
        self.assertEqual(updated, [dict(entry, identity=change['after'])
                                  if entry['repository'] == change['repository'] and entry['under'] == change['under']
                                  else entry for entry in previous])

    def test_preexisting_v2_journal_recovers_its_original_boundary_edits(self):
        revision = subprocess.run(['git', '-C', str(ENTRY.parent), 'cat-file', '-e', PRE_INHERITED_REBIND + '^{commit}'],
                                  capture_output=True, timeout=10)
        if revision.returncode:
            self.skipTest('the pre-correction CLI revision is unavailable in this checkout')
        archive, older = self.base / 'previous.tar', self.base / 'previous'
        self.git(ENTRY.parent, 'archive', '--output', str(archive), PRE_INHERITED_REBIND)
        shutil.unpack_archive(archive, older)
        old_program = {'MASK_FIXTURE_PROGRAM_ROOT': str(older)}
        # Preexisting machine state before the gemini adapter existed only targeted claude and codex.
        self.assertTrue(self.machine('project', 'set-targets', 'claude', 'codex')['ok'])
        self.git(self.project, 'remote', 'add', 'origin', str(self.upstream))
        self.approve('integration', 'approve', '--repository', self.upstream, '--under', self.base)
        self.approve('integration', 'approve', '--repository', self.source, '--under', self.project)
        before = self.controls()
        self.observation.update(MASK_FIXTURE_DEVICE_SHIFT='1', MASK_FIXTURE_VOLUME='')
        preview = self.machine('register', '--rebind', '--dry-run', env=old_program)['data']
        self.assertEqual(set(preview['observations']), {str(self.project)})
        pending = self.interrupt(preview, **old_program)
        self.observation['MASK_FIXTURE_VOLUME'] = self.volume
        inspection = self.machine('recover', '--inspect')
        self.assertTrue(inspection['ok'], inspection)
        journal = inspection['data']['pending']
        self.assertEqual(journal['schema_version'], 2)
        self.assertNotIn('repository', journal)
        self.assertTrue(self.machine('recover', '--complete')['ok'])
        self.assertFalse(pending.exists())
        self.assertEqual(self.controls(), {name: journal['after'][name].encode() for name in before})
        self.observation['MASK_FIXTURE_VOLUME'] = ''
        approval = self.machine('integration', 'inspect', '--project', self.project)['data']['approved']
        self.assertFalse(approval)
