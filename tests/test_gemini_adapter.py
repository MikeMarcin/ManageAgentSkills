"""Gemini adapter (Gemini CLI links/roles + Antigravity discovery manifests) acceptance tests (RFC-MASK-0028)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

import mask_core as c
import mask_fs as fs
import mask_packages as packages
import mask_workflow as workflow
from tests.support import ENTRY, Fixture, TAP
from tests.test_profiles import ProfileFixture


class GeminiAdapterTests(Fixture):
    def setUp(self):
        super().setUp()
        self.init()
        self.pub('tap', 'fetch', TAP)

    def pub(self, *args, code=0, cwd=None):
        run = subprocess.run([sys.executable, '-B', str(ENTRY), *map(str, args), '--json'],
                             capture_output=True, encoding='utf-8', cwd=cwd or self.project, env=self.environment())
        data = json.loads(run.stdout)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        self.assertEqual(run.stderr, '')
        self.assertEqual(data['ok'], code == 0)
        return data

    def test_capabilities_hazards_and_native_role_validation(self):
        caps = self.pub('capabilities')['data']
        by_id = {row['id']: row for row in caps['adapter_contracts']}
        self.assertIn('gemini', by_id)
        gemini = by_id['gemini']
        self.assertEqual(gemini['paths'], dict(project='.gemini/skills', user='.gemini/skills'))
        self.assertEqual(gemini['native_roles'], dict(path='.gemini/agents', suffix='.md', kind='native_role'))
        self.assertEqual(gemini['startup_config'], dict(project='.gemini/settings.json', user='.gemini/settings.json'))
        self.assertEqual(gemini['discovery_manifests'], dict(
            skills=dict(project='.agents/skills.json', user='.gemini/config/skills.json'),
            agents=dict(project='.agents/agents.json', user='.gemini/config/agents.json'),
        ))
        self.assertIn('.gemini', gemini['package_hazards']['components'])
        self.assertIn('gemini-extension.json', gemini['package_hazards']['files'])

        for bad_path in (['assets', '.gemini', 'settings.json'], ['assets', 'gemini-extension.json']):
            with self.assertRaises(c.MaskError) as caught:
                packages.passive_path(bad_path)
            self.assertEqual(caught.exception.code, 'skill.activation_unsupported')

        valid_role = (
            '---\n'
            'name: rfc-implementer\n'
            'description: "Gemini implementer"\n'
            'model: "pro"\n'
            'mainAgent: true\n'
            'subagent: true\n'
            'tools:\n'
            '  - read_file\n'
            '  - edit_file\n'
            '  - run_command\n'
            '---\n\n# rfc-implementer\n'
        ).encode('utf-8')
        self.assertEqual(workflow.native('gemini', 'rfc-implementer', valid_role, 'implement-rfc'), {'model': 'pro'})

        for bad_role in (
            b'---\nname: wrong\ndescription: "x"\nmodel: "pro"\n---\n',
            b'---\nname: rfc-implementer\nhooks: bad\n---\n',
            b'---\nname: rfc-implementer\ntools:\n---\n',
        ):
            with self.assertRaises(c.MaskError) as caught:
                workflow.native('gemini', 'rfc-implementer', bad_role, 'implement-rfc')
            self.assertEqual(caught.exception.code, 'workflow.role_invalid')

    def test_project_and_user_links_and_antigravity_manifests_lifecycle(self):
        preview = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'alpha', '--project', self.project, '--no-update', '--approve-plan', preview['data']['plan_hash'])
        link = self.project / '.gemini/skills/alpha'
        manifest_path = self.project / '.agents/skills.json'
        self.assertTrue(link.is_symlink())
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        expected_parent = str(link.resolve().parent)
        self.assertEqual(manifest, dict(entries=[dict(path=expected_parent, include_only=['alpha'])]))

        # Adding beta updates the manifest deterministically.
        preview2 = self.pub('install', 'beta', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'beta', '--project', self.project, '--no-update', '--approve-plan', preview2['data']['plan_hash'])
        manifest2 = json.loads(manifest_path.read_text(encoding='utf-8'))
        self.assertEqual({name for entry in manifest2['entries'] for name in entry['include_only']}, {'alpha', 'beta'})

        # Deleting the owned manifest is repaired cleanly.
        manifest_path.unlink()
        repaired = self.pub('repair', '--project', self.project, '--offline')
        self.assertTrue(repaired['changed'])
        self.assertEqual(json.loads(manifest_path.read_text(encoding='utf-8')), manifest2)

        # Restricting targets away from gemini removes the owned manifest cleanly.
        self.pub('project', 'set-targets', 'claude', 'codex', '--project', self.project)
        self.assertFalse(link.exists())
        self.assertFalse(manifest_path.exists())

        # Re-enabling all restores link and manifest; uninstalling all removes manifest.
        self.pub('project', 'set-targets', '--inherit', '--project', self.project)
        self.assertTrue(manifest_path.is_file())
        rem = self.pub('uninstall', 'alpha', 'beta', '--project', self.project, '--dry-run')
        self.pub('uninstall', 'alpha', 'beta', '--project', self.project, '--approve-plan', rem['data']['plan_hash'])
        self.assertFalse(manifest_path.exists())

        # User scope uses ~/.gemini/skills/<id> and ~/.gemini/config/skills.json.
        uprev = self.pub('install', 'alpha', '--user', '--dry-run', '--no-update')
        self.pub('install', 'alpha', '--user', '--no-update', '--approve-plan', uprev['data']['plan_hash'])
        user_link = self.personal / '.gemini/skills/alpha'
        user_manifest = self.personal / '.gemini/config/skills.json'
        self.assertTrue(user_link.is_symlink())
        self.assertTrue(user_manifest.is_file())
        self.assertEqual(json.loads(user_manifest.read_text(encoding='utf-8')),
                         dict(entries=[dict(path=str(user_link.resolve().parent), include_only=['alpha'])]))

    def test_unmanaged_and_edited_manifests_are_preserved(self):
        manifest_path = self.project / '.agents/skills.json'
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        custom = '{"entries": [{"path": "team/skills"}]}\n'
        manifest_path.write_text(custom, encoding='utf-8')
        failed_col = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update', code=4)
        self.assertEqual(failed_col['error']['code'], 'target.collision')
        self.assertEqual(manifest_path.read_text(encoding='utf-8'), custom)
        manifest_path.unlink()

        preview = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'alpha', '--project', self.project, '--no-update', '--approve-plan', preview['data']['plan_hash'])
        edited = '{"entries": [{"path": "edited/skills"}]}\n'
        manifest_path.write_text(edited, encoding='utf-8')
        failed = self.pub('repair', '--project', self.project, '--offline', code=4)
        self.assertEqual(failed['error']['code'], 'target.drift')
        self.assertEqual(manifest_path.read_text(encoding='utf-8'), edited)

    def test_manifest_crash_recovers_by_complete_and_rollback(self):
        for mode in ('complete', 'rollback'):
            with self.subTest(mode=mode):
                root = self.base / ('crash-' + mode)
                root.mkdir()
                self.git(root, 'init', '-b', 'main')
                self.declare_pinned(('alpha',), root=root, fetch=False)
                self.call('source', 'fetch', '--locked', '--offline', '--project', root)
                state = c.state(c.read_json(self.home / 'state.json', default=c.empty_state()))
                config = c.config(c.read_json(self.home / 'config.json'))
                planned = fs.plan(config, state, [root], register={str(root)}, operation='project.register', home=self.home)
                pending = fs.make_pending(planned, self.home)
                c.atomic_text(self.home / 'pending.json', c.text_json(pending), None)
                # Write the manifest only (partial state) and recover.
                dm = pending['discovery_manifests'][0]
                target = Path(dm['root']) / dm['relative']
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(dm['after'], encoding='utf-8')
                recovered = self.pub('recover', '--' + mode)
                self.assertTrue(recovered['ok'], recovered)
                if mode == 'complete':
                    self.assertTrue((root / '.gemini/skills/alpha').is_symlink())
                    self.assertTrue(target.is_file())
                else:
                    self.assertFalse((root / '.gemini/skills/alpha').exists())
                    self.assertFalse(target.exists())

    def test_gemini_static_role_writes_agents_manifest_and_host_hook(self):
        role_bytes = (
            '---\n'
            'name: rfc-scout\n'
            'description: "Gemini scout"\n'
            'model: "flash"\n'
            'permissionMode: plan\n'
            'subagent: true\n'
            'tools:\n'
            '  - read_file\n'
            '  - grep_search\n'
            '---\n\n# rfc-scout\n'
        ).encode('utf-8')
        role_sha = hashlib.sha256(role_bytes).hexdigest()
        skill_dir = self.add_skill('gamma', 'Gamma workflow.')
        (skill_dir / 'assets').mkdir(parents=True)
        (skill_dir / 'assets/rfc-scout.md').write_bytes(role_bytes)
        (skill_dir / 'mask-workflow.json').write_text(json.dumps(dict(
            schema_version=1,
            inputs=[],
            native_roles=[dict(agent='gemini', name='rfc-scout', asset=dict(path='assets/rfc-scout.md', sha256=role_sha))],
        ), indent=2) + '\n')
        self.publish('Add gamma with gemini static role')
        self.pub('tap', 'fetch', TAP)

        preview = self.pub('install', 'gamma', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'gamma', '--project', self.project, '--no-update', '--approve-plan', preview['data']['plan_hash'])
        self.assertTrue((self.project / '.gemini/agents/rfc-scout.md').is_file())
        agents_manifest = self.project / '.agents/agents.json'
        self.assertTrue(agents_manifest.is_file())
        self.assertEqual(json.loads(agents_manifest.read_text(encoding='utf-8')), dict(entries=[dict(path='.gemini/agents')]))

        # Uninstalling removes role and agents.json cleanly.
        rem = self.pub('uninstall', 'gamma', '--project', self.project, '--dry-run')
        self.pub('uninstall', 'gamma', '--project', self.project, '--approve-plan', rem['data']['plan_hash'])
        self.assertFalse((self.project / '.gemini/agents/rfc-scout.md').exists())
        self.assertFalse(agents_manifest.exists())

        # Host hook integration works for gemini (.gemini/settings.json).
        settings = self.project / '.gemini/settings.json'
        settings.parent.mkdir(parents=True, exist_ok=True)
        original = dict(theme='dark', hooks=dict(SessionStart=[dict(hooks=[dict(type='command', command='echo keep')])]))
        settings.write_text(json.dumps(original), encoding='utf-8')
        self.call('integration', 'enable', '--agent', 'gemini', '--project', self.project)
        updated = json.loads(settings.read_text(encoding='utf-8'))
        self.assertEqual(updated['theme'], 'dark')
        self.assertEqual(len(updated['hooks']['SessionStart']), 2)
        self.call('integration', 'disable', '--agent', 'gemini', '--project', self.project)
        self.assertEqual(json.loads(settings.read_text(encoding='utf-8')), original)


class GeminiFleetUninstallTests(ProfileFixture):
    def test_user_uninstall_with_fleet_profile_leaves_gemini_untouched(self):
        gamma = self.source / 'skills/gamma'
        gamma.mkdir()
        (gamma / 'SKILL.md').write_text('---\nname: gamma\ndescription: Gamma fleet skill.\n---\n\nGamma fleet skill.\n', encoding='utf-8', newline='\n')
        self.publish()
        self.call('tap', 'fetch', TAP)
        self.install_user('beta')
        self.install_user('gamma')
        self.call('user', 'set-targets', '--inherit')
        profile = self.export()

        home, personal, env = self.other_machine()
        env.update(HOME=str(personal), USERPROFILE=str(personal))
        self.approve(env=env)
        # Simulate a pre-Gemini deployment (only claude and codex links deployed).
        self.call('selection-policy', 'set', '--agent', 'claude', '--agent', 'codex', env=env)
        self.install_user('alpha', '--agent', 'claude', '--agent', 'codex', env=env)
        self.install_user('beta', '--agent', 'claude', '--agent', 'codex', env=env)
        controller = 'a' * 32
        fleet_name = 'fleet-' + controller
        self.call('profile', 'subscribe', profile, '--user', '--name', 'shared', env=env)
        for name in ('alpha', 'beta', 'gamma'):
            self.assertTrue((personal / '.agents/skills' / name).is_symlink(), name)
            self.assertTrue((personal / '.claude/skills' / name).is_symlink(), name)
            self.assertFalse((personal / '.gemini/skills' / name).exists(), name)
        self.assertFalse((personal / '.gemini/config/skills.json').exists())

        # Mark the subscribed profile as a user fleet profile and drop the policy file to model
        # upgrading to a Gemini-capable MASK where gemini is newly available by default.
        state_path = home / 'state.json'
        state = json.loads(state_path.read_text(encoding='utf-8'))
        receipt = state['user']['profiles'].pop('shared')
        receipt['fleet_controller'] = controller
        state['user']['profiles'][fleet_name] = receipt
        state_path.write_text(c.text_json(state), encoding='utf-8')
        (home / 'selection-policy.json').unlink()

        # First verify --dry-run with no ~/.gemini/config/skills.json leaves Gemini untouched.
        gemini_manifest = personal / '.gemini/config/skills.json'
        self.assertFalse(gemini_manifest.exists())
        preview = self.call('uninstall', 'alpha', 'beta', '--user', '--dry-run', env=env)
        self.assertTrue(preview['ok'])
        link_creates = [a for a in preview['actions'] if a['kind'] == 'link.create']
        manifest_actions = [a for a in preview['actions'] if a['kind'].startswith('discovery_manifest.')]
        link_removes = {(a['target'], a['skill']) for a in preview['actions'] if a['kind'] == 'link.remove'}
        self.assertEqual(link_creates, [], preview['actions'])
        self.assertEqual(manifest_actions, [], preview['actions'])
        self.assertEqual(link_removes, {('claude', 'alpha'), ('codex', 'alpha')})

        # A pre-existing unmanaged Gemini discovery manifest must also stay untouched on apply.
        gemini_manifest.parent.mkdir(parents=True, exist_ok=True)
        custom_manifest = '{"entries": [{"path": "/custom/skills"}]}\n'
        gemini_manifest.write_text(custom_manifest, encoding='utf-8')

        applied = self.call('uninstall', 'alpha', 'beta', '--user', env=env)
        self.assertTrue(applied['ok'])
        self.assertEqual(self.document(home / 'user.json')['skills'], [])
        self.assertFalse((personal / '.agents/skills/alpha').exists())
        self.assertFalse((personal / '.claude/skills/alpha').exists())
        for name in ('beta', 'gamma'):
            self.assertTrue((personal / '.agents/skills' / name).is_symlink(), name)
            self.assertTrue((personal / '.claude/skills' / name).is_symlink(), name)
            self.assertFalse((personal / '.gemini/skills' / name).exists(), name)
        self.assertFalse((personal / '.gemini/skills').exists())
        self.assertEqual(gemini_manifest.read_text(encoding='utf-8'), custom_manifest)
        after_state = self.document(state_path)['user']
        self.assertEqual({link['target'] for link in after_state['links'].values()}, {'claude', 'codex'})
        self.assertNotIn('discovery_manifests', after_state)


if __name__ == '__main__':
    unittest.main()
