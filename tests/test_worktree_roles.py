"""Public worktree setup, including reviewed reuse, setup fallback and recovery."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from tests.public_support import PublicFixture, ENTRY
from tests.support import TAP


GENERATOR = """
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
for arg in ('repo-root', 'output-root', 'request-file'):
    parser.add_argument('--' + arg, type=Path, required=True)
args = parser.parse_args()
with Path({sentinel!r}).open('a', encoding='utf-8') as stream:
    stream.write(str(args.repo_root) + '\\n')
for role in json.loads(args.request_file.read_text())['native_roles']:
    agent, name = role['agent'], role['name']
    directory = args.output_root / agent
    directory.mkdir(exist_ok=True)
    if agent == 'codex':
        name, text = name + '.toml', 'name = "%s"\\nmodel = "fixture-model"\\n' % name
    else:
        name, text = name + '.md', '---\\nname: %s\\nmodel: inherit\\n---\\nFixture only.\\n' % name
    if (args.repo_root / 'optional.txt').is_file():
        text += '# different generated definition\\n'
    (directory / name).write_text(text, encoding='utf-8')
"""


class WorktreeFixture(PublicFixture):
    """A prepared source checkout whose generated roles stay outside Git."""

    generator = GENERATOR
    skills = ('implement-rfc', 'alpha', 'beta')

    def setUp(self):
        super().setUp()
        self.sentinel = self.base / 'setup-count'
        for skill, name in (('implement-rfc', 'rfc-implementer'), ('alpha', 'alternate-role')):
            package = self.source / 'skills' / skill
            shutil.rmtree(package)
            package.mkdir()
            (package / 'SKILL.md').write_text(f'---\nname: {skill}\ndescription: Fixture roles\n---\n')
            (package / 'generate.py').write_text(self.generator.format(sentinel=str(self.sentinel)))
            self.write_json(package / 'mask-workflow.json', dict(
                schema_version=1, inputs=[
                    dict(id='configuration', path='settings.json', kind='json', required=True),
                    dict(id='optional', path='optional.txt', kind='text', required=False)],
                native_roles=[dict(agent=agent, name=name, setup='generate') for agent in ('codex', 'claude')],
                setup=[dict(id='generate', entrypoint='generate.py', inputs=['configuration', 'optional'],
                            package_inputs=['generate.py'], parameters={'example': 1}, timeout_seconds=30,
                            effects='staged-native-roles')],
                profiles={'direct': {'native_roles': []}, 'worker': {'native_roles': [f'codex/{name}', f'claude/{name}']}}))
        self.publish('two staged role packages')
        self.assert_ok(self.machine('tap', 'fetch', TAP))
        self.git(self.project, 'config', 'user.name', 'Fixture')
        self.git(self.project, 'config', 'user.email', 'fixture@example.invalid')
        (self.project / '.gitignore').write_text('.agents/\n.codex/\n.claude/\n.mask/generated/\n')
        self.write_json(self.project / 'settings.json', {'route': 'test'})
        self.apply('install', *self.skills, '--project', self.project, '--no-update')
        self.git(self.project, 'add', '--', '.gitignore', 'settings.json', '.mask.json', '.mask.lock.json')
        self.git(self.project, 'commit', '-m', 'Lock checkout selections')

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding='utf-8')

    def assert_ok(self, result):
        self.assertTrue(result['ok'], result)
        return result['data']

    def apply(self, *args):
        plan = self.assert_ok(self.machine(*args, '--dry-run'))
        return self.assert_ok(self.machine(*args, '--approve-plan', plan['plan_hash']))

    def approve(self, *skills):
        args = ['integration', 'approve', '--project', self.project, '--linked-worktrees']
        for skill in skills:
            args.extend(('--reuse-roles', skill))
        return self.apply(*args)

    def sibling(self, name):
        root = self.base / name
        self.git(self.project, '-c', f'core.hooksPath={os.devnull}', 'worktree', 'add', '--detach', str(root))
        return root

    def run_event(self, root, *extra):
        return self.machine('integration', 'run', '--event', 'worktree-setup', '--offline', *extra, cwd=root)

    def launches(self):
        return self.sentinel.read_text().splitlines()

    def native(self, root):
        return {file.relative_to(root).as_posix(): file.read_bytes()
                for pattern in ('.*/agents/*', '.mask/generated/*/native-roles.lock.json')
                for file in root.glob(pattern)}


class WorktreeRolesTests(WorktreeFixture):
    def setUp(self):
        super().setUp()
        self.assertEqual(len(self.launches()), 2)

    def test_reviewed_source_repair_refreshes_identical_roles_for_new_worktrees(self):
        self.approve('implement-rfc', 'alpha')
        self.write_json(self.project / 'settings.json', {'route': 'test', 'links': ['new.md']})
        self.git(self.project, 'commit', '-am', 'Update project bookkeeping')
        sibling = self.sibling('new worktree')
        refused = self.run_event(sibling, '--dry-run')
        self.assertEqual(refused['error']['code'], 'workflow.incomplete')
        self.assertEqual(refused['data']['next_action']['command'], 'register')
        self.assertEqual(refused['data']['role_reuse_mismatches'], [
            dict(root=str(sibling), source_root=str(self.project), coordinate=TAP + '/' + skill,
                 fields=['inputs'], changed_inputs=['settings.json']) for skill in ('alpha', 'implement-rfc')])
        self.assertFalse(any(a['kind'] == 'integration.refresh_roles'
                             for a in refused['data']['next_action']['preview']['review']['actions']))
        human = self.human('integration', 'run', '--event', 'worktree-setup', '--offline', '--dry-run', cwd=sibling)
        self.assertEqual(human.returncode, 4)
        self.assertIn('differs in settings.json', human.stderr)
        repair = ('repair', '--project', self.project, '--offline')
        preview = self.assert_ok(self.machine(*repair, '--dry-run'))
        refreshes = [a for a in preview['review']['actions'] if a['kind'] == 'integration.refresh_roles']
        self.assertEqual(len(refreshes), 2)
        self.assertIn('linked worktrees', self.human(*repair, '--dry-run').stdout)
        self.assertEqual(self.machine(*repair)['error']['code'], 'confirmation.required')
        self.assertEqual(self.run_event(sibling, '--dry-run')['error']['code'], 'workflow.incomplete')
        self.assertEqual(len(self.launches()), 2)
        repaired = self.machine(*repair, '--approve-plan', preview['plan_hash'])
        self.assert_ok(repaired)
        self.assertEqual(len([a for a in repaired['actions'] if a['kind'] == 'integration.refresh_roles']), 2)
        self.assertEqual(len(self.launches()), 4)
        prepared = self.assert_ok(self.run_event(sibling))
        self.assertEqual({r['digest'] for r in prepared['reused_roles']}, {a['digest'] for a in refreshes})
        self.assertEqual(self.native(sibling), self.native(self.project))
        self.assertFalse(self.run_event(sibling)['changed'])
        self.assertEqual(len(self.launches()), 4)

    def test_only_previously_selected_sets_refresh_during_upgrade(self):
        self.approve('implement-rfc')
        self.write_json(self.project / 'settings.json', {'links': ['new.md']})
        self.git(self.project, 'commit', '-am', 'Update project bookkeeping')
        result = self.apply('upgrade', '--project', self.project, '--offline')
        approved = [a['coordinate'] for a in result['review']['actions'] if a['kind'] == 'integration.refresh_roles']
        self.assertEqual(approved, [TAP + '/implement-rfc'])
        root = self.sibling('partly approved')
        event = self.run_event(root)
        self.assertEqual(event['error']['code'], 'workflow.incomplete')
        self.assertEqual([row['coordinate'] for row in event['data']['reused_roles']], approved)
        self.assertTrue((root / '.codex/agents/rfc-implementer.toml').is_file())
        self.assertFalse((root / '.codex/agents/alternate-role.toml').exists())
        self.assertEqual(len(self.launches()), 4)

    def test_package_change_requires_separate_review_even_with_identical_roles(self):
        self.approve('implement-rfc', 'alpha')
        with (self.source / 'skills/alpha/SKILL.md').open('a') as skill:
            skill.write('New documentation.\n')
        self.publish('Update package documentation')
        self.assert_ok(self.machine('tap', 'fetch', TAP))
        self.write_json(self.project / 'settings.json', {'links': ['new.md']})
        plan = self.assert_ok(self.machine('upgrade', 'alpha', '--offline', '--dry-run'))
        self.assertEqual([a['coordinate'] for a in plan['review']['actions'] if a['kind'] == 'integration.refresh_roles'],
                         [TAP + '/implement-rfc'])
        self.assertEqual(len(self.launches()), 2)

    def test_source_refresh_never_approves_different_output_or_survives_revocation(self):
        old = self.approve('implement-rfc', 'alpha')['reusable_roles']
        (self.project / 'optional.txt').write_text('change output')
        self.git(self.project, 'add', 'optional.txt')
        self.git(self.project, 'commit', '-m', 'Change role inputs')
        repair = ('repair', '--project', self.project, '--offline')
        preview = self.assert_ok(self.machine(*repair, '--dry-run'))
        self.apply('integration', 'revoke', '--project', self.project)
        self.assertEqual(self.machine(*repair, '--approve-plan', preview['plan_hash'])['error']['code'], 'plan.stale')
        self.assertEqual(len(self.launches()), 2)
        (self.project / 'optional.txt').unlink()
        self.approve('implement-rfc', 'alpha')
        self.git(self.project, 'restore', 'optional.txt')
        plan = self.assert_ok(self.machine(*repair, '--dry-run'))
        applied = self.machine(*repair, '--approve-plan', plan['plan_hash'])
        self.assert_ok(applied)
        self.assertIn('integration.refresh_skipped', [w['code'] for w in applied['warnings']])
        current = self.assert_ok(self.machine('integration', 'inspect', '--project', self.project))
        self.assertEqual([r['digest'] for r in current['reusable_roles']], [r['digest'] for r in old])
        sibling = self.sibling('different output')
        self.assertEqual(self.run_event(sibling)['error']['code'], 'workflow.incomplete')
        self.assertFalse(self.native(sibling))
        self.assertEqual(len(self.launches()), 4)

    def test_exact_sets_prepare_without_scripts_and_repeat_is_noop(self):
        self.approve('implement-rfc')
        second = self.approve(TAP + '/alpha')
        self.assertEqual(second['reusable_roles'][0]['roles'][0]['name'], 'alternate-role')
        first, other = self.sibling('automatic'), self.sibling('independent')
        self.apply('register', '--project', other, '--offline')
        self.assertEqual(len(self.launches()), 4)
        self.assertFalse(self.native(first))
        prepared = self.assert_ok(self.run_event(first))
        self.assertEqual(prepared['filesystem_check'], 'passed')
        self.assertEqual(len(prepared['reused_roles']), 2)
        self.assertEqual(self.native(first), self.native(other))
        self.assertEqual(self.native(first), self.native(self.project))
        self.assertEqual(len(self.launches()), 4)
        self.assertEqual((first / '.agents/skills/beta').is_symlink(), True)
        repeated = self.run_event(first)
        self.assertTrue(repeated['ok'], repeated)
        self.assertFalse(repeated['changed'], repeated)
        inspect = self.assert_ok(self.machine('integration', 'inspect', '--project', first))
        self.assertEqual(inspect['worktree_setup']['host_execution'], 'not_verified')
        self.assertIn('worktree-setup', inspect['worktree_setup_argv'])
        self.assertEqual(len(inspect['reusable_roles']), 2)
        roles = self.assert_ok(self.machine('status', '--project', first, '--check', '--workflow-profile',
                                            'implement-rfc=worker', '--workflow-agent', 'codex'))['workflow_readiness'][0]['skills']
        implementer = next(skill for skill in roles if skill['skill'] == 'implement-rfc')['roles']
        self.assertEqual([(row['agent'], row['name'], row['route']['model']) for row in implementer],
                         [('codex', 'rfc-implementer', 'fixture-model')])
        self.apply('project', 'set-agents', TAP + '/implement-rfc', 'claude', '--project', first)
        profile = ('status', '--project', first, '--check', '--workflow-profile', 'implement-rfc=worker')
        disabled = self.machine(*profile, '--workflow-agent', 'codex')
        self.assertIn('target_disabled', json.dumps(disabled['error']))
        self.assert_ok(self.machine(*profile, '--workflow-agent', 'claude'))
        self.assertEqual(len(self.launches()), 4)

    def test_mismatches_never_run_setup_and_report_current_review(self):
        self.approve('implement-rfc', 'alpha')
        edited, changed = self.sibling('edited'), self.sibling('changed')
        checked_out_role = edited / '.codex/agents/rfc-implementer.toml'
        checked_out_role.parent.mkdir(parents=True)
        checked_out_role.write_text('edited destination\n')
        blocked = self.run_event(edited)
        self.assertEqual(blocked['error']['code'], 'workflow.incomplete', blocked)
        self.assertEqual(checked_out_role.read_text(), 'edited destination\n')
        remedy = blocked['data']['next_action']
        self.assertEqual(remedy['command'], 'repair')
        self.assertIn('--approve-plan', remedy['approval_argv'])
        preview = self.machine('repair', '--project', edited, '--offline', '--dry-run')
        self.assertEqual(preview['data']['plan_hash'], remedy['approval_argv'][-1])
        (changed / 'optional.txt').write_text('new optional value\n')
        preview = self.run_event(changed, '--dry-run')
        self.assertEqual(preview['data']['next_action']['command'], 'register')
        self.assertFalse(self.native(changed))
        self.assertEqual(self.run_event(changed)['error']['code'], 'workflow.incomplete')
        self.assertFalse(self.native(changed))
        self.assert_ok(self.machine('status', '--project', changed, '--check', '--workflow-profile', 'implement-rfc=direct',
                                    '--workflow-profile', 'alpha=direct'))
        other = self.base / 'other repository'
        self.git(self.base, 'clone', str(self.project), str(other))
        self.apply('integration', 'approve', '--project', other)
        self.assertEqual(self.run_event(other)['error']['code'], 'workflow.incomplete')
        self.assertFalse(self.native(other))
        self.apply('integration', 'revoke', '--project', self.project)
        revoked = self.sibling('revoked')
        self.assertEqual(self.run_event(revoked)['error']['code'], 'integration.approval_required')
        self.assertEqual(len(self.launches()), 2)
        cleanup = self.assert_ok(self.machine('cleanup', '--dry-run'))
        self.assertEqual(len([row for row in cleanup['candidates'] if row['kind'] == 'reusable-roles']), 2)

    def test_stale_source_and_interrupted_lock_publication(self):
        args = ('integration', 'approve', '--project', self.project, '--linked-worktrees', '--reuse-roles', 'implement-rfc', '--reuse-roles', 'alpha')
        preview = self.assert_ok(self.machine(*args, '--dry-run'))
        lock = self.project / '.mask/generated/implement-rfc/native-roles.lock.json'
        original = lock.read_bytes()
        altered = json.loads(original)
        altered['parameters_sha256'] = 'f' * 64
        self.write_json(lock, altered)
        refused = self.machine(*args, '--approve-plan', preview['plan_hash'])
        self.assertEqual(refused['error']['code'], 'plan.stale', refused)
        lock.write_bytes(original)
        self.apply(*args)
        injected = """
import os, sys
sys.path.insert(0, sys.argv[1])
import mask, mask_fs
def checkpoint(label):
    if label == 'native_role_lock':
        os._exit(97)
mask_fs.checkpoint = checkpoint
raise SystemExit(mask.main(sys.argv[2:]))
"""
        for side in ('rollback', 'complete'):
            root = self.sibling(side)
            run = subprocess.run([sys.executable, '-B', '-c', injected, str(ENTRY.parent),
                                  'integration', 'run', '--event', 'worktree-setup', '--offline', '--json'],
                                 cwd=root, env=self.environment(), capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 97, run.stdout + run.stderr)
            self.assertTrue(self.native(root))
            blocked = self.run_event(root)
            self.assertEqual(blocked['error']['code'], 'recovery.required')
            self.assert_ok(self.machine('recover', '--' + side))
            if side == 'complete':
                self.assertEqual(self.native(root), self.native(self.project))
                self.assertTrue(self.run_event(root)['ok'])
            else:
                self.assertFalse(self.native(root))
        self.assertEqual(len(self.launches()), 2)
