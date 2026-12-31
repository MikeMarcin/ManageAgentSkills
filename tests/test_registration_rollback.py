"""A first registration stays reversible after its worktree moves to another branch."""
import json
import os
import subprocess
import sys

import mask_core as c
from tests.support import Fixture, ENTRY, TAP


class RegistrationRollback(Fixture):
    def setUp(self):
        super().setUp()
        self.init()
        self.declare_pinned(['alpha', 'beta'])
        self.git(self.project, 'config', 'user.name', 'Fixture')
        self.git(self.project, 'config', 'user.email', 'fixture@example.invalid')
        self.git(self.project, 'add', '.mask.json', '.mask.lock.json')
        self.git(self.project, 'commit', '-m', 'two skills')
        self.first = self.git(self.project, 'branch', '--show-current')
        # The other branch has a different commit, index, declaration and lock.
        self.git(self.project, 'switch', '-c', 'other')
        self.declare_pinned(['alpha'])
        self.git(self.project, 'commit', '-am', 'one skill')
        self.git(self.project, 'switch', self.first)
        self.call('integration', 'approve', '--project', self.project)
        self.links = self.project / '.agents/skills'

    def ensure(self, hook):
        """Run a real registration process with ``hook`` in place of the engine's crash checkpoints."""
        script = f'''
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import mask, mask_fs
seen = []
def checkpoint(label):
    seen.append(label)
{hook}
mask_fs.checkpoint = checkpoint
__import__('tests.engine_cli', fromlist=['main']).main(sys.argv[2:])
'''
        return subprocess.run([sys.executable, '-B', '-c', script, str(ENTRY.parent), 'ensure', '--project', str(self.project),
                               '--home', str(self.home), '--json'], capture_output=True, text=True, env=self.environment())

    def interrupt(self, label='link'):
        run = self.ensure(f"    if label == {label!r}: os._exit(99)")
        self.assertEqual(run.returncode, 99, run.stdout + run.stderr)

    def owned(self):
        return [path for path in self.project.rglob('*') if path.is_symlink() and '.git' not in path.parts]

    def refuses(self, *mode):
        before = self.snapshot()
        self.assertEqual(self.call('recover', *mode, code=8)['error']['code'], 'recovery.conflict')
        self.assertEqual(before, self.snapshot())

    def test_rollback_after_branch_switch_at_every_boundary(self):
        for label in ('intent', 'link', 'discovery_manifest', 'state'):
            with self.subTest(label=label):
                self.interrupt(label)
                self.git(self.project, 'switch', 'other')
                controls = {name: (self.project / name).read_bytes() for name in ('.mask.json', '.mask.lock.json')}
                self.refuses('--complete')
                before = self.snapshot()
                self.assertTrue(self.call('recover', '--rollback', '--dry-run')['would_change'])
                self.assertEqual(before, self.snapshot())
                self.assertEqual(self.call('recover', '--rollback')['transaction'], 'rolled_back')
                self.assertEqual(self.owned(), [])
                self.assertFalse((self.home / 'pending.json').exists())
                self.assertNotIn(str(self.project), c.read_json(self.home / 'state.json')['projects'])
                self.assertEqual(controls, {name: (self.project / name).read_bytes() for name in controls})
                self.git(self.project, 'switch', self.first)
        self.git(self.project, 'switch', 'other')
        self.assertTrue(self.call('ensure')['changed'])
        self.assertEqual([path.name for path in self.links.iterdir()], ['alpha'])

    def test_branch_switch_during_registration_leaves_nothing_pending(self):
        run = self.ensure(f"    if seen == ['intent', 'link']: "
                          f"subprocess.run(['git', '-C', {str(self.project)!r}, 'switch', '-q', 'other'], check=True)")
        result = json.loads(run.stdout)
        self.assertEqual(result['error']['code'], 'recovery.conflict', result)
        self.assertEqual(result['transaction'], 'rolled_back')
        self.assertFalse((self.home / 'pending.json').exists())
        self.assertEqual(self.owned(), [])
        self.assertTrue(self.call('ensure')['changed'])

    def test_changed_or_tracked_link_is_preserved(self):
        self.interrupt()
        leaf = self.owned()[0]
        raw = os.readlink(leaf)
        self.git(self.project, 'switch', 'other')
        leaf.unlink()
        leaf.symlink_to(self.source, target_is_directory=True)
        self.refuses('--rollback')
        leaf.unlink()
        leaf.symlink_to(raw, target_is_directory=True)
        self.git(self.project, 'add', '-f', str(leaf.relative_to(self.project)))
        self.refuses('--rollback')
        self.git(self.project, 'rm', '-q', '--cached', str(leaf.relative_to(self.project)))
        self.call('recover', '--rollback')
        self.assertEqual(self.owned(), [])

    def test_unfinished_merge_keeps_the_guard(self):
        self.interrupt()
        self.git(self.project, 'switch', '-c', 'third')
        self.git(self.project, 'commit', '--allow-empty', '-m', 'diverge')
        self.git(self.project, 'merge', '--no-commit', '--no-ff', 'other')
        self.refuses('--rollback')
        self.git(self.project, 'merge', '--abort')
        self.call('recover', '--rollback')

    def test_existing_registration_keeps_the_guard(self):
        self.call('ensure')
        self.owned()[0].unlink()
        self.interrupt()
        self.git(self.project, 'switch', 'other')
        self.refuses('--rollback')
        self.git(self.project, 'switch', self.first)
        self.call('recover', '--rollback')
