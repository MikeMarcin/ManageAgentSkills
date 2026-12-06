"""Antigravity adapter discovery and host integration through the MASK CLI."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import mask_core as c
import mask_packages as packages
import mask_store as store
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
        self.assertEqual(gemini['native_roles'], dict(
            path='.agents/agents',
            paths=dict(project='.agents/agents', user='.gemini/config/agents'),
            suffix='.md',
            kind='native_role',
        ))
        self.assertEqual(gemini['startup_config'], dict(project='.agents/hooks.json', user='.gemini/config/hooks.json'))
        self.assertEqual(gemini['discovery_manifests'], dict(
            skills=dict(project='.agents/skills.json', user='.gemini/config/skills.json'),
        ))
        self.assertEqual(gemini['project_skill_store'], '.mask/antigravity')
        self.assertEqual(gemini['discovery'], 'manifest')
        self.assertIn('.gemini', gemini['package_hazards']['components'])
        self.assertIn('mcp_config.json', gemini['package_hazards']['files'])
        self.assertIn('gemini-extension.json', gemini['package_hazards']['files'])

        for bad_path in (['assets', '.gemini', 'settings.json'], ['assets', 'mcp_config.json'], ['assets', 'gemini-extension.json']):
            with self.assertRaises(c.MaskError) as caught:
                packages.passive_path(bad_path)
            self.assertEqual(caught.exception.code, 'skill.activation_unsupported')

        valid_antigravity_role = (
            '---\n'
            'name: rfc-implementer\n'
            'description: "Antigravity implementer"\n'
            'model: "pro"\n'
            'mainAgent: true\n'
            'subagent: true\n'
            'tools:\n'
            '  - read_file\n'
            '  - edit_file\n'
            '  - write_file\n'
            '  - run_command\n'
            '  - manage_task\n'
            '  - grep_search\n'
            '---\n\n# rfc-implementer\n'
        ).encode('utf-8')
        self.assertEqual(workflow.native('gemini', 'rfc-implementer', valid_antigravity_role, 'implement-rfc'), {'model': 'pro'})
        self.assertEqual(workflow.native('gemini', 'rfc-implementer', b'''---
name: rfc-implementer
description: 'It''s an Antigravity role'
tools: [view_file, "grep_search"] # host tool names
skills: []
commandExecutionPolicy: off
---
'''), {})

        for bad_role in (
            b'---\nname: wrong\ndescription: "x"\nmodel: "pro"\n---\n',
            b'---\nname: rfc-implementer\nhooks: bad\n---\n',
            b'---\nname: rfc-implementer\ntools:\n---\n',
            b'---\nname: rfc-implementer\ndescription: "x"\nmodel: "pro"\nmax_turns: 40\n---\n',
            b'---\nname: rfc-implementer\ndescription: "x"\nmodel: "pro"\ntools:\n  - run_shell_command\n---\n',
            b'---\nname: rfc-implementer\ndescription: "x"\nmodel: "pro"\ntools:\n  - replace\n---\n',
            *(('---\n' + body + '\n---\n').encode() for body in (
                'description: Missing name', 'name: rfc-implementer', 'name: rfc-implementer\ndescription: 123',
                'name: rfc-implementer\ndescription: true', 'name: rfc-implementer\ndescription: ""',
                *('name: rfc-implementer\ndescription: Role\n' + field for field in (
                    'mainAgent: "true"', 'subagent: 1', 'tools: view_file', 'tools: [-1, view_file]',
                    'tools: [,]', 'skills: skills/alpha', 'skills: [../alpha]', 'skills: [true]', 'model: 2',
                    'model: unknown-tier', 'commandExecutionPolicy: true', 'commandExecutionPolicy: eager',
                    'commandExecutionPolicy: auto', 'permissionMode: bypassPermissions', 'mcpServers: []', 'plugins: []',
                )),
            )),
        ):
            with self.assertRaises(c.MaskError) as caught:
                workflow.native('gemini', 'rfc-implementer', bad_role, 'implement-rfc')
            self.assertEqual(caught.exception.code, 'workflow.role_invalid')

    def test_project_and_user_links_and_antigravity_manifests_lifecycle(self):
        cache = self.project / '.mask/antigravity'
        preview = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update')
        self.assertFalse(cache.exists())
        self.assertTrue(any(action['kind'] == 'artifact.materialize' for action in preview['actions']))
        self.pub('install', 'alpha', '--project', self.project, '--no-update', '--approve-plan', preview['data']['plan_hash'])
        link = self.project / '.gemini/skills/alpha'
        manifest_path = self.project / '.agents/skills.json'
        self.assertTrue(link.is_symlink())
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        expected_parent = (cache / 'v1' / link.resolve().parent.parent.name / 'payload').relative_to(self.project).as_posix()
        self.assertEqual(manifest, dict(entries=[dict(path=expected_parent, include_only=['alpha'])]))
        local_skill = self.project / expected_parent / 'alpha'
        self.assertEqual(local_skill.resolve(), local_skill)
        self.assertEqual((local_skill / 'SKILL.md').read_bytes(), (link / 'SKILL.md').read_bytes())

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
        self.assertTrue(local_skill.is_dir())  # Unreferenced cache artifacts are reusable.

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
        script = '''
import os, sys
sys.path.insert(0, sys.argv[1])
import mask, mask_fs
mask_fs.checkpoint = lambda label: os._exit(99) if label == sys.argv[2] else None
raise SystemExit(mask.main(sys.argv[3:]))
'''
        for mode, checkpoint in (('complete', 'intent'), ('rollback', 'discovery_manifest')):
            with self.subTest(mode=mode):
                root = self.base / ('crash-' + mode)
                root.mkdir()
                self.git(root, 'init', '-b', 'main')
                self.pub('install', 'alpha', '--no-update', '--project', root)
                active = root / '.agents/skills.json'
                old = active.read_bytes()
                before = set((root / '.mask/antigravity/v1').iterdir())
                args = ['install', 'beta', '--no-update', '--project', str(root), '--json']
                run = subprocess.run([sys.executable, '-B', '-c', script, str(ENTRY.parent), checkpoint, *args],
                                     capture_output=True, text=True, cwd=root, env=self.environment())
                self.assertEqual(run.returncode, 99, (run.stdout, run.stderr))
                after = set((root / '.mask/antigravity/v1').iterdir())
                beta_link = root / '.gemini/skills/beta'
                if mode == 'complete':
                    self.assertEqual(after, before)
                    self.assertEqual(active.read_bytes(), old)
                    self.pub('recover', '--complete', '--dry-run')
                    self.assertEqual(set((root / '.mask/antigravity/v1').iterdir()), before)
                    self.pub('recover', '--complete')
                    self.assertTrue(beta_link.is_symlink())
                    manifest = json.loads(active.read_text())
                    beta, = [entry for entry in manifest['entries'] if entry['include_only'] == ['beta']]
                    self.assertTrue((root / beta['path'] / 'beta/SKILL.md').is_file())
                else:
                    added, = after - before
                    retained = added / 'payload/beta'
                    self.assertTrue((retained / 'SKILL.md').is_file())
                    self.assertNotEqual(active.read_bytes(), old)
                    recovered = self.pub('recover', '--rollback')
                    self.assertFalse(beta_link.exists())
                    self.assertEqual(active.read_bytes(), old)
                    self.assertTrue((retained / 'SKILL.md').is_file())
                    self.assertEqual(recovered['data']['retained_project_artifacts'], [str(retained)])
                self.assertFalse((self.home / 'pending.json').exists())

    def test_repair_reconciles_owned_antigravity_manifest(self):
        self.pub('install', 'alpha', '--no-update')
        active = self.project / '.agents/skills.json'
        expected = active.read_text()
        local_store = self.project / '.mask/antigravity'
        local_store.rename(self.base / 'retired-fixture-cache')
        old = c.text_json(dict(entries=[dict(path=str((self.project / '.gemini/skills/alpha').resolve().parent),
                                             include_only=['alpha'])]))
        active.write_text(old, encoding='utf-8')
        state_path = self.home / 'state.json'
        state = json.loads(state_path.read_text())
        owned = state['projects'][str(self.project)]['discovery_manifests']['.agents/skills.json']
        owned['sha256'] = hashlib.sha256(old.encode()).hexdigest()
        state_path.write_text(c.text_json(state), encoding='utf-8')
        sentinels = [self.project / name for name in ('.gemini/settings.json', '.gemini/agents/legacy.md', '.agents/agents.json')]
        for path in sentinels:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'legacy fixture\n')
        before = self.snapshot()
        self.pub('repair', '--offline', '--dry-run')
        self.assertEqual(self.snapshot(), before)
        self.pub('repair', '--offline')
        self.assertEqual(active.read_text(), expected)
        self.assertTrue(local_store.is_dir())
        self.assertEqual([path.read_bytes() for path in sentinels], [b'legacy fixture\n'] * len(sentinels))

    def test_project_discovery_tracks_pins_and_refuses_artifact_drift(self):
        self.pub('install', 'alpha', '--no-update')
        active = self.project / '.agents/skills.json'

        def selected():
            entry, = json.loads(active.read_text())['entries']
            self.assertEqual(entry['include_only'], ['alpha'])
            return self.project / entry['path'] / 'alpha/SKILL.md'

        old = selected()
        self.pub('pin', 'alpha')
        updated = b'---\nname: alpha\ndescription: New exact version\n---\n\nUpdated.\n'
        (self.source / 'skills/alpha/SKILL.md').write_bytes(updated)
        self.publish('Update alpha')
        self.pub('tap', 'fetch', TAP)
        self.pub('upgrade', '--no-update')
        self.assertEqual(selected(), old)
        self.pub('unpin', 'alpha')
        self.pub('upgrade', '--no-update')
        current = selected()
        self.assertNotEqual(current, old)
        self.assertEqual(current.read_bytes(), updated)
        self.assertTrue(old.is_file())
        artifact = current.parents[2]
        artifact.rename(self.base / 'moved-fixture-artifact')
        self.assertEqual(self.pub('status', '--check', code=7)['error']['code'], 'state.drift')
        self.pub('repair', '--offline')
        self.assertEqual(current.read_bytes(), updated)
        current.chmod(0o644)
        current.write_bytes(b'tampered')
        before = self.snapshot()
        self.assertEqual(self.pub('repair', '--offline', code=4)['error']['code'], 'artifact.corrupt')
        self.assertEqual(self.snapshot(), before)

    def test_project_artifact_parent_link_never_writes_outside(self):
        store_parent = self.project / '.mask'
        store_parent.mkdir()
        destination = self.base / 'outside'
        destination.mkdir()
        (destination / 'untouched').write_text('outside')
        (store_parent / 'antigravity').symlink_to(destination, target_is_directory=True)
        before = self.snapshot()
        result = self.pub('install', 'alpha', '--no-update', code=4)
        self.assertEqual(result['error']['code'], 'target.parent_link')
        self.assertEqual(self.snapshot(), before)

    def test_launch_invokes_agy_with_manifest_and_literal_args(self):
        if os.name == 'nt':
            self.skipTest('POSIX executable fixture')
        self.declare_pinned(('alpha',), fetch=False)
        path = self.base / 'bin'
        path.mkdir()
        agy = path / 'agy'
        agy.write_text(f'#!{sys.executable}\nimport json, sys\nfrom pathlib import Path\n'
                       "entry, = json.loads(Path('.agents/skills.json').read_text())['entries']\n"
                       "assert (Path(entry['path']) / 'alpha/SKILL.md').is_file()\n"
                       'print(json.dumps(sys.argv[1:]))\n')
        agy.chmod(0o755)
        args = [sys.executable, '-B', str(ENTRY), 'launch', '--agent', 'gemini', '--project', str(self.project),
                '--json', '--', '-p', 'literal space']
        env = self.environment({'PATH': str(path) + os.pathsep + os.environ['PATH']})
        blocked = subprocess.run(args, cwd=self.project, env=env, capture_output=True, text=True)
        self.assertEqual(blocked.returncode, 4, blocked.stdout)
        self.assertEqual(json.loads(blocked.stdout)['error']['code'], 'integration.approval_required')
        self.pub('integration', 'approve', '--project', self.project)
        run = subprocess.run(args, cwd=self.project, env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, (run.stdout, run.stderr))
        host = json.loads(run.stdout)['data']['host']
        self.assertEqual(host['executable'], str(agy))
        self.assertEqual(json.loads(host['stdout']), ['-p', 'literal space'])

    def test_gemini_static_role_writes_antigravity_paths(self):
        agy_role_bytes = (
            '---\n'
            'name: rfc-scout\n'
            'description: "Antigravity scout"\n'
            'model: "flash"\n'
            'mainAgent: false\n'
            'subagent: true\n'
            'tools:\n'
            '  - read_file\n'
            '  - run_command\n'
            '  - manage_task\n'
            '  - grep_search\n'
            '---\n\n# rfc-scout\n'
        ).encode('utf-8')
        agy_sha = hashlib.sha256(agy_role_bytes).hexdigest()
        skill_dir = self.add_skill('gamma', 'Gamma workflow.')
        (skill_dir / 'assets').mkdir(parents=True)
        (skill_dir / 'assets/rfc-scout.md').write_bytes(agy_role_bytes)
        (skill_dir / 'mask-workflow.json').write_text(json.dumps(dict(
            schema_version=1,
            inputs=[],
            native_roles=[dict(agent='gemini', name='rfc-scout', asset=dict(path='assets/rfc-scout.md', sha256=agy_sha))],
        ), indent=2) + '\n')
        self.publish('Add gamma with Antigravity static role')
        self.pub('tap', 'fetch', TAP)

        preview = self.pub('install', 'gamma', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'gamma', '--project', self.project, '--no-update', '--approve-plan', preview['data']['plan_hash'])
        self.assertEqual((self.project / '.agents/agents/rfc-scout.md').read_bytes(), agy_role_bytes)
        self.assertFalse((self.project / '.gemini/agents').exists())
        self.assertFalse((self.project / '.agents/agents.json').exists())

        rem = self.pub('uninstall', 'gamma', '--project', self.project, '--dry-run')
        self.pub('uninstall', 'gamma', '--project', self.project, '--approve-plan', rem['data']['plan_hash'])
        self.assertFalse((self.project / '.agents/agents/rfc-scout.md').exists())

        # User scope deploys Antigravity roles into ~/.gemini/config/agents/<name>.md.
        uprev = self.pub('install', 'gamma', '--user', '--dry-run', '--no-update')
        self.pub('install', 'gamma', '--user', '--no-update', '--approve-plan', uprev['data']['plan_hash'])
        self.assertEqual((self.personal / '.gemini/config/agents/rfc-scout.md').read_bytes(), agy_role_bytes)
        self.assertFalse((self.personal / '.gemini/agents').exists())
        self.assertFalse((self.personal / '.gemini/config/agents.json').exists())
        urem = self.pub('uninstall', 'gamma', '--user', '--dry-run')
        self.pub('uninstall', 'gamma', '--user', '--approve-plan', urem['data']['plan_hash'])
        self.assertFalse((self.personal / '.gemini/config/agents/rfc-scout.md').exists())

    def test_adopt_preserves_unmanaged_manifest_appearing_after_preview(self):
        preview = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'alpha', '--project', self.project, '--no-update', '--approve-plan', preview['data']['plan_hash'])
        manifest_path = self.project / '.agents/skills.json'
        identical_bytes = manifest_path.read_text(encoding='utf-8')
        row = json.loads((self.project / '.mask.lock.json').read_text(encoding='utf-8'))['packages'][0]
        target = store.location(self.home, row['payload_digest'], 'alpha')[1]

        self.call('project', 'unregister', '--project', self.project, '--keep-links')
        manifest_path.unlink()
        self.call('project', 'register', '--project', self.project)

        adopt_args = ('link', 'adopt', '--project', self.project, '--skill', 'alpha', '--target', 'gemini', '--expect-source', target)
        adopt_preview = self.call(*adopt_args, '--dry-run')
        # A byte-identical unmanaged manifest appears after preview.
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(identical_bytes, encoding='utf-8')
        self.call(*adopt_args, '--expect-plan-hash', adopt_preview['data']['plan_hash'])

        state = json.loads((self.home / 'state.json').read_text(encoding='utf-8'))
        self.assertNotIn('discovery_manifests', state['projects'][str(self.project)])

        # Adopting the remaining links and attempting repair/apply must collide and preserve the file.
        for agent in ('claude', 'codex'):
            other = ('link', 'adopt', '--project', self.project, '--skill', 'alpha', '--target', agent, '--expect-source', target)
            p = self.call(*other, '--dry-run')
            self.call(*other, '--expect-plan-hash', p['data']['plan_hash'])
        collision = self.pub('repair', '--project', self.project, '--offline', code=4)
        self.assertEqual(collision['error']['code'], 'target.collision')
        self.assertEqual(manifest_path.read_text(encoding='utf-8'), identical_bytes)

        # Uninstalling alpha removes the adopted symlink but must never claim or delete the unmanaged manifest.
        rem_prev = self.pub('uninstall', 'alpha', '--project', self.project, '--dry-run')
        self.pub('uninstall', 'alpha', '--project', self.project, '--approve-plan', rem_prev['data']['plan_hash'])
        self.assertFalse((self.project / '.gemini/skills/alpha').exists())
        self.assertTrue(manifest_path.is_file())
        self.assertEqual(manifest_path.read_text(encoding='utf-8'), identical_bytes)

    def test_antigravity_session_start_hook_and_preserves_claude(self):
        agy_hooks = self.project / '.agents/hooks.json'
        agy_hooks.parent.mkdir(parents=True, exist_ok=True)
        agy_original = {
            'lint-checker': {'PostToolUse': [{'matcher': 'run_command', 'hooks': [{'type': 'command', 'command': 'echo lint'}]}]},
        }
        agy_hooks.write_text(json.dumps(agy_original), encoding='utf-8')

        claude_settings = self.project / '.claude/settings.local.json'
        claude_settings.parent.mkdir(parents=True, exist_ok=True)
        claude_original = dict(hooks=dict(SessionStart=[dict(matcher='startup', hooks=[dict(type='command', command='echo user-claude')])]))
        claude_settings.write_text(json.dumps(claude_original), encoding='utf-8')

        self.call('integration', 'enable', '--agent', 'gemini', '--project', self.project)
        self.call('integration', 'enable', '--agent', 'claude', '--project', self.project)

        agy_updated = json.loads(agy_hooks.read_text(encoding='utf-8'))
        self.assertEqual(agy_updated['lint-checker'], agy_original['lint-checker'])
        self.assertIn('mask-readiness', agy_updated)
        handlers = agy_updated['mask-readiness']['SessionStart']
        self.assertEqual(len(handlers), 1)
        self.assertEqual(handlers[0]['type'], 'command')
        self.assertEqual(handlers[0]['timeout'], 45)
        self.assertNotIn('matcher', handlers[0])
        self.assertNotIn('hooks', handlers[0])
        self.assertFalse((self.project / '.gemini/settings.json').exists())

        # Verify Antigravity SessionStart host-hook protojson output (ready and blocked).
        def run_host_hook():
            run = subprocess.run([sys.executable, '-B', str(ENTRY.parent / 'mask_integration.py'), 'host-hook', str(self.home), 'gemini'],
                                 cwd=self.project, input='{}', capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)

        self.declare_pinned(('alpha',), fetch=False)
        self.call('source', 'fetch', '--locked', '--offline', '--project', self.project)
        blocked = run_host_hook()
        steps = blocked['injectSteps']
        self.assertEqual([list(step) for step in steps], [['systemMessage']])
        self.assertIn('MASK readiness is blocked', steps[0]['systemMessage']['systemMessage'])
        self.assertNotIn('terminationBehavior', blocked)
        self.call('integration', 'approve', '--project', self.project)
        ready = run_host_hook()
        self.assertEqual(len(ready['injectSteps']), 1)
        self.assertIn('systemMessage', ready['injectSteps'][0])

        # Claude hook contract stays intact.
        claude_updated = json.loads(claude_settings.read_text(encoding='utf-8'))
        self.assertEqual(claude_updated['hooks']['SessionStart'][0], claude_original['hooks']['SessionStart'][0])
        claude_mask = claude_updated['hooks']['SessionStart'][1]
        self.assertEqual(claude_mask['matcher'], 'startup|resume|clear|compact')
        self.assertEqual(claude_mask['hooks'][0]['timeout'], 45)

        self.call('integration', 'disable', '--agent', 'gemini', '--project', self.project)
        self.call('integration', 'disable', '--agent', 'claude', '--project', self.project)
        self.assertEqual(json.loads(agy_hooks.read_text(encoding='utf-8')), agy_original)
        self.assertEqual(json.loads(claude_settings.read_text(encoding='utf-8')), claude_original)

    def test_uninstall_releases_ownership_of_already_missing_manifest(self):
        for scope, scope_args, manifest_path, link_path in (
            ('project', ('--project', self.project), self.project / '.agents/skills.json', self.project / '.gemini/skills/alpha'),
            ('user', ('--user',), self.personal / '.gemini/config/skills.json', self.personal / '.gemini/skills/alpha'),
        ):
            with self.subTest(scope=scope):
                prev = self.pub('install', 'alpha', *scope_args, '--dry-run', '--no-update')
                self.pub('install', 'alpha', *scope_args, '--no-update', '--approve-plan', prev['data']['plan_hash'])
                self.assertTrue(manifest_path.is_file())
                manifest_path.unlink()

                rem_prev = self.pub('uninstall', 'alpha', *scope_args, '--dry-run')
                self.pub('uninstall', 'alpha', *scope_args, '--approve-plan', rem_prev['data']['plan_hash'])
                self.assertFalse(link_path.exists())
                self.assertFalse(manifest_path.exists())
                state = json.loads((self.home / 'state.json').read_text(encoding='utf-8'))
                record = state['projects'][str(self.project)] if scope == 'project' else state['user']
                self.assertNotIn('discovery_manifests', record)

        # Drift protection for edited manifests stays intact on uninstall.
        prev = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'alpha', '--project', self.project, '--no-update', '--approve-plan', prev['data']['plan_hash'])
        manifest_path = self.project / '.agents/skills.json'
        edited = '{"entries": [{"path": "/user/edited"}]}\n'
        manifest_path.write_text(edited, encoding='utf-8')
        failed = self.pub('uninstall', 'alpha', '--project', self.project, '--dry-run', code=4)
        self.assertEqual(failed['error']['code'], 'target.drift')
        self.assertEqual(manifest_path.read_text(encoding='utf-8'), edited)

    def test_dev_link_aliased_directory_selects_only_approved_directory(self):
        # Map skill id 'alpha' to 'skills/alias-alpha' beside a neighboring package and decoy 'skills/alpha'.
        alias_dir = self.source / 'skills/alias-alpha'
        (self.source / 'skills/alpha').rename(alias_dir)
        decoy = self.source / 'skills/alpha'
        decoy.mkdir()
        (decoy / 'SKILL.md').write_text('---\nname: alpha\ndescription: Unapproved decoy\n---\n', encoding='utf-8', newline='\n')
        neighbor = self.source / 'skills/neighbor'
        neighbor.mkdir()
        (neighbor / 'SKILL.md').write_text('---\nname: neighbor\ndescription: Unselected neighbor\n---\n', encoding='utf-8', newline='\n')
        (self.source / 'mask-source.json').write_text(json.dumps(dict(
            schema_version=1,
            packages=dict(alpha='skills/alias-alpha', beta='skills/beta'),
        ), indent=2) + '\n', encoding='utf-8', newline='\n')
        self.git(self.source, 'add', 'mask-source.json')
        self.publish('Map alpha to skills/alias-alpha beside neighbor')
        authoring = self.project / 'local-authoring'
        self.source.rename(authoring)
        self.source = authoring
        self.call('tap', 'remove', TAP)
        self.authoring_init()
        self.pub('tap', 'fetch', TAP)

        prev = self.pub('install', 'alpha', '--project', self.project, '--dry-run', '--no-update')
        self.pub('install', 'alpha', '--project', self.project, '--no-update', '--approve-plan', prev['data']['plan_hash'])
        self.call('source', 'dev-link', TAP + '/alpha', '--project', self.project, '--authoring-root', self.source)

        link = self.project / '.gemini/skills/alpha'
        self.assertEqual(link.resolve(), authoring / 'skills/alias-alpha')
        manifest = json.loads((self.project / '.agents/skills.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest, dict(entries=[dict(path='local-authoring/skills', include_only=['alias-alpha'])]))

    def test_external_dev_link_warns_for_all_and_refuses_antigravity_only(self):
        self.call('tap', 'remove', TAP)
        self.authoring_init()
        self.pub('tap', 'fetch', TAP)
        self.pub('install', 'alpha', '--project', self.project, '--no-update')
        dev_args = ('skill', 'dev-link', TAP + '/alpha', '--project', self.project, '--authoring-root', self.source)
        outcome = self.pub(*dev_args)
        self.assertIn('target.discovery_outside_workspace', {warning['code'] for warning in outcome['warnings']})
        rows = {row['agent']: row for row in outcome['data']['outcomes']}
        self.assertEqual(rows['gemini']['discovery'], 'outside_workspace')
        self.assertFalse(rows['gemini'].get('deployed', False))
        self.assertTrue(rows['codex']['deployed'])
        self.assertTrue(rows['claude']['deployed'])
        self.assertFalse((self.project / '.agents/skills.json').exists())
        status = self.pub('status', '--check')
        self.assertEqual(next(row for row in status['data']['outcomes'] if row['agent'] == 'gemini')['discovery'], 'outside_workspace')
        self.pub('skill', 'dev-link', TAP + '/alpha', '--project', self.project, '--to-pinned')
        self.pub('project', 'set-targets', 'gemini', '--project', self.project)
        before = self.snapshot()
        self.assertEqual(self.pub(*dev_args, code=4)['error']['code'], 'target.discovery_outside_workspace')
        self.assertEqual(self.snapshot(), before)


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
