# Local secret scanning

This repository offers an opt-in local secret check. It uses the shared
`secret-scan` skill, which MASK installs with the other skills. With Python 3.11+,
run `mask register` in a new checkout, then:

```sh
python3 -B .agents/skills/secret-scan/scripts/secret_scan.py setup
python3 -B .agents/skills/secret-scan/scripts/secret_scan.py install-hook
```

`setup` downloads the pinned scanner once per user. The commit hook scans what is
staged. To scan everything tracked and all history:

```sh
python3 -B .agents/skills/secret-scan/scripts/secret_scan.py all
```

Status **0** is clean, **1** means findings and **2** means the scan is incomplete,
which is never a pass. The skill's guide explains how to handle a finding.

The [project config](../../.mask/skill-config/secret-scan/config.toml) holds one
exception. It allows the literal fake URI passwords `secret`, `token` and
`TOPSECRET` in the three test files that check rejection of credential-bearing
URLs. Every other password, rule and file keeps detection.

No GitHub workflow, standard test or MASK command runs this check.
