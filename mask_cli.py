"""The public v2 command surface. Legacy operation names remain private journal IDs."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from pathlib import Path
import sys
import time

import mask_core as c

SCOPES = [('project', 'value'), ('user', 'flag'), ('all', 'flag')]
SINGLE = SCOPES[:2]
OFFLINE = [('offline', 'flag')]
REFRESH = OFFLINE + [('no-update', 'flag')]
FLEET_TARGET = [('device', 'repeat'), ('all-devices', 'flag'), ('scope', 'value'),
                ('project-alias', 'value'), ('forward', 'flag'), ('timeout', 'int')]
COMMANDS = {
    'capabilities': (False, False, []),
    'user.export': (True, False, [('output', 'required'), ('effective', 'flag'), ('freeze-agents', 'flag')]),
    'user.import': (True, True, [('location', 'pos'), ('replace', 'flag'), ('apply', 'flag'), ('user-home', 'value')] + OFFLINE),
    'profile.subscribe': (True, True, [('location', 'pos'), ('name', 'value'), ('user', 'flag')] + OFFLINE),
    'profile.unsubscribe': (True, False, [('name', 'pos'), ('user', 'flag')]),
    'profile.inspect': (False, False, [('location', 'pos')]),
    'tap': (True, False, [('name', 'optional'), ('url', 'optional'), ('ref', 'value'), ('packages', 'value'), ('checkout', 'value'), ('autocrlf', 'flag'), ('pin-transport', 'flag')]),
    'untap': (True, False, [('name', 'pos')]),
    'update': (True, True, [('stash', 'flag')]),
    'update.report': (False, False, SCOPES + [('skill', 'repeat'), ('allow-ref-rebind', 'flag'), ('independent', 'flag'), ('limit', 'int'), ('offset', 'int'), ('output', 'value')]),
    'rpc': (False, True, [('stdio', 'flag')]),
    'fleet.controller.init': (True, False, [('name', 'pos'), ('signing-key', 'required')]),
    'fleet.controller.join': (True, False, [('primary', 'required'), ('signing-key', 'required')]),
    'fleet.controller.show': (False, False, []),
    'fleet.control.configure': (True, False, [('repository', 'pos'), ('epoch', 'int'), ('import-mode', 'value'), ('receipts', 'value')]),
    'fleet.control.show': (False, True, [('history', 'flag')]),
    'fleet.control.trust-signer': (True, True, [('signer-key', 'required'), ('after', 'required')]),
    'fleet.control.revoke-signer': (True, True, [('through', 'required')]),
    'fleet.install': (True, True, [('input', 'pos'), ('mode', 'value'), ('into', 'value'),
                                   ('ref', 'value'), ('path', 'value')] + FLEET_TARGET),
    'fleet.update': (True, True, [('input', 'optional')] + FLEET_TARGET),
    'fleet.upgrade': (True, True, [('all', 'flag'), ('inventory', 'value')] + FLEET_TARGET),
    'fleet.tap': (True, True, [('name', 'optional'), ('url', 'optional'), ('ref', 'value'), ('packages', 'value'),
                               ('device', 'repeat'), ('timeout', 'int')]),
    'fleet.untap': (True, True, [('name', 'pos'), ('device', 'repeat'), ('timeout', 'int')]),
    'fleet.remove': (True, True, [('input', 'pos')] + FLEET_TARGET),
    'fleet.sync': (True, True, [('device', 'repeat'), ('all', 'flag'), ('local', 'flag'), ('timeout', 'int')]),
    'fleet.operation.show': (False, True, [('operation', 'pos')]),
    'fleet.operation.wait': (True, True, [('operation', 'pos'), ('timeout', 'int')]),
    'fleet.operation.cancel': (True, True, [('operation', 'pos')]),
    'fleet.operation.rollback': (True, True, [('operation', 'pos'), ('timeout', 'int')]),
    'fleet.runner.enable': (True, False, [('interval', 'int')]),
    'fleet.runner.disable': (True, False, []),
    'fleet.runner.status': (False, False, []),
    'fleet.runner.tick': (True, True, []),
    'fleet.device.enroll': (True, True, [('name', 'pos'), ('local', 'flag'), ('ssh-config-alias', 'value'),
                                       ('ssh-config', 'value'), ('binding', 'value')]),
    'fleet.device.show': (False, False, [('name', 'pos')]),
    'fleet.device.list': (False, False, []),
    'fleet.device.revoke': (True, False, [('name', 'pos')]),
    'fleet.ping': (False, True, [('device', 'value'), ('all', 'flag'), ('parallel', 'int'), ('timeout', 'int')]),
    'fleet.capability': (False, True, [('device', 'value'), ('all', 'flag'), ('parallel', 'int'), ('timeout', 'int')]),
    'fleet.device.init': (True, False, [('name', 'pos'), ('signing-key', 'required')]),
    'fleet.device.authorize': (True, False, [('policy', 'required')]),
    'fleet.device.revoke-controller': (True, False, []),
    'fleet.device.trust-signer': (True, False, [('signer-key', 'required')]),
    'fleet.device.revoke-signer': (True, False, []),
    'fleet.device.descriptor': (False, False, []),
    'report': (False, False, [('operation', 'pos'), ('format', 'value'), ('output', 'value'), ('limit', 'int'), ('offset', 'int')]),
    'diff': (False, False, [('id', 'pos'), ('from', 'required'), ('to', 'required'), ('patch', 'flag')]),
    'cleanup': (True, False, []),
    'search': (False, False, [('query', 'optional')]),
    'info': (False, False, [('id', 'pos'), ('content', 'flag')]),
    'bundle.list': (False, False, [('source', 'value')]),
    'bundle.show': (False, False, [('bundle', 'pos')]),
    'bundle.install': (True, True, [('bundle', 'pos')] + SINGLE + [('replace', 'flag')] + OFFLINE),
    'bundle.uninstall': (True, False, [('bundle', 'pos')] + SINGLE + OFFLINE),
    'bundle.upgrade': (True, True, [('bundle', 'pos')] + SINGLE + [('allow-ref-rebind', 'flag')] + OFFLINE),
    'register': (True, True, [('path', 'optional'), ('rebind', 'flag')] + SINGLE + OFFLINE),
    'unregister': (True, False, [('path', 'optional')] + SINGLE + [('keep-links', 'flag')]),
    'install': (True, True, [('ids', 'many')] + SINGLE + [('agent', 'repeat')] + REFRESH),
    'uninstall': (True, False, [('ids', 'many')] + SINGLE),
    'list': (False, False, SCOPES + [('include-unmanaged', 'flag'), ('limit', 'int'), ('offset', 'int')]),
    'upgrade': (True, True, [('ids', 'some')] + SCOPES + [('allow-ref-rebind', 'flag'), ('commit', 'flag'), ('independent', 'flag')] + REFRESH),
    'pin': (True, False, [('id', 'optional')] + SCOPES),
    'unpin': (True, False, [('id', 'optional')] + SCOPES),
    'repair': (True, True, SCOPES + OFFLINE),
    'status': (False, False, SCOPES + [('check', 'flag'), ('workflow-profile', 'repeat'), ('workflow-agent', 'value')]),
    'integration.run': (True, True, SINGLE + [('event', 'value'), ('check', 'flag'), ('offline', 'flag'), ('workflow-profile', 'repeat')]),
}
# Advanced operations retain their validated engines but live under the right object.
RENAMES = {'uninstall': 'remove', 'status': 'doctor', 'search': 'skill.list', 'info': 'skill.show',
           'untap': 'tap.remove', 'skill.dev-link': 'source.dev-link', 'integration.run': 'ensure',
           'tap.migrate': 'doctor'}
for action in ('fetch', 'show', 'inspect', 'repair-cache', 'publish'):
    RENAMES['tap.' + action] = 'source.' + action
KEEP = ('config.show', 'config.set', 'inventory', 'skill.where-used', 'skill.validate', 'skill.import', 'skill.provenance',
        'skill.record-adaptation', 'project.set-targets', 'project.set-agents', 'user.set-targets', 'user.set-agents',
        'selection-policy.set', 'selection-policy.clear', 'compatibility.override', 'compatibility.clear',
        'integration.approve', 'integration.revoke', 'integration.inspect', 'integration.enable', 'integration.disable',
        'launch', 'workspace.forget', 'link.adopt', 'recover', 'tap.transport', 'lock', 'self.status', 'self.install', 'self.uninstall')

HELP = {
    'rpc': ('Read one bounded signed MASK RPC request on stdin and respond on stdout.', 'mask rpc --stdio'),
    'fleet.controller.init': ('Bind a stable controller identity to an existing local OpenSSH signing key.', None),
    'fleet.controller.join': ('Review joining the exact existing controller identity with an independent local key.', None),
    'fleet.controller.show': ('Show the public local controller signing identity.', None),
    'fleet.control.configure': ('Review the private Git repository and epoch for signed fleet desired state.', 'mask fleet control configure REPOSITORY --dry-run --json'),
    'fleet.install': ('Install one exact skill contribution. Defaults to authorized personal scopes on enrolled devices.', 'mask fleet install SKILL --dry-run'),
    'fleet.update': ('Update the MASK program on all active enrolled devices by default. Use --device NAME to select devices. Preview reads devices over signed SSH and the approved program origin over Git. An explicit SOURCE/ID retains the fleet skill rollout command.', 'mask fleet update --dry-run\nmask fleet update TAP/SKILL --all-devices --scope user --dry-run'),
    'fleet.upgrade': ('Review peer drift and upgrade authorized scopes. Use --inventory FILE to check named primaries against published controls. Preview reads devices over signed SSH, the controller’s fetched tap catalogs and the configured desired-state repository.', 'mask fleet upgrade --all --dry-run'),
    'fleet.tap': ('List centrally managed taps, or review adding NAME URL to all active enrolled devices or selected --device names.', 'mask fleet tap\nmask fleet tap team https://github.com/owner/skills.git --dry-run'),
    'fleet.untap': ('Review removing an unused fleet-owned tap. A device subset retains the controller tap.', 'mask fleet untap team --dry-run'),
    'fleet.remove': ('Withdraw a fleet-owned contribution and preserve independent local selections.', 'mask fleet remove TAP/SKILL --all-devices --scope user --dry-run'),
    'fleet.sync': ('Deliver the latest approved desired state to enrolled devices, or pull it on this device.', 'mask fleet sync --all\nmask fleet sync --local'),
    'fleet.operation.show': ('Show signed rollout results from the recorded operation.', 'mask fleet operation show OPERATION_ID'),
    'fleet.operation.wait': ('Poll for signed receipts for a bounded time without dispatching new effects.', 'mask fleet operation wait OPERATION_ID --timeout 30'),
    'fleet.operation.cancel': ('Withdraw future delivery of an approved rollout and preserve applied effects.', 'mask fleet operation cancel OPERATION_ID --dry-run'),
    'fleet.operation.rollback': ('Approve a new desired revision using a prior operation’s exact profiles.', 'mask fleet operation rollback OPERATION_ID --dry-run'),
    'fleet.runner.enable': ('Review opt-in convergence in the current user’s native scheduler.', 'mask fleet runner enable --dry-run'),
    'fleet.runner.disable': ('Review removal of the exact owned scheduler entry.', 'mask fleet runner disable --dry-run'),
    'fleet.runner.status': ('Inspect the owned local schedule and next polling time.', None),
    'fleet.runner.tick': ('Run one scheduled convergence check when the reviewed runner is enabled.', None),
    'fleet.device.enroll': ('Review a signed device binding over pinned SSH or within the current MASK home.', 'mask fleet device enroll laptop --ssh-config-alias laptop --binding FILE --dry-run\nmask fleet device enroll this-mac --local --dry-run'),
    'fleet.device.trust-signer': ('Review an auxiliary signing key for the existing device grant.', None),
    'fleet.device.revoke-signer': ('Revoke this device’s auxiliary signing key.', None),
    'fleet.control.show': ('Show the local desired repository and reviewed history signer.', None),
    'fleet.control.trust-signer': ('Review an auxiliary signing key for an exact desired history prefix.', None),
    'fleet.control.revoke-signer': ('Freeze auxiliary history admission at a reviewed operation.', None),
    'fleet.device.show': ('Show one enrolled device or revocation.', None),
    'fleet.device.list': ('List enrolled devices and revocations without connecting.', None),
    'fleet.device.revoke': ('Revoke the named controller-side binding.', None),
    'fleet.ping': ('Verify enrolled peers over the fixed signed SSH transport.', 'mask fleet ping --all'),
    'fleet.capability': ('Show current signed capabilities for enrolled devices.', 'mask fleet capability --device laptop'),
    'fleet.device.init': ('Bind a stable device identity to a distinct local OpenSSH signing key.', None),
    'fleet.device.authorize': ('Review a local policy granting a controller access to registered scopes and approved sources.', 'mask fleet device authorize --policy FILE --dry-run --json'),
    'fleet.device.revoke-controller': ('Withdraw the local device grant for the enrolled controller.', None),
    'fleet.device.descriptor': ('Show the public device and authority descriptor for enrollment.', None),
    'report': ('Render a saved local update-impact receipt in text, JSON or offline HTML.', 'mask report RECEIPT.json --format html'),
    'update.report': ('Explain the guarded upgrade candidate from cached taps without fetching or applying it.', 'mask update report --all --json'),
    'diff': ('Compare raw files at two full cached or locked commit IDs. Text patches are opt-in and bounded.', 'mask diff TAP/ID --from OLD_COMMIT --to NEW_COMMIT'),
    'user.export': ('Export portable personal selections and exact locks to a new directory.', 'mask user export --output /path/to/profile'),
    'user.import': ('Merge and deploy a portable profile using exact locks. --replace replaces the local contribution.', 'mask user import /path/to/profile --apply'),
    'profile.subscribe': ('Approve and deploy a frozen local profile revision in personal scope. Repeat with the same name to update it explicitly.', 'mask profile subscribe /path/to/personal --user'),
    'profile.unsubscribe': ('Remove one frozen profile contribution from personal scope.', 'mask profile unsubscribe personal --user'),
    'profile.inspect': ('Inspect a portable declaration and exact lock without consulting local source approval.', 'mask profile inspect /path/to/profile'),
    'tap': ('Advanced tap commands: fetch, show, inspect, transport, repair-cache, migrate and publish. List taps, or approve NAME URL as a shared skill source. The current checkout does not affect taps. A tap keeps exact bytes unless --autocrlf opts in to core.autocrlf=true.', 'mask tap\nmask tap agentskills https://github.com/MikeMarcin/AgentSkills.git'),
    'untap': ('Remove an unused tap. Cached files remain until cleanup.', 'mask untap NAME'),
    'register': ('Register this checkout and prepare its declared skills, preserving locked versions. PATH selects another checkout. --user selects personal skills. --rebind reviews identity evidence for an existing canonical directory with the same inode and checks any known macOS volume UUID. It carries existing approvals and fleet bindings forward and ends without running setup. Preview with --dry-run --json, then use --approve-plan HASH.', 'mask register\nmask register /path/to/worktree\nmask register --rebind --dry-run --json\nmask register --user --rebind --dry-run --json'),
    'unregister': ('Stop managing this checkout and remove unchanged managed deployment. Preserve its declaration and lock.', 'mask unregister\nmask unregister --user'),
    'install': ('Add skills to this checkout and complete their setup. --user selects personal skills. Review any scripts or replacements before consumer files change.', 'mask install implement-rfc\nmask install implement-rfc --user'),
    'uninstall': ('Remove selected skills from this checkout and its managed deployment. Shared cached versions remain until cleanup.', 'mask uninstall implement-rfc\nmask uninstall implement-rfc --user'),
    'list': ('List selected skills and versions in this checkout. --user selects personal skills; --all lists every registered checkout and personal skills.', 'mask list\nmask list --all'),
    'upgrade': ('Upgrade this checkout, including installed bundle definitions, and make its skills ready. --user selects personal skills; --all upgrades every registered checkout plus personal skills. With --all, checkouts of one repository (linked worktrees, or clones with the same origin URL) are upgraded once: a canonical checkout (this checkout if it is one, else the one on the default branch) resolves, and the others adopt its exact controls; with --commit they receive its commit by fast-forward or cherry-pick, a detached HEAD included. A checkout with modified or diverged controls is upgraded on its own and left uncommitted. --independent upgrades and commits every checkout separately. IDs select package versions only, keeping bundle definitions frozen. --commit records the final changed .mask.json and .mask.lock.json after readiness, including existing changes, with normal Git hooks and signing. Unrelated staging is preserved; personal controls are never committed; nothing is pushed. A commit failure preserves applied upgrades. Preview with --dry-run before approving setup.', 'mask upgrade\nmask upgrade --commit\nmask upgrade --commit --dry-run\nmask upgrade --user\nmask upgrade --all --commit --dry-run\nmask upgrade --all --commit\nmask upgrade --all --independent'),
    'repair': ('Restore this checkout to its declared, pinned state, including required setup. Interrupted setup is reviewed first at its recorded location, even in another checkout. --user selects personal skills; --all restores every registered installation.', 'mask repair\nmask repair --all'),
    'recover': ('Inspect an interrupted operation. Bare recover changes nothing. Advanced modes complete validated effects or roll back journaled changes without rerunning package scripts; repair offers guided recovery.', 'mask recover\nmask repair\nmask recover --complete --dry-run\nmask recover --rollback --dry-run'),
    'pin': ('Hold SKILL at its installed version. --all holds every skill in this checkout; --user selects personal skills. Upgrade still completes readiness.', 'mask pin implement-rfc\nmask pin --all --user'),
    'unpin': ('Release a version hold without upgrading immediately. --all releases every skill in this checkout; --user selects personal skills.', 'mask unpin implement-rfc\nmask unpin --all --user'),
    'status': ('Inspect readiness in this checkout without changing files. --user selects personal skills; --all checks every registered installation. --check exits nonzero for problems.', 'mask status\nmask status --all --check'),
    'search': ('Search the fetched catalogs of your shared taps by skill name or description. No query lists all available skills.', 'mask search review'),
    'info': ('Inspect one available skill, its source and declared workflow. This reads the shared tap catalog.', 'mask info implement-rfc\nmask info implement-rfc --content'),
    'bundle.list': ('List flat bundles in fetched approved taps. Unfetched catalogs are reported; browsing never fetches.', 'mask bundle list\nmask bundle list --source agentskills'),
    'bundle.show': ('Show one fetched bundle definition, its exact source revision and digest.', 'mask bundle show agentskills/spec-toolkit'),
    'bundle.install': ('Expand a bundle and complete required setup. Existing manual targets, exact locks and other contributions remain. --replace explicitly refreshes only this named local bundle contribution, with exclusive removals shown.', 'mask bundle install agentskills/spec-toolkit --dry-run\nmask bundle install agentskills/spec-toolkit --approve-plan HASH'),
    'bundle.uninstall': ('Remove only the named frozen local contribution, without fetching a source definition. Preserve manual, overlapping, held and locally modified skills and their exact locks; unchanged exclusive members are removed. An absent contribution is a no-op.', 'mask bundle uninstall agentskills/spec-toolkit --dry-run\nmask bundle uninstall agentskills/spec-toolkit --approve-plan HASH'),
    'bundle.upgrade': ('Review the latest definition and newer unheld member versions together. Preserve manual/overlapping membership, exact selectors, holds and local edits; incompatible constraints refuse before changes. Live execution fetches approved member taps; previews and approved plans use cached revisions.', 'mask bundle upgrade agentskills/spec-toolkit --dry-run\nmask bundle upgrade agentskills/spec-toolkit --approve-plan HASH'),
    'cleanup': ('Preview and delete verified unused MASK storage and disposable backups. Referenced content, active locks, recovery data and unknown files are preserved.', 'mask cleanup --dry-run\nmask cleanup --approve-plan HASH'),
    'integration.run': ('Run approved readiness. Worktree setup is synchronous and offline, including when Git hooks are disabled.', 'mask integration run --event worktree-setup --offline --json'),
}


def definitions(engine):
    commands = dict(COMMANDS)
    for name in KEEP:
        mutates, network, arguments = engine[name]
        commands[name] = (mutates, network, [(key, shape) for key, shape in arguments if key != 'apply'])
    for public, internal in RENAMES.items():
        if public not in commands:
            commands[public] = engine[internal] if public != 'tap.migrate' else (True, False, [])
    return commands


def guarded(command, engine):
    if command in ('fleet.control.configure', 'fleet.control.trust-signer', 'fleet.control.revoke-signer',
                   'fleet.controller.join', 'fleet.device.trust-signer', 'fleet.device.revoke-signer',
                   'fleet.install', 'fleet.update', 'fleet.upgrade', 'fleet.remove',
                   'fleet.tap', 'fleet.untap',
                   'fleet.operation.cancel', 'fleet.operation.rollback',
                   'fleet.runner.enable', 'fleet.runner.disable'):
        return True
    return command in ('fleet.device.enroll', 'fleet.device.revoke', 'fleet.device.authorize', 'fleet.device.revoke-controller', 'user.export', 'user.import', 'profile.subscribe', 'profile.unsubscribe', 'register', 'repair', 'pin', 'unpin', 'cleanup', 'unregister', 'tap', 'update', 'bundle.install', 'bundle.uninstall', 'bundle.upgrade') or RENAMES.get(command, command) in engine.GUARDED


def parser(engine, common, parser_type, add_argument, help_entries):
    import mask
    root = parser_type(prog='mask', add_help=False, allow_abbrev=False)
    for name, shape in common:
        add_argument(root, name, shape)
    sub = root.add_subparsers(dest='group', parser_class=parser_type)
    groups, leaves = {(): sub}, {}
    for command, (mutates, _, arguments) in definitions(engine).items():
        parts = command.split('.')
        # A bare tap/update command coexists with normalized advanced aliases.
        if parts[0] in ('tap', 'update'):
            parts = [command]
        for depth in range(1, len(parts)):
            prefix = tuple(parts[:depth])
            if prefix not in groups:
                group = groups[prefix[:-1]].add_parser(prefix[-1], add_help=False, allow_abbrev=False)
                group.set_defaults(command_prefix=prefix)
                for option, shape in common:
                    add_argument(group, option, shape)
                groups[prefix] = group.add_subparsers(dest=f'subcommand_{depth}', parser_class=parser_type)
        parent, name = groups[tuple(parts[:-1])], parts[-1]
        description, examples = HELP.get(command, help_entries.get(RENAMES.get(command, command), (None, None)))
        for old, new in (('mask source dev-link', 'mask skill dev-link'), ('mask source ', 'mask tap '), ('source fetch', 'tap fetch'), ('mask project register', 'mask register'), ('mask user register', 'mask register --user')):
            description = description.replace(old, new) if description else description
            examples = examples.replace(old, new) if examples else examples
        leaf = parent.add_parser(name, add_help=False, allow_abbrev=False, description=description,
                                epilog='Examples:\n  ' + examples.replace('\n', '\n  ') if examples else None,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
        for name, shape in common + arguments:
            add_argument(leaf, name, shape)
        if command.startswith('fleet.'):
            fleet_help = {
                'name': 'Local fleet name',
                'all': 'Select every active enrolled device',
                'operation': 'Fleet operation ID from a previous result',
                'scope': 'Use user for personal skills, or select a mapped project alias',
                'input': 'Skill name or GitHub skill URL' if command == 'fleet.install' else 'Fleet-selected skill as SOURCE/ID',
                'into': 'Approved curated tap for copy mode',
                'after': 'Pin a primary operation ID, head, empty, or the primary controller’s observed anchor',
                'through': 'Pin the last trusted operation ID, empty, or the admission anchor',
            }
            if command == 'fleet.device.enroll':
                fleet_help['local'] = 'Enroll the device identity in this MASK state directory'
            if command == 'fleet.control.show':
                fleet_help['history'] = 'Fetch and authenticate the configured desired Git history'
            if command == 'fleet.operation.wait':
                fleet_help['timeout'] = 'Maximum time to poll for receipts in seconds, from 1 to 180'
            for action in leaf._actions:
                action.help = fleet_help.get(action.dest, action.help)
        if command == 'update.report':
            next(action for action in leaf._actions if action.dest == 'independent').help = 'Report independent checkout upgrades when using --all'
        if command == 'upgrade':
            next(action for action in leaf._actions if action.dest == 'commit').help = 'Commit changed project controls after readiness, including existing MASK changes'
            next(action for action in leaf._actions if action.dest == 'independent').help = 'With --all, upgrade every checkout separately instead of once per repository'
        if command in ('pin', 'unpin'):
            next(action for action in leaf._actions if action.dest == 'all').help = 'Select every skill in the chosen checkout or personal scope'
        if dry_run_supported(command, mutates):
            add_argument(leaf, 'dry-run', 'flag')
            if command.startswith('fleet.'):
                leaf._actions[-1].help = 'Preview the reviewed fleet effects without applying them'
        if guarded(command, mask):
            add_argument(leaf, 'approve-plan', 'value')
        leaf.set_defaults(command=command)
        leaves[command] = leaf
    return root, leaves


def dry_run_supported(command, mutates):
    return mutates and command not in ('fleet.sync', 'fleet.operation.wait', 'fleet.runner.tick')


def normalize(argv):
    words = list(argv)
    for index, word in enumerate(words):
        if word == '--':
            break
        if word == 'update' and index + 1 < len(words) and words[index + 1] == 'report':
            words[index:index + 2] = ['update.report']
            break
        if word == 'update.report':
            c.fail('invocation.invalid', 'Use mask update report.', 2)
        if word.startswith('tap.'):
            c.fail('invocation.invalid', 'Use mask tap SUBCOMMAND.', 2)
        if word == 'tap' and index + 1 < len(words) and words[index + 1] in ('fetch', 'show', 'inspect', 'repair-cache', 'publish', 'transport', 'migrate'):
            words[index:index + 2] = ['tap.' + words[index + 1]]
            break
    return words


def validate(args):
    if args.command == 'fleet.device.enroll':
        options = [hasattr(args, name) for name in ('ssh_config_alias', 'binding', 'ssh_config')]
        if (any(options) if getattr(args, 'local', False) else not all(options[:2])):
            c.fail('invocation.invalid', 'Use --local, or use --ssh-config-alias and --binding for SSH.', 2)
    if args.command == 'rpc' and (not getattr(args, 'stdio', False) or getattr(args, 'json', False)):
        c.fail('invocation.invalid', 'Use mask rpc --stdio with binary framed input and output.', 2)
    if args.command == 'upgrade' and getattr(args, 'commit', False) and getattr(args, 'user', False):
        c.fail('invocation.invalid', '--commit requires a project scope; personal controls are never committed.', 2)
    if args.command in ('upgrade', 'update.report') and getattr(args, 'independent', False) and not getattr(args, 'all', False):
        c.fail('invocation.invalid', '--independent applies only to --all; a single checkout is always upgraded on its own.', 2)
    if args.command == 'recover' and not any(getattr(args, mode, False) for mode in ('inspect', 'complete', 'rollback')):
        args.inspect = True
    scope = [name for name in ('project', 'user', 'all') if getattr(args, name, False)]
    if args.command in ('pin', 'unpin'):
        scope = [name for name in scope if name != 'all']
        if bool(getattr(args, 'id', None)) == bool(getattr(args, 'all', False)):
            c.fail('invocation.invalid', 'Choose SKILL or --all (all skills in this checkout, or --user).', 2)
    if len(scope) > 1 or getattr(args, 'path', None) and args.command in ('register', 'unregister') and scope:
        c.fail('invocation.invalid', 'Choose one target: this checkout, --project PATH, --user, or --all.', 2)
    if args.command == 'tap' and bool(getattr(args, 'name', None)) != bool(getattr(args, 'url', None)):
        c.fail('invocation.invalid', 'Use mask tap to list sources, or mask tap NAME URL to add one.', 2)
    if args.command in ('register', 'unregister') and getattr(args, 'path', None):
        args.project = args.path
        del args.path
    if hasattr(args, 'approve_plan'):
        if not isinstance(args.approve_plan, str) or not args.approve_plan.startswith('sha256:') or len(args.approve_plan) != 71:
            c.fail('invocation.invalid', '--approve-plan requires the full SHA-256 hash from a preview.', 2)
        args.expect_plan_hash = args.approve_plan
    args.public_command = args.command


def auto_refresh(args, output, home):
    """Keep catalogs current. Only an explicit update may advance this program."""
    import mask_update
    if args.command not in ('install', 'upgrade') or output['dry_run'] or any(getattr(args, key, False) for key in ('no_update', 'offline', 'expect_plan_hash')):
        return
    last = c.read_json(home / 'refresh.json', default={}).get('completed_at', 0)
    if isinstance(last, (int, float)) and 0 <= time.time() - last < 86400:
        return
    if c.kind(home / 'config.json') == 'missing':
        return
    with c.writer_lock(home):
        if c.kind(home / 'pending.json') != 'missing':
            c.fail('recovery.required', 'Recover pending changes before refreshing taps.', 8)
        refresh = dict(data={}, dry_run=False)
        try:
            mask_update.fetch_all(args, refresh, home)
        except c.MaskError as error:
            if not any(row.get('ok') is False for row in refresh['data'].get('fetches', {}).values()):
                raise
            # A failed unrelated source should not block the selected task.
            refresh['data']['error'] = error.as_dict()
            output['warnings'].append(dict(code='update.incomplete', message='Catalog refresh was incomplete; continuing with the selected task.'))
        else:
            args.catalog_refreshed = True
            c.atomic_text(home / 'refresh.json', c.text_json(dict(completed_at=time.time())), c.read_text(home / 'refresh.json', missing=True))
        finally:
            output['data']['refresh'] = refresh['data']


def dispatch(args, output, leaves):
    import mask
    import mask_lifecycle
    import mask_store
    validate(args)
    public = args.command
    home = mask.machine_home(args)
    if public.startswith('fleet.'):
        import mask_fleet
        return mask_fleet.dispatch(args, output, home)
    if public in ('install', 'upgrade'):
        state = c.state(c.read_json(home / 'state.json', 'state', default=c.empty_state()))
        if public == 'upgrade':
            mask.selected_roots(args, state)
        else:
            import mask_task
            mask_task.consumer(args, state, home, creating=True)
    refresh = None
    mutates = definitions(mask.COMMANDS)[public][0] and not output['dry_run']
    if public == 'tap' and not getattr(args, 'name', None):
        mutates = False
    if public == 'integration.run' and getattr(args, 'check', False):
        mutates = False
    if public == 'recover' and getattr(args, 'inspect', False):
        mutates = False
    if public == 'launch':
        mutates = False  # The readiness phase owns this lock; the host must not hold it.
    if public == 'integration.run':
        args.event = getattr(args, 'event', 'startup')
        if args.event == 'manual':
            c.fail('invocation.invalid', 'Use register or repair for a manual readiness task.', 2)
    # This lock spans resolution and preparation as well as activation. Cleanup
    # cannot remove content acquired by an operation that has not registered it yet.
    with (c.writer_lock(home, name='lifecycle.lock') if mutates else nullcontext()), \
            (mask_store.observational() if not mutates or public == 'cleanup' else nullcontext()):
        try:
            auto_refresh(args, output, home)
            refresh = output['data'].get('refresh')
            if public in ('pin', 'unpin'):
                import mask_pin
                return mask_pin.dispatch(args, output, home)
            if public in ('register', 'repair'):
                if public == 'register' and getattr(args, 'rebind', False):
                    import mask_identity
                    return mask_identity.rebind(args, output, home)
                if public == 'repair':
                    import mask_repair
                    if mask_repair.resume_pending(args, output, home):
                        return
                return mask_lifecycle.restore(args, output, home, registering=public == 'register')
            if public == 'cleanup':
                import mask_cleanup
                return mask_cleanup.dispatch(args, output, home)
            if public == 'capabilities':
                return capabilities(output, leaves, mask)
            if public in ('update.report', 'diff', 'report'):
                import mask_report
                return mask_report.inspect_exact(args, output, home)
            if public in ('user.export', 'user.import') or public.startswith('profile.'):
                import mask_profiles
                return mask_profiles.dispatch(args, output, home)
            if public.startswith('bundle.'):
                import mask_bundles
                return mask_bundles.dispatch(args, output, home)
            if public == 'list' and getattr(args, 'all', False):
                args.command = 'inventory'
            elif public == 'tap':
                args.command = 'tap.add' if getattr(args, 'name', None) else 'source.list'
            elif public == 'unregister':
                args.command = 'user.unregister' if getattr(args, 'user', False) else 'project.unregister'
            else:
                args.command = RENAMES.get(public, public)
            if public == 'integration.run' and args.event == 'worktree-setup':
                import mask_integration
                return mask_integration.prepare_worktree(args, output, home, lambda: mask.dispatch(args, output, leaves))
            if public == 'upgrade':
                ids = getattr(args, 'ids', [])
                if ids:
                    state = c.state(c.read_json(home / 'state.json', 'state', default=c.empty_state()))
                    roots = mask.selected_roots(args, state)
                    declared = {row['source'] + '/' + row['id'] for root in roots for row in
                                c.selection_manifest(c.read_json(c.declaration_path(root, c.consumer_scope(state, root), home), 'manifest'))['skills']}
                    chosen = []
                    for name in ids:
                        matches = [key for key in declared if key == name or '/' not in name and key.split('/', 1)[1] == name]
                        if len(matches) != 1:
                            c.fail('skill.ambiguous' if matches else 'skill.unknown', 'Select a unique declared skill; qualify it as TAP/ID.', 4, skill=name, choices=matches)
                        chosen.extend(matches)
                    args.skill = chosen
            if public == 'tap.migrate':
                args.migrate = True
            if public.endswith(('.set-targets', '.set-agents')):
                args.apply = True
            mask.validate_arguments(args)
            mask.dispatch(args, output, leaves)
            if public == 'info':
                import mask_packages
                import mask_workflow
                import mask_sources
                data = output['data']
                config = mask.machine_config(home)
                entry = mask_sources.selected(config, data['source'])
                payload = mask_packages.validate(mask_sources.cached(home, data['source'], entry), data['commit'], data['path'], data['id'])
                view = mask_workflow.PackageView(payload=payload)
                data['workflow'] = {}
                for scope in ('project', 'user'):
                    descriptor = mask_workflow.descriptor(view, data['id'], scope)
                    if descriptor:
                        data['workflow'][scope] = dict(inputs=descriptor['inputs'], roles=list(descriptor['roles'].values()), setup=descriptor['setup'])
            if public == 'search' and getattr(args, 'query', None):
                query = args.query.casefold()
                output['data']['skills'] = [row for row in output['data']['skills'] if query in (row['coordinate'] + ' ' + row.get('description', '')).casefold()]
            if public == 'update' and not output['dry_run']:
                c.atomic_text(home / 'refresh.json', c.text_json(dict(completed_at=time.time())), c.read_text(home / 'refresh.json', missing=True))
        finally:
            if public in ('register', 'repair', 'pin', 'unpin'):
                import mask_pinned
                mask_pinned.merge_preparation(output, completed=sys.exc_info()[0] is None)
            args.command = public
            output['command'] = public
            if refresh:
                output['data']['refresh'] = refresh
            scopes = output['data'].get('workflow_readiness') or output['data'].get('consumers') or []
            output['data']['scopes'] = [dict(root=row['root'], scope=row['scope']) for row in scopes]
            if not scopes and output['data'].get('root'):
                output['data']['scopes'] = [dict(root=output['data']['root'], scope=output['data'].get('scope', 'user' if getattr(args, 'user', False) else 'project'))]


def capabilities(output, leaves, mask):
    import mask_fleet
    import mask_fleet_artifacts
    import mask_rpc
    descriptors = []
    for name, (mutates, network, _) in definitions(mask.COMMANDS).items():
        arguments = [dict(name=a.dest, flags=a.option_strings, required=a.required,
                          repeatable=isinstance(a, argparse._AppendAction) or a.nargs in ('+', '*'), nargs=a.nargs,
                          type='integer' if a.type is int else 'boolean' if isinstance(a, argparse._StoreTrueAction) else 'string')
                     for a in leaves[name]._actions]
        descriptors.append(dict(name=name, implemented=True, arguments=arguments, effect='bounded_rpc' if name == 'rpc' else 'managed_mutation' if mutates else 'observational',
                                network=network, dry_run=dry_run_supported(name, mutates), plan_guard=guarded(name, mask)))
    output['data'] = dict(commands=descriptors, schemas=dict(result=2, project=2, user=2, lock=1, machine=3, state=3, pending=3),
                         readable_versions=dict(project=[2], user=[2], lock=[1], machine=[3], state=[1,2,3], pending=[1,2,3]),
                         scopes=['project', 'user'], default_scope='current_checkout', aggregate_scope='all_registered',
                         deployment_model='taps', line_endings=dict(default='exact', values=['exact', 'autocrlf'], opt_in='tap --autocrlf'), pinned_deployment=True, per_binding_targeting=True, targets=mask.ADAPTERS,
                         bundles=dict(flat=True, source_index=1, contributions='explicit_local', upgrade='definition_and_unheld_versions', ordinary_upgrade='installed_receipts', uninstall='named_local_contribution', recursive=False),
                         fleet=dict(protocol=mask_fleet.PROTOCOL, actions=list(mask_fleet.SUPPORTED_ACTIONS), max_frame=mask_rpc.MAX_FRAME,
                                    max_transfer=mask_fleet_artifacts.MAX_TRANSFER, signing='openssh-sshsig-ed25519',
                                    tap_management=1, project_inventory=1),
                         adapter_contracts=mask.adapters.capabilities(), python_minimum='3.11', program_root=str(mask.PROGRAM_ROOT),
                         workflow=dict(readiness='workflow_readiness_v1', requirement_profiles='workflow_requirement_profiles_v1',
                                       profile_selection='status --check --workflow-profile SKILL=PROFILE', scope_contracts=['project','user'],
                                       worktree_setup=dict(event='worktree-setup', offline=True, reusable_roles=True, reusable_setup=True),
                                       profile_agent_selection='--workflow-agent',
                                       setup_request_scope=True, native_roles=True, staged_setup=True, repair_with_backups=True,
                                       setup_entrypoints=['register','install','repair','upgrade','bundle.install','bundle.upgrade','bundle.uninstall'], paths=mask.workflow.paths(),
                                       retired_paths=True, compatible_locks=True, entrypoints=['register','install','uninstall','repair','upgrade','status','launch','bundle.install','bundle.upgrade','bundle.uninstall'], host_load='not_verified'))


def subcommands(commands, prefix):
    width = len(prefix)
    return list(dict.fromkeys(parts[width] for command in commands
                             if len(parts := command.split('.')) > width and tuple(parts[:width]) == prefix))


def help_text(parser, leaves, argv, mask):
    words = [word for word in argv if not word.startswith('-')]
    commands = definitions(mask.COMMANDS)
    for width in range(len(words), 0, -1):
        key = '.'.join(words[:width])
        if key in leaves:
            return leaves[key].format_help().replace('mask tap.', 'mask tap ').replace('mask update.', 'mask update ')
        members = subcommands(commands, tuple(words[:width]))
        if members:
            return '\n'.join(['Commands:'] + ['  mask ' + ' '.join([*words[:width], name]) for name in members]) + '\n'
    return f'''MASK {mask.VERSION} — manage agent skills

Shared resources (independent of your checkout):
  tap / untap             List, add or remove shared skill sources
  update                  Refresh MASK and your tap catalogs
  cleanup                 Delete verified unused storage and backups

Catalog browsing (your shared taps):
  search [QUERY]          Find available skills
  info SKILL              Inspect an available skill and its workflow
  bundle list / show      Inspect flat named bundles in fetched taps
  bundle install         Add a frozen local bundle contribution
  bundle upgrade         Explicitly adopt changed bundle membership
  bundle uninstall       Remove that contribution; preserve other selections

This checkout:
  register [PATH]         Start managing a checkout and make it ready
  unregister [PATH]       Stop managing a checkout; keep its declarations
  install SKILL ...       Add skills and complete their setup
  uninstall SKILL ...     Remove skills from this checkout
  list                    Show selected skills and versions
  pin / unpin SKILL       Hold or release an installed version
                          --all selects every skill in this checkout (or --user)
  upgrade [SKILL ...]     Upgrade this checkout and make it ready
  repair                  Recover interrupted setup, or restore pinned readiness
  status                  Explain readiness and problems (also bare mask)

Fleet transport:
  fleet device / controller  Review enrolled devices and local signing identities
  fleet ping --all           Probe active enrolled devices

Interrupted setup: repair first reviews recovery at its recorded location.

Targets:
  --user                  Personal skills instead of this checkout
  --all                   Every registered checkout plus personal skills
                          Available on upgrade, repair, status and list

Review:
  --dry-run               Preview without fetching, writing or running setup
  --approve-plan HASH     Apply the exact reviewed task without prompting
  --json                  Structured output; never prompts

Run 'mask COMMAND --help' for details. Advanced groups: config, skill, project,
user, integration, selection-policy, compatibility, self.
Advanced recovery: recover (inspect), recover --complete, recover --rollback.
'''
