# Cisco IOS/IOS-XE upgrade evidence review lab

A synthetic pre-upgrade capture and post-upgrade capture illustrate a change
window in which the target release was reached but service checks regressed.
Run locally from the repository root (no network connection or credentials):

```bash
python -m app.services.upgrade_review examples/cisco_upgrade/before.json examples/cisco_upgrade/after.json --expected-version 17.9.5
```

Expected summary: **6 MATCH, 4 BLOCK**, status `BLOCKED`, exit code 2. The
previously healthy Gi1/0/2 is down, an IPv4 route vanished, OSPF adjacency is no
longer FULL, and five-minute CPU is above the illustrative 80% threshold. The
version alone does not validate the change. Investigate or evaluate a separately
approved rollback plan; this module does not generate or run rollback commands.
The version numbers are illustrative, not recommendations for any device.

## Input evidence contract

Use local normalized JSON schema version 1, not raw command text or Terraform
state. Both files must explicitly declare `coverage` as
`complete_interfaces_ipv4_global_routes_bgp_ospf`; `device` and `platform`
(`cisco_ios` or `cisco_xe`) must match, and ISO-8601 `captured_at` must include
an offset and increase. Record `version` as a release identifier, and
`cpu_5min_percent` as 0–100 or null if unknown. Each interface row contains the
normalized `name`, `admin` (`up`/`down`), `oper` (`up`/`down`/null). Inventory
must be complete and nonempty. Use consistent full or abbreviated interface
names across captures. `ipv4_global_routes` holds unique canonical CIDRs for
the global IPv4 RIB only. `adjacencies` contains global BGP peers (canonical IPv4
`peer`, `protocol: bgp`, `state: established`/`not_established`/null,
`interface: null`) and global OSPF peers (`protocol: ospf`, IPv4 peer/router ID,
normalized `interface`, `state: full`/`not_full`/null). The operator must
normalize and verify source evidence independently; a failed collection must
not be declared complete. Empty route and neighbor lists are allowed only if
complete. Duplicate identities and invalid values are rejected. Real snapshots
are operationally sensitive: do not commit them.

Collect and normalize allowed read-only evidence separately (e.g. interface
status, global IPv4 RIB, BGP/OSPF neighbor state, five-minute CPU and reported
software version). This lab neither connects to devices nor changes existing
collectors. Pre-existing unhealthy links or non-FULL peers require review;
OSPF 2-WAY can be legitimate depending on role and is not treated as a new
regression unless the expected FULL state was previously observed. No
interpretation of routing next hops, ECMP, VRFs, IPv6, protocol instances,
application health, actual software compatibility or hardware readiness.

`BLOCKED` exits 2, `REVIEW_REQUIRED` exits 3 (new/changed baseline inventory,
unknown evidence, or pre-existing issue), `CHECKS_PASSED` exits 0. Invalid
inputs produce an argparse error, exit 2 without a JSON report. Even a pass
is not proof of live reachability or approval to continue/rollback. The CPU
threshold can be changed with `--cpu-limit` for independently reviewed local
policy. There are no write or upgrade APIs.
