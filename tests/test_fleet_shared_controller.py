"""Public CLI acceptance for independently signed access to one fleet."""
from pathlib import Path
import shutil
import sys

import mask_control as control
import mask_core as core
import mask_fleet as fleet
import mask_rpc as rpc
from tests.public_support import ENTRY
from tests.test_fleet_rpc import FleetRpcFixture, REVISION, URI


class SharedControllerTests(FleetRpcFixture):
    def setUp(self):
        super().setUp()
        self.primary_file = self.base / 'primary.json'
        self.primary_file.write_text(core.text_json(self.controller), encoding='utf-8')
        self.auxiliary = self.key('independent controller key')
        self.auxiliary_public = self.auxiliary.with_suffix('.pub')
        self.desired = self.base / 'desired.git'
        self.git(self.base, 'init', '--bare', '-q', str(self.desired))
        self.policy['epoch'] += 1
        self.policy['scopes']['personal']['rollout'] = True
        self.authorize(self.policy)

    def run_cli(self, home, *args, code=0):
        return self.cli(home, *args, code=code, env=self.env)

    def review(self, home, *args, code=0):
        preview = self.run_cli(home, *args, '--dry-run')
        return self.run_cli(home, *args, '--approve-plan', preview['data']['plan_hash'], code=code)

    def join(self, home):
        args = ('fleet', 'controller', 'join', '--primary', self.primary_file, '--signing-key', self.auxiliary)
        self.assertEqual(self.run_cli(home, *args, code=4)['error']['code'], 'confirmation.required')
        joined = self.review(home, *args)['data']
        self.assertEqual(joined['identity'], self.controller)
        self.assertNotEqual(joined['signer'], self.controller['fingerprint'])
        return fleet.get_identity(home, 'controller')

    def trust_device(self):
        return self.review(self.device_home, 'fleet', 'device', 'trust-signer', '--signer-key', self.auxiliary_public)

    def configure(self, home):
        self.review(home, 'fleet', 'control', 'configure', self.desired)

    def trust_history(self, home, after):
        return self.review(home, 'fleet', 'control', 'trust-signer', '--signer-key', self.auxiliary_public,
                           '--after', after)['data']['history_signer']

    def test_same_home_enrollment_is_reviewed_and_uses_device_signed_rpc(self):
        signer = self.join(self.device_home)
        descriptor = self.run_cli(self.device_home, 'fleet', 'device', 'descriptor')['data']
        enroll = ('fleet', 'device', 'enroll', 'laptop', '--local')
        self.assertEqual(self.run_cli(self.device_home, *enroll, '--dry-run', code=4)['error']['code'],
                         'fleet.signer_denied')
        self.run_cli(self.device_home, *enroll, '--binding', self.primary_file, code=2)
        self.run_cli(self.device_home, *enroll, code=4)
        self.trust_device()
        self.assertEqual(self.review(self.device_home, *enroll)['data']['transport'], 'local')
        visible = self.run_cli(self.device_home, 'fleet', 'capability', '--device', 'laptop')['data']['devices'][0]
        self.assertEqual(visible['capabilities']['authority'], descriptor['authority'])
        self.assertEqual(visible['capabilities']['device'], descriptor['device'])
        displayed = self.run_cli(self.device_home, 'fleet', 'device', 'show', 'laptop')['data']
        self.assertFalse({'launcher', 'host_fingerprint', 'endpoint'} & displayed.keys())

        self.configure(self.device_home)
        self.trust_history(self.device_home, 'empty')
        changed = self.review(self.device_home, 'fleet', 'install', 'fixture/alpha')['data']
        self.assertTrue(changed['installed_everywhere'])
        self.assertTrue(self.link.is_symlink())
        record = rpc.state_at(self.device_home)['user']['profiles']['fleet-' + self.controller['id']]
        self.assertEqual(record['fleet_controller'], self.controller['id'])

        wrong = rpc.request(signer, self.device, self.policy, 'inspect', {'scope': 'unapproved'}, revision=REVISION)
        self.send(wrong, error='fleet.scope_denied')
        spoofed = dict(self.packet('capabilities')['intent'], **fleet.signing_marker(signer))
        self.send(dict(intent=spoofed, signature=fleet.sign(spoofed, self.signer, fleet.INTENT)),
                  error='fleet.signature_invalid')
        unmarked = self.packet('capabilities')['intent']
        self.send(dict(intent=unmarked, signature=fleet.sign(unmarked, signer, fleet.INTENT)),
                  error='fleet.signature_invalid')
        self.review(self.device_home, 'fleet', 'device', 'revoke-signer')
        refusal = self.run_cli(self.device_home, 'fleet', 'ping', '--device', 'laptop', code=4)
        self.assertEqual(refusal['data']['devices'][0]['error']['code'], 'fleet.signer_denied')
        self.assertEqual(self.send(self.packet('capabilities'))['authority'], descriptor['authority'])
        self.run_cli(self.device_home, 'fleet', 'device', 'trust-signer', '--signer-key', self.auxiliary_public,
                     '--dry-run', code=4)

    def fixture_ssh(self):
        if shutil.which('ssh.exe' if sys.platform == 'win32' else 'ssh') is None:
            self.skipTest('OpenSSH ssh is unavailable')
        # Keep real SSH config resolution and signed request/response checks.
        # The test relay substitutes only the network leg with a fixed RPC subprocess.
        self.entrypoint = self.base / 'fixture-mask.py'
        self.entrypoint.write_text(
            'import sys\n'
            'from pathlib import Path\n'
            f'sys.path.insert(0, {str(ENTRY.parent)!r})\n'
            'import mask, mask_transport as transport\n'
            'def relay(peer, packet, timeout, context):\n'
            '    return transport.local_exchange(Path(peer["launcher"]["home"]), peer, packet, timeout, context)\n'
            'transport.ssh_exchange = relay\n'
            'raise SystemExit(mask.main())\n',
            encoding='utf-8',
        )
        self.ssh_config = self.base / 'ssh-config'
        self.ssh_config.write_text(
            'Host first\n    HostName primary.invalid\n    User fixture\n    Port 2244\n'
            'Host second\n    HostName auxiliary.invalid\n    User fixture\n    Port 2245\n',
            encoding='utf-8',
        )
        descriptor = self.run_cli(self.device_home, 'fleet', 'device', 'descriptor')['data']
        self.binding_file = self.base / 'binding.json'
        binding = dict(schema_version=1, device=descriptor['device'], authority=descriptor['authority'],
                       host_key=self.controller['key'],
                       launcher=dict(python=sys.executable, program=str(ENTRY), home=str(self.device_home)))
        self.binding_file.write_text(core.text_json(binding), encoding='utf-8')

    def enroll_ssh(self, home, alias):
        view = self.review(home, 'fleet', 'device', 'enroll', 'laptop', '--ssh-config-alias', alias, '--binding',
                           self.binding_file, '--ssh-config', self.ssh_config)['data']
        self.assertEqual(view['device'], self.device)
        return view['endpoint']

    def test_both_controllers_share_history_with_distinct_endpoints_and_revocation(self):
        self.fixture_ssh()
        self.configure(self.controller_home)
        observed = ('fleet', 'control', 'trust-signer', '--signer-key', self.auxiliary_public, '--after', 'observed')
        self.assertEqual(self.run_cli(self.controller_home, *observed, '--dry-run', code=4)['error']['code'],
                         'fleet.control_unobserved')
        primary_endpoint = self.enroll_ssh(self.controller_home, 'first')
        self.run_cli(self.controller_home, 'tap', 'fixture', URI, '--pin-transport')
        self.run_cli(self.controller_home, 'tap', 'fetch', 'fixture')
        old = self.review(self.controller_home, 'fleet', 'install', 'fixture/alpha')['data']
        self.assertTrue(old['installed_everywhere'])

        second = self.base / 'second mask home'
        self.join(second)
        self.configure(second)
        self.run_cli(second, 'tap', 'fixture', URI, '--pin-transport')
        self.run_cli(second, 'tap', 'fetch', 'fixture')
        self.assertFalse(self.run_cli(second, 'fleet', 'operation', 'show', old['operation_id'])['data']['complete'])
        self.assertEqual(self.run_cli(second, *observed, '--dry-run', code=4)['error']['code'], 'fleet.signer_denied')
        self.trust_device()
        aux_endpoint = self.enroll_ssh(second, 'second')
        self.assertNotEqual(primary_endpoint, aux_endpoint)
        unavailable = self.desired.with_suffix('.unavailable')
        self.desired.rename(unavailable)
        try:
            reviewed = self.review(self.controller_home, *observed)['data']
            self.assertEqual(reviewed['history_anchor_source'], 'local_observation')
            trust = reviewed['history_signer']
            self.assertEqual(trust['after'], dict(sequence=1, intent=old['desired_revision']))
        finally:
            unavailable.rename(self.desired)
        self.assertEqual(self.trust_history(second, old['operation_id']), trust)
        removed = self.review(second, 'fleet', 'remove', 'fixture/alpha', '--device', 'laptop', '--scope', 'user')['data']
        self.assertTrue(removed['complete'])
        self.assertEqual(removed['sequence'], 2)
        self.assertTrue(self.link.is_symlink())  # local contribution survived the shared removal
        self.assertTrue(self.run_cli(self.controller_home, 'fleet', 'sync')['data']['complete'])
        self.assertTrue(self.run_cli(self.controller_home, 'fleet', 'operation', 'show',
                                     removed['operation_id'])['data']['complete'])
        head = self.run_cli(self.controller_home, 'fleet', 'control', 'show', '--history')['data']['history_head']
        self.assertEqual(head['operation'], removed['operation_id'])
        observer = self.base / 'history observer'
        self.join(observer)
        self.configure(observer)
        self.assertEqual(self.run_cli(observer, 'fleet', 'control', 'show', '--history', code=4)['error']['code'],
                         'fleet.signer_denied')
        self.assertEqual(self.trust_history(observer, old['operation_id']), trust)
        with control.snapshot(second, control.settings(second), fleet.get_identity(second, 'controller')) as history:
            self.assertNotIn('signer', history.events[0])
            self.assertEqual(history.events[1]['signer'], trust['fingerprint'])
            self.assertIn('authority', history.events[1]['targets'][0])

        with control.snapshot(self.controller_home, control.settings(self.controller_home), self.signer) as stale:
            self.review(self.controller_home, 'fleet', 'control', 'revoke-signer', '--through', removed['operation_id'])
            with self.assertRaisesRegex(core.MaskError, 'Local history trust changed'):
                control.remember(self.controller_home, stale)
        newest = self.review(self.controller_home, 'fleet', 'install', 'fixture/alpha')['data']
        self.assertEqual(newest['sequence'], 3)
        self.assertEqual(self.run_cli(second, 'fleet', 'operation', 'show', newest['operation_id'])['data']['sequence'], 3)
        late = self.review(second, 'fleet', 'remove', 'fixture/alpha', '--device', 'laptop', '--scope', 'user')['data']
        self.assertEqual(late['sequence'], 4)
        self.assertEqual(self.run_cli(self.controller_home, 'fleet', 'operation', 'show', late['operation_id'],
                                     code=4)['error']['code'], 'fleet.signer_denied')
        self.assertEqual(self.enroll_ssh(self.controller_home, 'first'), primary_endpoint)

    def test_observed_admission_approval_binds_the_exact_local_anchor(self):
        self.configure(self.controller_home)
        settings = control.settings(self.controller_home)
        target = dict(name='laptop', device=self.device['id'], device_epoch=self.policy['epoch'],
                      scope='personal', scope_type='user', profile=None)

        def remember_event(label):
            with control.snapshot(self.controller_home, settings, self.signer) as history:
                entry = control.event(settings, self.signer, history.events, 'remove', label * 32, [target], {})
                control.publish(history, entry, self.signer)
                control.remember(self.controller_home, history)

        remember_event('a')
        args = ('fleet', 'control', 'trust-signer', '--signer-key', self.auxiliary_public, '--after', 'observed')
        preview = self.run_cli(self.controller_home, *args, '--dry-run')['data']
        self.assertEqual(preview['history_signer']['after']['sequence'], 1)
        remember_event('b')
        self.run_cli(self.controller_home, *args, '--approve-plan', preview['plan_hash'], code=4)
        show = self.run_cli(self.controller_home, 'fleet', 'control', 'show')['data']
        self.assertNotIn('history_signer', show)
