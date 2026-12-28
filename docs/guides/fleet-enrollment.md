# Enroll a device for MASK fleet transport

The controller can verify the identity, authorization and current capabilities of
a device over SSH. The device can reconcile a registered scope against its exact
local lock and sign the outcome. A separately granted rollout scope can also
accept approved fleet contributions. See the [rollout guide](fleet-rollouts.md).

## Prepare identities and a device grant

Use installed MASK and Python on both machines, a working direct OpenSSH login
to the device, and compatible OpenSSH `ssh-keygen`. Use a distinct local ED25519
signing key for each role. OpenSSH must be able to read that key noninteractively.
Keep each private signing key with its role. The existing SSH login identity is
separate.

On the controller, initialize its identity. On the device, initialize the device
identity and register the project or personal scope with the ordinary MASK CLI.

```sh
# Controller
mask fleet controller init operator --signing-key /absolute/controller-key
mask fleet controller show --json

# Device
mask fleet device init laptop --signing-key /absolute/device-key
mask fleet device authorize --policy device-policy.json --dry-run --json
mask fleet device authorize --policy device-policy.json --approve-plan HASH
mask fleet device descriptor --json
```

Create the policy file locally on the device. It is an object with
`schema_version` set to `1`, `controller` set to the verified controller
`data.identity` object, and positive integers `epoch` and `minimum_sequence`.
Start a new grant at epoch and sequence 1. Use a strictly higher epoch to change
or restore a grant. Set `actions` to a list of allowed RPC actions. A controller
that enrolls and probes over SSH needs `capabilities`.

Set `scopes` to an object keyed by your chosen aliases. Each scope has `scope`
(`user` or `project`), `root` (an already registered absolute local path), and
`sources`. Each source is keyed by the approved tap name and has `repository`
(the exact canonical credential-free repository identity) and `forward`
(`true` only if the device may receive private package bytes from that source).
Use an empty object for scopes or sources when granting only capabilities or
when there are no applicable sources. The device binds the registered physical
identity locally. Add `"rollout": true` to a scope to permit the controller to
change its fleet-owned profile. That grant also needs `inspect`, `prepare`,
`apply`, and `receipt` in `actions`. Use one rollout alias per physical scope.
The descriptor omits the physical consumer paths and key files.

For `fleet upgrade`, grant the actions `upgrade-inspect` and
`upgrade-apply`, and add `"upgrade": true` to each allowed scope. Give an
eligible project scope `"commit": true` to allow a canonical controls commit
or its propagation. Use one upgrade alias per physical scope. Updating a
fleet-owned contribution also requires the rollout grant. The existing source,
scope and upgrade grants trust the controller to review that source’s exact
declared setup scripts and native-role repairs. No new per-device fingerprint
approval is needed: approve the disclosed task with the controller’s
`fleet upgrade --approve-plan HASH`. Only already granted sources qualify; a
successful SSH login or a tap catalog entry alone grants no setup authority.

For `fleet update`, grant `program-inspect` and `program-update` and set the
top-level `program_origin` to the canonical repository identity of the device’s
MASK checkout. The controller must use the same program origin. A program
grant can use an empty `scopes` object. Change the epoch and review the device
policy and controller binding again when adding maintenance grants.

### Delegate tap management

Add `tap-inspect` and `tap-apply` to `actions` alongside `capabilities`. Add a
top-level `tap_management` object such as this one.

```json
{
  "repositories": ["ssh://git@git.example.com/owner/skills.git"],
  "namespaces": ["https://github.com/your-org"],
  "scopes": ["personal"]
}
```

Supply at least one exact canonical network repository or forge namespace.
Namespace grants use HTTPS identities on GitHub, GitLab, Bitbucket or
Codeberg and match complete, case-sensitive path components. A namespace can
include nested groups. It covers repositories beneath that path, so grant
only a namespace you trust to supply skills. Omit either repository list if
unused. An empty `scopes` list delegates catalog management alone.

Name existing scope aliases to make fleet-owned taps from this grant
available to their existing rollout and upgrade permissions. Package bytes
are acquired using that device’s own Git transport and credentials. A
delegated source never enables forwarding. An explicit static grant for the
same alias takes precedence.

Review the policy on the device and its binding on the controller once.
Subsequent tap operations within that policy use the existing enrollment.

## Review the SSH binding

Create the controller's binding file from the device's verified
`fleet device descriptor --json` output. The file contains:

- `schema_version` set to `1`, and `device` and `authority` copied from `data`.
- `host_key` set to the independently verified server public key in
  `ssh-ed25519 BASE64` form, without the comment.
- `launcher` with `python` (the device's absolute native Python executable),
  `program` (the device's absolute installed `mask.py`), and `home` (the device's
  absolute `MASK_HOME`). Use native paths. Spaces and Unicode are supported.

Use a direct OpenSSH config alias. The optional `--ssh-config PATH` selects
a specific local alias configuration. MASK pins the resolved host, login, port
and host key for the reviewed binding. The preview contacts that endpoint and
authenticates its signed descriptor. Review the shown fingerprints and policy
before applying the hash.

```sh
mask fleet device enroll laptop --ssh-config-alias laptop --binding laptop.json --dry-run --json
mask fleet device enroll laptop --ssh-config-alias laptop --binding laptop.json --approve-plan HASH
mask fleet device list
mask fleet device show laptop
mask fleet ping --all
mask fleet capability --device laptop
```

The transport uses existing noninteractive OpenSSH public-key authentication.
MASK copies only authentication references from the alias into the invocation.
Each connection uses an isolated known-host pin, disables forwarding and opens
a fresh connection. Endpoint or key changes require explicit review. Probes can
run in parallel with `--parallel 1` through `--parallel 16` (default 4), and
`--timeout` bounds each SSH invocation in seconds.

On the controller, preview and approve `mask fleet device revoke laptop` to
withdraw its binding. On the device, preview and approve
`mask fleet device revoke-controller` to withdraw that controller's grant at the
device itself. Re-enrolling a revoked identity requires a newer device grant.

## Share the controller with a second machine

Run compatible MASK code on both controllers and on the devices that will
accept the new signer. Each controller keeps its own private signing key. The
original controller identity, device grants and fleet-owned contributions
continue to use the same controller ID.

1. On the original controller, read `mask fleet controller show --json`. Save
   just its `data.identity` object to a public JSON file and verify its name, ID
   and key fingerprint before using it on the second controller.
2. On the second controller, generate its own local Ed25519 signing key. Preview
   and approve joining the original identity with that key.

   ```sh
   mask fleet controller join --primary primary.json --signing-key /absolute/local-key --dry-run --json
   mask fleet controller join --primary primary.json --signing-key /absolute/local-key --approve-plan HASH
   ```

   `fleet controller show` lists the original identity and the second
   controller's actual signing fingerprint. Compare that fingerprint with the
   OpenSSH public key file before transferring the public file to devices.
3. On each participating device, preview and approve auxiliary signer access.

   ```sh
   mask fleet device trust-signer --signer-key second.pub --dry-run --json
   mask fleet device trust-signer --signer-key second.pub --approve-plan HASH
   ```

   The preview shows the existing primary identity and device authority. This
   grants the second key the same actions, scopes, source limits and epoch.
   Device opt-in is local. Review a separate `fleet device revoke-signer`
   command on that device to withdraw second-key access while retaining the
   original controller grant. The device records that revocation in its
   auxiliary signer slot.
4. On the second controller, enroll the devices with the same fleet names and
   device identities. Use its own direct SSH config aliases, verified host
   keys and existing login credentials. For each binding file, use the
   device descriptor's `data.device` and `data.authority` objects. SSH bindings
   and transport endpoints are local to each controller.
5. For rollouts, configure the same Git control channel and
   [review desired-history signing trust](fleet-rollouts.md#share-the-signed-control-history) on each controller.

Use `fleet capability --device NAME` from both controllers to check the
signed device identity and grants.

### Enroll this controller as a local device

When the device identity and its authorized policy are in the current
`MASK_HOME`, enroll it for signed RPC without SSH.

```sh
mask fleet device enroll this-mac --local --dry-run --json
mask fleet device enroll this-mac --local --approve-plan HASH
mask fleet capability --device this-mac
```

The local device needs a distinct signing key, registered scopes and a
reviewed policy like any other device. A joined controller also needs its
device's auxiliary signer trust. `--local` selects the current MASK program and
home and uses the same framed RPC, signing and authorization checks as SSH.
Another controller
can enroll that device through pinned SSH using the same fleet name when its
existing SSH access permits.

## Effects and recovery

The device runs its ordinary planner against the authorized local scope.
`prepare` retrieves exact approved commits with the device's Git credentials
or accepts explicitly allowed, digest-checked files for its existing lock.
`apply` requires the prepared generation and matching local plan. It uses MASK's
usual writer lock and filesystem journal. Ordinary rollout `apply` does not run
package setup. Fleet upgrade’s exact candidate inspection can fetch granted
commits and retain verified content in the device’s cache/store outside discovery;
it does not change consumer files or run package scripts. Its preview reports
this preparation and discloses setup code/package fingerprints, consumer input
hashes, interpreter, generated roles and backup/replacement effects. Signed
`upgrade-apply` binds the reviewed task hash, which the device recomputes before
consumer writes. Setup then uses the ordinary frozen staging, validation and
recovery machinery. Native role replacements keep durable backups.

If delivery times out, query the device using the operation ID and signed intent
digest. A complete deployment can produce its durable signed receipt after
the connection is lost. A partially applied local journal reports recovery
required, and ordinary `mask recover` can inspect it. A receipt describes the
filesystem, effective agent bindings and package digests observed on the device.
Agent discovery and current session loading are separate observations.

A failed or interrupted setup can leave already committed locks and links in
place. It never becomes a verified upgrade receipt. Recover the ordinary journal
locally and inspect incomplete setup before reviewing a new fleet task. Retrying
the same accepted task never silently reruns package code; unresolved setup
reports `fleet.setup_outcome_unknown`. A lost final acknowledgement can reuse the
completed signed receipt without executing setup again.

See the [wire contract](../architecture/cli-contract.md#fleet-rpc) and the
[native verification record](../development/fleet-native-acceptance.md).
