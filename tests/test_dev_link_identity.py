"""Durable development-link provenance across a volume device renumbering (MASK-0155).

Renumbering is simulated by rewriting the disposable fixture's recorded binding: the
authoring directory, its inode and package path stay the same while the recorded device
number differs, exactly as after a macOS restart renumbers the Data volume.
"""
import json
import os
import subprocess
import sys
import unittest

import mask_core as c
from tests.support import ENTRY, TAP, Fixture

ALPHA = TAP + '/alpha'
OTHER_VOLUME = 'abcdef12-1234-1234-1234-123456789abc'


class DevLinkIdentityTests(Fixture):
    def setUp(self):
        super().setUp()
        self.authoring_init()
        self.install('alpha')
        self.pinned_link = os.readlink(self.project / '.agents/skills/alpha')
        self.call('source', 'dev-link', ALPHA, '--project', self.project, '--authoring-root', self.source)

    def status(self, code=0):
        """The public `mask status --check` that reported the field failure."""
        run = subprocess.run([sys.executable, str(ENTRY), 'status', '--project', str(self.project), '--check', '--json',
                              '--home', str(self.home)], capture_output=True, encoding='utf-8', cwd=self.project,
                             env=self.environment(None))
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        return json.loads(run.stdout)

    def crash(self, command, label):
        script = ("import os,sys;sys.path.insert(0,sys.argv[1]);import mask,mask_fs;"
                  "mask_fs.checkpoint=lambda label: os._exit(99) if label==sys.argv[2] else None;"
                  "__import__('tests.engine_cli', fromlist=['main']).main(sys.argv[3:])")
        run = subprocess.run([sys.executable, '-B', '-c', script, str(ENTRY.parent), label, *command, '--home', str(self.home), '--json'],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 99, run.stdout + run.stderr)

    def bindings(self, state=None):
        record = (state or c.read_json(self.home / 'state.json'))['projects'][str(self.project)]
        return [*record.get('dev_links', {}).values(), *(link['dev'] for link in record['links'].values() if 'dev' in link)]

    def rewrite(self, change):
        """Change every recorded copy of the binding identity in the disposable fixture state."""
        path = self.home / 'state.json'
        state = c.read_json(path)
        for binding in self.bindings(state):
            binding['identity'] = change(dict(binding['identity']))
        path.write_bytes(c.text_json(state).encode('utf-8'))

    @staticmethod
    def legacy_renumbered(identity):
        return dict(device=identity['device'] + 1, inode=identity['inode'])

    def refused(self, error):
        self.assertEqual(error['code'], 'source.identity_mismatch', error)
        return error['details']

    def test_new_binding_records_the_durable_directory_identity(self):
        observed = c.directory_identity(self.source)
        self.assertTrue(self.bindings())
        for binding in self.bindings():
            self.assertEqual(binding['identity'], observed)
        self.assertEqual(self.status()['data']['readiness'], 'ready_dev_link')

    def test_durable_binding_survives_renumbering_and_refuses_a_conflicting_volume(self):
        if 'volume_uuid' not in c.directory_identity(self.source):
            self.skipTest('requires a filesystem that reports a volume UUID')
        self.rewrite(lambda identity: dict(identity, device=identity['device'] + 1))
        state = (self.home / 'state.json').read_bytes()
        self.assertEqual(self.status()['data']['readiness'], 'ready_dev_link')
        self.assertEqual((self.home / 'state.json').read_bytes(), state)
        self.rewrite(lambda identity: dict(identity, volume_uuid=OTHER_VOLUME))
        self.assertFalse(self.refused(self.status(code=4)['error'])['rebindable'])
        self.refused(self.call('source', 'dev-link', ALPHA, '--project', self.project, '--to-pinned', '--dry-run', code=4)['error'])

    def test_legacy_binding_after_renumbering_reports_details_and_returns_to_pinned(self):
        recorded = self.bindings()[0]['identity']
        self.rewrite(self.legacy_renumbered)
        before = self.snapshot()
        details = self.refused(self.status(code=4)['error'])
        self.refused(self.call('project', 'show', '--project', self.project, code=4)['error'])
        self.assertEqual(before, self.snapshot())
        self.assertTrue(details['rebindable'])
        self.assertEqual(details['coordinate'], ALPHA)
        self.assertEqual(details['recorded']['identity'], self.legacy_renumbered(recorded))
        self.assertEqual(details['observed']['identity'], c.directory_identity(self.source))
        self.assertEqual(details['recorded']['path'], details['observed']['path'])
        preview = self.call('source', 'dev-link', ALPHA, '--project', self.project, '--to-pinned', '--dry-run')
        self.assertEqual(before, self.snapshot())
        self.call('source', 'dev-link', ALPHA, '--project', self.project, '--to-pinned', '--expect-plan-hash', preview['data']['plan_hash'])
        self.assertEqual(os.readlink(self.project / '.agents/skills/alpha'), self.pinned_link)
        self.assertEqual(self.bindings(), [])
        self.assertEqual(self.status()['data']['readiness'], 'ready_pinned')

    def test_legacy_binding_rebinds_by_relinking_the_same_root(self):
        self.rewrite(self.legacy_renumbered)
        command = ('source', 'dev-link', ALPHA, '--project', self.project, '--authoring-root', self.source)
        preview = self.call(*command, '--dry-run')
        self.call(*command, '--expect-plan-hash', preview['data']['plan_hash'])
        for binding in self.bindings():
            self.assertEqual(binding['identity'], c.directory_identity(self.source))
        self.assertEqual(self.status()['data']['readiness'], 'ready_dev_link')

    def test_replaced_directory_refuses_every_exit(self):
        self.rewrite(lambda identity: dict(device=identity['device'] + 1, inode=identity['inode'] + 1))
        before = self.snapshot()
        self.assertFalse(self.refused(self.status(code=4)['error'])['rebindable'])
        self.refused(self.call('source', 'dev-link', ALPHA, '--project', self.project, '--to-pinned', '--dry-run', code=4)['error'])
        self.refused(self.call('source', 'dev-link', ALPHA, '--project', self.project, '--authoring-root', self.source,
                               '--dry-run', code=4)['error'])
        self.assertEqual(before, self.snapshot())

    def test_unregister_retires_a_renumbered_legacy_binding(self):
        self.rewrite(self.legacy_renumbered)
        preview = self.call('project', 'unregister', '--project', self.project, '--dry-run')
        self.call('project', 'unregister', '--project', self.project, '--expect-plan-hash', preview['data']['plan_hash'])
        self.assertNotIn(str(self.project), c.read_json(self.home / 'state.json').get('projects', {}))
        self.assertFalse((self.project / '.agents/skills/alpha').is_symlink())

    def test_interrupted_return_to_pinned_completes_or_rolls_back_under_the_rebind_rule(self):
        self.rewrite(self.legacy_renumbered)
        renumbered = (self.home / 'state.json').read_bytes()
        command = ['source', 'dev-link', ALPHA, '--project', str(self.project), '--to-pinned']
        self.crash(command, 'link')
        self.call('recover', '--rollback')
        self.assertEqual((self.home / 'state.json').read_bytes(), renumbered)
        self.crash(command, 'link')
        self.call('recover', '--complete')
        self.assertEqual(os.readlink(self.project / '.agents/skills/alpha'), self.pinned_link)
        self.assertEqual(self.status()['data']['readiness'], 'ready_pinned')


if __name__ == '__main__':
    unittest.main()
