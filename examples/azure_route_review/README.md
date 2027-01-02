# Azure NIC effective routing review (offline)

This synthetic hub-and-spoke incident illustrates why a default or summary
UDR steering traffic to a network virtual appliance does not prove that every
address takes the intended path. Run locally from the repository root:

```bash
python -m app.azure_network route-review --snapshot examples/azure_route_review/snapshot.json --policy examples/azure_route_review/policy.json
```

Expected `summary`: 1 MATCH, 1 DIFFERENT, 1 UNKNOWN. The `branch-inspection`
requirement expects `10.2.0.0/16` through `10.0.1.4`. An active more-specific
peering route `10.2.40.0/24` instead covers 256 addresses; the remaining 65,280
addresses match. The explicit `None` next hop for `10.3.0.0/16` matches the
restriction. Conflicting active equal-prefix evidence for `10.4.0.0/16` is
UNKNOWN, not a guessed route winner. One Invalid default route is excluded.
All identifiers, addresses and outcomes are illustrative.

## Normalized contract

Both files are local version-1 JSON objects with identical explicit `subscription`,
`resource_group`, and `nic` identifiers (use stable consistent identifiers, not
secrets). The snapshot must declare
`coverage: complete_active_ipv4_routes_without_endpoint_exceptions`. This is
an operator-attested normalized view of one NIC's effective routes, not raw
Azure CLI or Network Watcher output. Route rows require canonical IPv4 `prefix`,
`source` (`Default`, `User`, `VirtualNetworkGateway`), `state` (`Active` or
`Invalid`), `next_hop_type` (`VirtualNetwork`, `VNetPeering`,
`VirtualNetworkGateway`, `VirtualAppliance`, `Internet`, or `None`) and
`next_hop_ip`. Normalize Azure's local VNet hop to `VirtualNetwork`; use a
canonical single unicast IPv4 next-hop IP for appliance entries and null for
all other types. No multi-next-hop/ECMP resolution. Preserve distinct active
candidates as separate records; exact duplicates are rejected. If service
endpoints, private endpoints or other routing exceptions affect the selected
NIC, do not assert this coverage contract. Unsupported hop types, IPv6 and
service tags are rejected. Invalid rows are still checked for schema integrity.

A policy contains `requirements` with a unique `id`, canonical IPv4 `prefix`,
expected `next_hop_type` and expected `next_hop_ip`, using the same normalization.
The reviewer partitions each policy prefix at active route boundaries and uses
the most-specific covering active route(s); it does not enumerate host
addresses. Counts include all addresses in the prefix, not usable hosts.
A conflict or missing covering evidence remains UNKNOWN. A DIFFERENT segment
makes its requirement DIFFERENT; otherwise any UNKNOWN segment prevents MATCH.
Overlapping requirements are evaluated separately. A matching requirement does
not certify anything beyond the observed normalized next-hop evidence.

No Azure authentication, CLI calls, provisioning, Terraform resources or writes
are performed. Effective-route capture, route-type priority resolution,
propagation, end-to-end reachability, NSGs, return paths, NVA health and
forwarding are not independently verified. Protect real network evidence and
do not commit operational snapshots.

Technical reference: [Azure virtual network traffic routing](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-udr-overview)
and [Diagnose an Azure VM routing problem](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-network/diagnose-network-routing-problem).

## Pre/post change evidence (offline)

Use one explicit policy and two separately captured, normalized snapshots of
the same NIC. In this synthetic case, a route owner removes a more-specific
inspection bypass, but the post-change snapshot introduces a different
more-specific route into the restricted drop segment. A conflicting route for
the third requirement is also invalidated. The evidence is not a deployment
plan and does not imply the real-world success of a change.

```sh
python -m app.azure_network route-change-review --before examples/azure_route_review/snapshot.json --after examples/azure_route_review/after.json --policy examples/azure_route_review/policy.json
```

Expected observations:

* **branch-inspection**: 256 addresses DIFFERENT to MATCH (recovery evidence).
* **restricted-segment**: 256 addresses MATCH to DIFFERENT (regression evidence).
* **ambiguous-peer**: 65,536 addresses UNKNOWN to MATCH; the original conflict
  no longer appears in active evidence.
* Both before and after have one DIFFERENT requirement (net summary alone can
  hide regressions). A regression must still be reviewed even when another
  destination recovered.

The nine transition cells count every address exactly once per requirement.
Two CIDR partitions are intersected using interval boundaries, not sampled IPs,
so a /0 is supported without enumerating hosts. Winning-route evidence changes
are separately reported, even if the requirement status stays the same.
Unchanged segments are omitted from the details, not the counts. Overlapping
requirements are independent; do not sum them to a unique address total.
Use the original route-review command for full before/after evidence.

The report is always REVIEW_REQUIRED: it does not verify timestamps, capture
completeness, bidirectional forwarding, NSG or firewall policy, NVA health,
Azure routing exceptions or live application reachability. Do not use the
result to automatically approve, deploy or roll back.
