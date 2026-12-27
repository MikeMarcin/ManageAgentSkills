"""Reuse of approved setup in linked worktrees through the public CLI (RFC-MASK-0030)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

from tests.public_support import ENTRY
from tests.support import TAP
from tests.test_worktree_roles import GENERATOR, WorktreeFixture

SKILL = 'implement-rfc'
COORDINATE = TAP + '/' + SKILL
ROLES = ('.codex/agents/rfc-implementer.toml', '.claude/agents/rfc-implementer.md')
# The route input reaches the role, so output proves that the worktree's own inputs were used.
VARIANT = GENERATOR.replace("    (directory / name)", """    text += '# version 1 route ' + json.loads((args.repo_root / 'settings.json').read_text())['route'] + '\\n'
    if (args.repo_root / 'optional.txt').is_file() and 'fail' in (args.repo_root / 'optional.txt').read_text():
        raise SystemExit(3)
    (directory / name)""")
INJECT = """
import os, sys
sys.path.insert(0, sys.argv[1])
import mask, mask_fs
from pathlib import Path
seen = []
def checkpoint(label):
    if label == sys.argv[2] and not seen:
        seen.append(label)
        exec(sys.argv[3])
mask_fs.checkpoint = checkpoint
raise SystemExit(mask.main(sys.argv[4:]))
"""


class SetupReuseTests(WorktreeFixture):
    generator = VARIANT
    skills = (SKILL,)

    def setUp(self):
        super().setUp()
        self.assertEqual(self.launches(), [str(self.project)])

    def bootstrap(self):
        # A development link later needs the tap to name its authoring checkout.
        self.git(self.source, 'remote', 'add', 'origin', str(self.upstream))
        self.assert_ok(self.machine('tap', TAP, self.upstream, '--checkout', self.source))

    def grant(self, *extra):
        return self.apply('integration', 'approve', '--project', self.project, '--linked-worktrees', '--reuse-setup', SKILL, *extra)

    def release(self, *, version='2', action=None):
        """Publish newer package bytes and a branch of the project that locks them, both made on another device."""
        package = self.source / 'skills' / SKILL
        script = package / 'generate.py'
        script.write_text(script.read_text().replace('# version 1 ', f'# version {version} '))
        if action:
            workflow = json.loads((package / 'mask-workflow.json').read_text())
            workflow['setup'].append(dict(workflow['setup'][0], id=action))
            workflow['native_roles'].append(dict(agent='claude', name='second-role', setup=action))
            self.write_json(package / 'mask-workflow.json', workflow)
        self.publish('Newer setup')
        self.other = self.base / 'other device'
        env = dict(MASK_HOME=str(self.base / 'other machine'))
        self.git(self.base, 'clone', '-q', str(self.project), str(self.other))
        self.git(self.other, 'config', 'user.name', 'Fixture')
        self.git(self.other, 'config', 'user.email', 'fixture@example.invalid')
        self.git(self.other, 'switch', '-qc', 'newer')
        self.write_json(self.other / 'settings.json', {'route': 'changed on the branch'})
        def call(*args):
            return self.assert_ok(self.machine(*args, env=env, cwd=self.other))
        def reviewed(*args):
            call(*args, '--approve-plan', call(*args, '--dry-run')['plan_hash'])
        call('tap', TAP, self.upstream)
        call('tap', 'fetch', TAP)
        reviewed('register', '--project', self.other)
        reviewed('upgrade', '--project', self.other, '--offline')
        reviewed('repair', '--project', self.other, '--offline')
        self.git(self.other, 'commit', '-qam', 'Upgrade skills and change inputs')
        self.git(self.project, 'fetch', '-q', str(self.other), 'newer:newer')
        self.assert_ok(self.machine('tap', 'fetch', TAP))

    def personal_install(self):
        self.write_json(self.personal / 'settings.json', {'route': 'personal'})
        self.apply('install', SKILL, '--user', '--no-update')

    def worktree(self, name, ref='HEAD'):
        root = self.base / name
        self.git(self.project, '-c', f'core.hooksPath={os.devnull}', 'worktree', 'add', '-q', '--detach', str(root), ref)
        return root

    def runs(self, root):
        return self.launches().count(str(root))

    def recorded(self):
        return self.assert_ok(self.machine('integration', 'inspect', '--project', self.project))['approved_setup']

    def refused(self, root, reason, *, code='workflow.incomplete', runs=0):
        result = self.run_event(root)
        self.assertEqual(result['error']['code'], code, result)
        self.assertEqual([row['reason'] for row in result['data'].get('setup_reuse_refusals', [])], [reason] if reason else [], result['data'])
        self.assertNotIn('reused_setup', result['data'])
        self.assertIn('next_action', result['data'])
        self.assertEqual(self.runs(root), runs)
        return result

    def inject(self, root, label, code):
        return subprocess.run([sys.executable, '-B', '-c', INJECT, str(ENTRY.parent), label, code,
                               'integration', 'run', '--event', 'worktree-setup', '--offline', '--json'],
                              cwd=root, env=self.environment(), capture_output=True, text=True, timeout=60)

    def test_personal_approval_prepares_a_newer_worktree_of_a_stale_source(self):
        self.release()
        self.personal_install()
        self.apply('integration', 'approve', '--project', self.project, '--linked-worktrees')
        root = self.worktree('newer worktree', 'newer')
        before = self.recorded()
        self.assertEqual({row['approved_root'] for row in before}, {str(self.project), str(self.personal)})
        self.assertEqual(len({row['package_sha256'] for row in before}), 2)
        # Control: the same command and state fail when only the grant is absent.
        control = self.refused(root, 'not_granted')
        self.assertEqual(control['data']['next_action']['kind'], 'review_setup')
        self.assertFalse(any((root / path).exists() for path in ROLES))

        self.grant()
        fresh = self.worktree('fresh worktree', 'newer')
        for checkout in (root, fresh):
            preview = self.run_event(checkout, '--dry-run')
            self.assert_ok(preview)
            self.assertTrue(preview['would_change'])
            self.assertEqual(preview['data']['setup']['actions'][0]['state'], 'would_run')
            self.assertEqual(self.runs(checkout), 0)
            prepared = self.assert_ok(self.run_event(checkout))
            self.assertEqual(self.runs(checkout), 1)
            self.assertEqual(prepared['filesystem_check'], 'passed')
            used, = prepared['reused_setup']
            self.assertEqual((used['source_root'], used['approved_root'], used['action']), (str(self.project), str(self.personal), 'generate'))
            self.assert_ok(self.machine('status', '--project', checkout, '--check'))
            self.assertEqual(self.native(checkout), self.native(self.other))
            self.assertIn('version 2 route changed on the branch', (checkout / ROLES[0]).read_text())
            repeated = self.run_event(checkout)
            self.assert_ok(repeated)
            self.assertFalse(repeated['changed'])
            self.assertEqual(self.runs(checkout), 1)
        self.assertEqual(self.recorded(), before)

    def test_unapproved_version_stops_until_its_offered_review_completes(self):
        self.release()
        self.grant()
        root = self.worktree('unapproved', 'newer')
        result = self.refused(root, 'not_approved')
        human = self.human('integration', 'run', '--event', 'worktree-setup', '--offline', cwd=root)
        self.assertEqual(human.returncode, 4)
        self.assertIn('never approved on this device', human.stderr)
        self.assertEqual(len(self.recorded()), 1)
        argv = result['data']['next_action']['approval_argv'][2:]
        self.assert_ok(self.machine(*[arg for arg in argv if arg != '--json']))
        self.assertEqual(self.runs(root), 1)
        self.assertEqual({row['approved_root'] for row in self.recorded()}, {str(self.project), str(root)})
        after = self.worktree('after review', 'newer')
        self.assert_ok(self.run_event(after))
        self.assertEqual(self.runs(after), 1)

    def test_an_action_added_later_needs_its_own_grant(self):
        self.release(action='second')
        self.personal_install()
        self.grant()
        root = self.worktree('added action', 'newer')
        row = self.refused(root, 'action_not_granted')['data']['setup_reuse_refusals'][0]
        self.assertEqual(row['actions'], ['generate', 'second'])
        self.apply('upgrade', '--project', self.project, '--offline')
        self.refused(root, 'action_not_granted')
        granted = self.grant()['reusable_setup'][0]
        self.assertEqual([action['action'] for action in granted['actions']], ['generate', 'second'])
        self.assertEqual(len(self.assert_ok(self.run_event(root))['reused_setup']), 2)
        self.assertEqual(self.runs(root), 2)

    def test_authority_ends_with_the_source_grant_and_repository(self):
        self.grant()
        root = self.worktree('own approval')
        self.apply('integration', 'approve', '--project', root)
        self.assertEqual(self.apply('integration', 'approve', '--project', self.project, '--linked-worktrees')['approval']['reusable_setup'],
                         {COORDINATE: ['generate']})
        self.apply('integration', 'approve', '--project', self.project)
        self.refused(root, 'not_granted')
        self.grant()
        self.apply('integration', 'revoke', '--project', self.project)
        self.refused(root, 'not_granted')
        unapproved = self.worktree('no approval')
        self.refused(unapproved, None, code='integration.approval_required')
        self.grant()
        clone = self.base / 'another repository'
        self.git(self.base, 'clone', '-q', str(self.project), str(clone))
        self.apply('integration', 'approve', '--project', clone)
        self.refused(clone, 'not_linked_worktree')
        nested = self.base / 'worktree of another repository'
        self.git(clone, 'worktree', 'add', '-q', '--detach', str(nested))
        self.apply('integration', 'approve', '--project', nested)
        self.refused(nested, 'not_granted')
        # The approving checkout itself still uses ordinary review.
        (self.project / ROLES[0]).unlink()
        self.refused(self.project, 'not_linked_worktree', runs=1)
        self.assert_ok(self.run_event(root))

    def test_inputs_and_existing_role_files_stop_setup(self):
        self.grant()
        missing = self.worktree('missing input')
        (missing / 'settings.json').unlink()
        self.assertEqual(self.refused(missing, 'inputs_unavailable')['data']['next_action']['kind'], 'provide_inputs')
        unmanaged = self.worktree('unmanaged')
        path = unmanaged / ROLES[0]
        path.parent.mkdir(parents=True)
        path.write_text('mine\n')
        self.assertEqual(self.refused(unmanaged, 'role_conflict')['data']['setup_reuse_refusals'][0]['paths'], [ROLES[0]])
        self.assertEqual(path.read_text(), 'mine\n')
        self.assertFalse((unmanaged / ROLES[1]).exists())
        edited = self.worktree('edited')
        self.assert_ok(self.run_event(edited))
        (edited / ROLES[0]).write_text('edited\n')
        self.refused(edited, 'role_conflict', runs=1)
        # A second, missing role must not let setup run beside the edited one.
        (edited / ROLES[1]).unlink()
        self.refused(edited, 'role_conflict', runs=1)
        # Nor may changed inputs turn the edited managed file into an ordinary setup target.
        self.write_json(edited / 'settings.json', {'route': 'changed'})
        self.refused(edited, 'role_conflict', runs=1)
        self.assertEqual((edited / ROLES[0]).read_text(), 'edited\n')
        # An unchanged managed output is regenerated for new inputs.
        changed = self.worktree('changed inputs')
        self.assert_ok(self.run_event(changed))
        self.write_json(changed / 'settings.json', {'route': 'changed'})
        self.assert_ok(self.run_event(changed))
        self.assertIn('route changed', (changed / ROLES[0]).read_text())
        self.assertEqual(self.runs(changed), 2)

    def test_development_links_are_never_granted_or_reused(self):
        self.grant()
        root = self.worktree('development')
        self.apply('register', '--project', root, '--offline')
        self.apply('skill', 'dev-link', COORDINATE, '--project', root, '--authoring-root', self.source)
        for path in ROLES:
            (root / path).unlink()
        # Readiness already refuses to reconcile a development link, before setup is considered.
        self.refused(root, None, code='dev_link.active', runs=1)
        self.apply('skill', 'dev-link', COORDINATE, '--project', self.project, '--authoring-root', self.source)
        refused = self.machine('integration', 'approve', '--project', self.project, '--linked-worktrees', '--reuse-setup', SKILL, '--dry-run')
        self.assertEqual(refused['error']['code'], 'integration.reuse_unavailable')

    def test_only_the_worktree_event_runs_reused_setup(self):
        self.grant()
        root = self.worktree('other events')
        self.assertFalse(self.machine('integration', 'run', '--event', 'worktree-setup', '--offline', '--check', cwd=root)['ok'])
        for event in ('startup', 'post-checkout', 'post-merge', 'post-rewrite', 'post-commit'):
            result = self.machine('integration', 'run', '--event', event, cwd=root)
            self.assertEqual(result['error']['code'], 'workflow.incomplete', result)
            self.assertNotIn('reused_setup', result['data'])
        self.assert_ok(self.run_event(root, '--dry-run'))
        self.assertEqual(self.runs(root), 0)

    def test_failed_and_declined_setup_create_no_record(self):
        before = self.recorded()
        self.release()
        failing = self.worktree('failing', 'newer')
        (failing / 'optional.txt').write_text('fail')
        plan = self.assert_ok(self.machine('register', '--project', failing, '--offline', '--dry-run'))
        failed = self.machine('register', '--project', failing, '--offline', '--approve-plan', plan['plan_hash'])
        self.assertEqual(failed['error']['code'], 'setup.failed')
        self.assertEqual(self.runs(failing), 1)
        self.assertEqual(self.recorded(), before)
        if os.name != 'nt':
            declined = self.worktree('declined', 'newer')
            code, transcript = self.terminal('register', '--project', declined, '--offline', answer=b'n\n')
            self.assertEqual(code, 4)
            self.assertIn('MASK remembers this setup version', transcript)
            self.assertEqual(self.recorded(), before)

    def test_partly_preserved_setup_creates_no_record(self):
        package = self.source / 'skills/alpha'
        descriptor = package / 'mask-workflow.json'
        descriptor.write_text(descriptor.read_text().replace('alternate-role', 'rfc-implementer'))
        (package / 'generate.py').write_text((package / 'generate.py').read_text().replace('# version 1 ', '# another producer '))
        self.publish('Two skills produce the same role')
        self.assert_ok(self.machine('tap', 'fetch', TAP))
        before = self.recorded()
        project = self.base / 'conflicting project'
        self.git(self.base, 'init', '-q', str(project))
        self.write_json(project / 'settings.json', {'route': 'test'})
        args = ('install', SKILL, 'alpha', '--project', project, '--no-update')
        plan = self.assert_ok(self.machine(*args, '--dry-run'))
        result = self.machine(*args, '--approve-plan', plan['plan_hash'])
        self.assertIn('partial', [row['state'] for row in result['data']['setup']['actions']], result)
        self.assertEqual(self.recorded(), before)

    def test_reviewed_roles_still_restore_without_running_setup(self):
        self.grant('--reuse-roles', SKILL)
        root = self.worktree('reviewed roles')
        prepared = self.assert_ok(self.run_event(root))
        self.assertEqual(len(prepared['reused_roles']), 1)
        self.assertNotIn('reused_setup', prepared)
        self.assertEqual(self.runs(root), 0)
        changed = self.worktree('different inputs')
        self.write_json(changed / 'settings.json', {'route': 'changed'})
        self.assertEqual(len(self.assert_ok(self.run_event(changed))['reused_setup']), 1)
        self.assertEqual(self.runs(changed), 1)

    def test_interrupted_reuse_recovers_without_rerunning_setup(self):
        self.grant()
        before = self.recorded()
        for label, runs in (('setup.launched', 0), ('setup.exited', 1), ('native_role', 1)):
            root = self.worktree('interrupted at ' + label)
            run = self.inject(root, label, 'os._exit(97)')
            self.assertEqual(run.returncode, 97, run.stdout + run.stderr)
            self.assertEqual(self.run_event(root)['error']['code'], 'recovery.required')
            self.assertEqual(self.runs(root), runs)
            self.apply('repair', '--project', root, '--offline')
            self.assertEqual(self.runs(root), runs)
            self.assert_ok(self.run_event(root))
            self.assertEqual(self.runs(root), 1 if label == 'native_role' else runs + 1)
        self.assertEqual(self.recorded(), before)

    def test_changes_before_launch_stop_the_run(self):
        self.grant()
        record, = (self.home / 'approved-setup').glob('*.json')
        policy = self.home / 'integration.json'
        lock = json.loads((self.project / '.mask.lock.json').read_text())
        package = self.home / 'store/v1' / lock['packages'][0]['payload_digest'][7:] / 'payload' / SKILL / 'generate.py'
        def rewrite(path, expression):
            return f"p = Path({str(path)!r}); os.chmod(p, 0o600); p.write_text(({expression})(p.read_text()))"
        without_grant = 'lambda text: __import__("json").dumps({**(v := __import__("json").loads(text)), "approvals": {k: {n: i for n, i in e.items() if n != "reusable_setup"} for k, e in v["approvals"].items()}})'
        cases = [('input', None, rewrite('settings.json', 'lambda text: \'{"route": "late"}\'')),
                 ('role', None, "p = Path('.codex/agents/rfc-implementer.toml'); p.parent.mkdir(parents=True, exist_ok=True); p.write_text('late')"),
                 ('record', record, f"Path({str(record)!r}).unlink()"),
                 ('grant', policy, rewrite(policy, without_grant)),
                 ('package', package, rewrite(package, 'lambda text: text + "# changed"'))]
        for name, path, code in cases:
            with self.subTest(name):
                root = self.worktree('late ' + name)
                original = path.read_bytes() if path else None
                run = self.inject(root, 'setup.launched', code)
                if path:
                    path.write_bytes(original)
                result = json.loads(run.stdout)
                self.assertEqual((run.returncode, result['error']['code']), (4, 'plan.stale'), result['error'])
                self.assertEqual(self.runs(root), 0)
                self.assertFalse((self.home / 'pending.json').exists())
                self.assertFalse((root / ROLES[1]).exists())

    def test_grant_review_inspection_and_capabilities(self):
        args = ('integration', 'approve', '--project', self.project, '--linked-worktrees', '--reuse-setup', COORDINATE)
        preview = self.assert_ok(self.machine(*args, '--dry-run'))
        granted, = preview['reusable_setup']
        self.assertEqual((granted['coordinate'], granted['source_root']), (COORDINATE, str(self.project)))
        self.assertTrue(granted['actions'][0]['path'].endswith('generate.py'))
        self.assertIn('not sandboxed', preview['setup_reuse_terms'])
        human = self.human(*args, '--dry-run').stdout
        for text in ('generate.py', granted['package_sha256'][7:19], 'without another review', 'not sandboxed', granted['common_dir']):
            self.assertIn(text, human)
        self.assertEqual(self.machine(*args)['error']['code'], 'confirmation.required')
        self.assertEqual(self.machine('integration', 'approve', '--project', self.project, '--reuse-setup', SKILL)['error']['code'], 'invocation.invalid')
        # An installation from before records existed needs no new setup run.
        shutil.rmtree(self.home / 'approved-setup')
        self.assertEqual(self.recorded(), [])
        self.assert_ok(self.machine(*args, '--approve-plan', preview['plan_hash']))
        self.assertEqual(len(self.recorded()), 1)
        self.assertEqual(self.runs(self.project), 1)
        repeated = self.machine(*args, '--dry-run')
        self.assertFalse(repeated['would_change'])
        inspected = self.assert_ok(self.machine('integration', 'inspect', '--project', self.worktree('inspected')))
        self.assertEqual([(row['source_root'], row['actions']) for row in inspected['reusable_setup']], [(str(self.project), ['generate'])])
        self.assertIn('reusable setup: ' + COORDINATE, self.human('integration', 'inspect', '--project', self.project).stdout)
        capabilities = self.assert_ok(self.machine('capabilities'))
        self.assertTrue(capabilities['workflow']['worktree_setup']['reusable_setup'])
        # The reviewed package is part of the plan.
        self.release()
        stale = self.assert_ok(self.machine(*args, '--dry-run'))
        self.apply('upgrade', '--project', self.project, '--offline')
        self.assertEqual(self.machine(*args, '--approve-plan', stale['plan_hash'])['error']['code'], 'plan.stale')

    def test_cleanup_drops_only_records_for_absent_packages(self):
        self.grant()
        self.release()
        self.apply('upgrade', '--project', self.project, '--offline')
        self.assertEqual(len(self.recorded()), 2)
        def candidates(kind):
            return [row['path'] for row in self.assert_ok(self.machine('cleanup', '--dry-run'))['candidates'] if row['kind'] == kind]
        self.assertEqual((len(candidates('artifact')), candidates('approved-setup')), (1, []))
        self.apply('cleanup')
        self.assertEqual(len(candidates('approved-setup')), 1)
        self.apply('cleanup')
        row, = self.recorded()
        self.assertIn(row['payload_digest'], (self.project / '.mask.lock.json').read_text())
        self.assertEqual(candidates('approved-setup'), [])

    def test_damaged_or_unwritable_records_only_affect_reuse(self):
        self.grant()
        record, = (self.home / 'approved-setup').glob('*.json')
        value = json.loads(record.read_text())
        for text in ('{', json.dumps(dict(value, action='other')), json.dumps(dict(value, extra=True))):
            record.write_text(text)
            self.assertEqual(self.recorded()[0]['state'], 'unavailable')
        root = self.worktree('damaged')
        self.refused(root, 'record_invalid')
        self.assertIn(str(record), [row['path'] for row in self.assert_ok(self.machine('cleanup', '--dry-run'))['preserved']])
        self.apply('repair', '--project', root, '--offline')
        self.assertEqual(self.recorded()[0]['approved_root'], str(root))
        self.assert_ok(self.run_event(self.worktree('healed')))
        shutil.rmtree(self.home / 'approved-setup')
        (self.home / 'approved-setup').write_text('occupied')
        blocked = self.worktree('unwritable')
        self.refused(blocked, 'record_invalid')
        plan = self.assert_ok(self.machine('repair', '--project', blocked, '--offline', '--dry-run'))
        applied = self.machine('repair', '--project', blocked, '--offline', '--approve-plan', plan['plan_hash'])
        self.assert_ok(applied)
        self.assertEqual([row['code'] for row in applied['warnings']], ['setup.approval_not_recorded'])


if __name__ == '__main__':
    unittest.main()
