"""Public local task contracts at the declaration, lock and publication boundaries."""
import json
import os
import subprocess
import sys

from tests.public_support import ENTRY, PublicFixture
from tests.support import TAP


class LocalTransitions(PublicFixture):
    def ok(self, *args, **kwargs):
        result = self.machine(*args, **kwargs)
        self.assertTrue(result['ok'], result)
        return result['data']

    def advance(self):
        (self.source / 'skills/alpha/new.txt').write_text('new content', encoding='utf-8')
        return self.publish()

    def test_missing_hold_cannot_move_on_repair_enrollment_or_membership_change(self):
        self.ok('install', 'alpha', '--no-update')
        self.ok('pin', 'alpha')
        self.advance()
        self.ok('tap', 'fetch')
        target = self.project / '.mask.lock.json'
        target.rename(self.project / 'saved-lock')
        declaration = self.project / '.mask.json'
        before = declaration.read_bytes()
        link = self.project / '.agents/skills/alpha'
        original = os.readlink(link)
        for command in [('repair',), ('register',), ('install', 'beta', '--no-update')]:
            for extra in [('--dry-run',), ()]:
                with self.subTest(args=command + extra):
                    result = self.machine(*command, *extra)
                    self.assertEqual(result['error']['code'], 'lock.missing', result)
                    self.assertFalse(result['changed'])
                    self.assertFalse(target.exists())
                    self.assertEqual(declaration.read_bytes(), before)
                    self.assertEqual(os.readlink(link), original)
                    self.assertFalse((link / 'new.txt').exists())
        # A fresh registration also cannot infer a held version from a moving ref.
        other = self.base / 'new'
        other.mkdir()
        (other / '.mask.json').write_bytes(before)
        result = self.machine('register', other, '--offline')
        self.assertEqual(result['error']['code'], 'lock.missing')
        self.assertFalse((other / '.mask.lock.json').exists())

    def test_additive_restore_preserves_exact_rows_and_checks_preview_before_approval(self):
        self.ok('install', 'alpha', '--no-update')
        lock = self.project / '.mask.lock.json'
        original = json.loads(lock.read_bytes())['packages'][0]
        self.advance()
        self.ok('tap', 'fetch')
        declaration = self.project / '.mask.json'
        value = json.loads(declaration.read_bytes())
        value['skills'].append(dict(source=TAP, id='beta'))
        declaration.write_text(json.dumps(value), encoding='utf-8')
        for command in ('register', 'repair'):
            preview = self.ok(command, '--dry-run')
            self.assertTrue(preview['applicable'])
            self.ok(command, '--approve-plan', preview['plan_hash'])
            self.assertEqual(json.loads(lock.read_bytes())['packages'][0], original)
            self.assertTrue((self.project / '.agents/skills/beta').is_symlink())
            self.assertFalse((self.project / '.agents/skills/alpha/new.txt').exists())
            self.ok('uninstall', 'beta')
            declaration.write_text(json.dumps(value), encoding='utf-8')
        value['skills'][0]['agents'] = ['claude']
        declaration.write_text(json.dumps(value), encoding='utf-8')
        for command in ('register', 'repair'):
            result = self.machine(command, '--dry-run')
            self.assertEqual(result['error']['code'], 'lock.stale', result)
            self.assertNotIn('plan_hash', result['data'])
        declaration.rename(self.project / 'saved-declaration')
        lock.rename(self.project / 'saved-lock')
        result = self.machine('repair', '--all', '--dry-run')
        self.assertEqual(result['error']['code'], 'manifest.missing', result)
        self.assertEqual(result['actions'], [])
        self.assertTrue((self.project / '.agents/skills/alpha').is_symlink())

    def test_first_binding_can_introduce_its_source(self):
        self.ok('register')
        path = self.project / '.mask.json'
        value = json.loads(path.read_bytes())
        value['sources'][TAP] = dict(repository=self.upstream.as_uri())
        value['skills'].append(dict(source=TAP, id='alpha'))
        path.write_text(json.dumps(value), encoding='utf-8')
        self.ok('tap', 'fetch')
        preview = self.ok('repair', '--dry-run')
        self.ok('repair', '--approve-plan', preview['plan_hash'])
        self.assertTrue((self.project / '.agents/skills/alpha').is_symlink())

    def test_pulled_lock_ahead_of_cache_requests_fetch_and_preserves_version(self):
        p = self.project
        self.git(p, 'config', 'user.name', 'Fixture')
        self.git(p, 'config', 'user.email', 'fixture@example.invalid')

        def commit(message):
            self.git(p, 'add', '.mask.json', '.mask.lock.json')
            self.git(p, 'commit', '-m', message)

        self.ok('install', 'alpha', '--no-update')
        commit('first')
        q = self.base / 'clone'
        self.git(self.base, 'clone', '-q', str(p), str(q))
        home = self.base / 'second-home'

        def second(*args):
            return self.machine(*args, cwd=q, env={'MASK_HOME': str(home)})

        self.assertTrue(second('tap', TAP, self.upstream)['ok'])
        self.assertTrue(second('tap', 'fetch')['ok'])
        self.assertTrue(second('register')['ok'])
        new = self.advance()
        self.ok('upgrade', '--no-update')
        commit('new')
        self.git(q, 'pull', '--ff-only')
        pulled = (q / '.mask.lock.json').read_bytes()
        for mode, reason in [('--dry-run', 'history_missing'), ('--offline', 'cached_ancestor')]:
            error = second('upgrade', mode)['error']
            self.assertEqual(error['code'], 'lock.ref_rebound')
            self.assertEqual(error['details']['reason'], reason)
            self.assertEqual(error['details']['before'], new)
            self.assertIn('tap fetch ' + TAP, error['message'])
            self.assertNotIn('--allow-ref-rebind', error['message'])
            self.assertTrue(second('repair')['ok'])
            self.assertTrue((q / '.agents/skills/alpha/new.txt').exists())
        override = second('upgrade', '--dry-run', '--allow-ref-rebind')
        self.assertTrue(override['ok'], override)
        warning, = [item for item in override['warnings'] if item['code'] == 'lock.ref_rebound']
        self.assertIn('downgrade', warning['message'])
        self.assertEqual(warning['details'], error['details'])
        self.assertEqual((q / '.mask.lock.json').read_bytes(), pulled)
        self.assertTrue(second('upgrade', '--no-update')['ok'])
        self.assertFalse(second('upgrade', '--dry-run')['would_change'])
        self.assertEqual((q / '.mask.lock.json').read_bytes(), pulled)

    def test_status_and_list_preserve_healthy_neighbors(self):
        self.ok('install', 'alpha', 'beta', '--no-update')
        self.ok('install', 'alpha', '--user', '--offline')
        (self.project / '.gitignore').write_text('.agents/skills/\n', encoding='utf-8')
        self.git(self.project, 'add', '-f', '.agents/skills/beta')
        status = self.machine('status', '--check')
        self.assertTrue(status['ok'], status)
        warnings = [row['details'] for row in status['warnings'] if row['code'] == 'project.link_ignore']
        self.assertEqual(len(warnings), 5)
        self.assertEqual([row for row in warnings if row['tracked']],
                         [dict(path=str(self.project / '.agents/skills/beta'), tracked=True, ignored=True)])
        target = self.project / '.agents/skills/alpha'
        target.rename(self.project / 'moved')
        result = self.machine('status', '--all', '--check')
        self.assertEqual(result['error']['code'], 'state.drift')
        self.assertEqual({row['scope']: row['readiness'] for row in result['data']['scope_readiness']},
                         {'project': 'drifted', 'user': 'ready_pinned'})
        target.mkdir()
        listing = self.machine('list')
        self.assertEqual(listing['data']['links'], {'expected': 6, 'linked': 5})
        self.assertIn('target.collision', [row['code'] for row in listing['warnings']])
        alpha, beta = listing['data']['skills']
        self.assertEqual(alpha['states']['codex'], 'collision')
        self.assertEqual(set(beta['states'].values()), {'linked'})

    def test_workspace_check_budget_is_per_root(self):
        self.ok('tap', 'fetch')
        roots = [self.project, self.base / 'second', self.base / 'third']
        for root in roots:
            if root != self.project:
                root.mkdir()
                self.git(root, 'init', '-b', 'main')
            self.ok('install', 'alpha', '--offline', cwd=root)
        self.advance()
        self.ok('tap', 'fetch')
        trace = self.base / 'apply.trace'
        self.ok('upgrade', '--all', '--offline', '--independent', env={'GIT_TRACE2_EVENT': str(trace)})
        starts = [event['argv'] for line in trace.read_bytes().splitlines()
                  if (event := json.loads(line))['event'] == 'start']
        for root in roots:
            checks = sum(str(root) in args and args[-3:] == ['rev-parse', '--verify', 'HEAD'] for args in starts)
            self.assertGreater(checks, 0)
            self.assertLessEqual(checks, 16, 'repeated workspace checks for writes to other roots')
            self.assertTrue((root / '.agents/skills/alpha/new.txt').exists())

    def test_publication_checks_other_roots_before_committing(self):
        other = self.base / 'second'
        other.mkdir()
        self.git(other, 'init', '-b', 'main')
        self.ok('install', 'alpha', '--no-update')
        self.ok('install', 'alpha', '--offline', cwd=other)
        for root in (self.project, other):
            (root / '.agents/skills/alpha').rename(root / 'saved')
        path = self.project / '.mask.json'
        original = path.read_bytes()
        script = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import mask, mask_fs
def checkpoint(label):
    if label == 'link' and (Path(sys.argv[2]) / '.agents/skills/alpha').is_symlink():
        path = Path('.mask.json')
        path.write_bytes(path.read_bytes() + b' ')
mask_fs.checkpoint = checkpoint
raise SystemExit(mask.main(['repair', '--all', '--offline', '--json']))
"""
        run = subprocess.run([sys.executable, '-B', '-c', script, str(ENTRY.parent), str(other)],
                             cwd=self.project, env=self.environment(), capture_output=True, text=True, timeout=90)
        self.assertEqual(run.returncode, 8, run.stdout + run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result['transaction'], 'partial')
        self.assertEqual(result['error']['details']['cause']['code'], 'recovery.conflict')
        self.assertEqual(path.read_bytes(), original + b' ')
        self.assertTrue(self.ok('recover')['pending'])
        path.write_bytes(original)
        self.ok('recover', '--complete')
        self.ok('status', '--all', '--check')
