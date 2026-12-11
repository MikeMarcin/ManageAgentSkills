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
    (directory / name).write_text(text, encoding='utf-8')
"""


class WorktreeRolesTests(PublicFixture):
    def setUp(self):
        super().setUp()
        self.sentinel = self.base / 'setup-count'
        for skill, name in (('implement-rfc', 'rfc-implementer'), ('alpha', 'alternate-role')):
            package = self.source / 'skills' / skill
            shutil.rmtree(package)
            package.mkdir()
            (package / 'SKILL.md').write_text(f'---\nname: {skill}\ndescription: Fixture roles\n---\n')
            (package / 'generate.py').write_text(GENERATOR.format(sentinel=str(self.sentinel)))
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
        self.apply('install', 'implement-rfc', 'alpha', 'beta', '--project', self.project, '--no-update')
        self.git(self.project, 'add', '--', '.gitignore', 'settings.json', '.mask.json', '.mask.lock.json')
        self.git(self.project, 'commit', '-m', 'Lock checkout selections')
        self.assertEqual(len(self.launches()), 2)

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
        self.apply('project', 'set-agents', 'implement-rfc', '--project', first, '--agents', 'claude')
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
