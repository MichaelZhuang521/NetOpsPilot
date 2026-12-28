# Security group review: endpoint policy regression

The hybrid profile's interface-endpoint group expects TCP 443 ingress from the
VPC CIDR, but the supplied synthetic snapshot permits TCP 443 from anywhere and
all-protocol egress to anywhere. The load balancer group exactly matches its
compiled ingress and three distinct backend-destination CIDRs.

From the repository root:

```bash
python -m app.aws_network sg-review hybrid \
  --discovery examples/aws_security_groups/discovery.json \
  --sg-snapshot examples/aws_security_groups/sg_snapshot.json \
  --mapping examples/aws_security_groups/mapping.json
```

Expect 4 MATCH, 1 MISSING, and 2 UNEXPECTED tuples. The public ingress rule
covers the intended ingress tuple without matching it; the egress rule is an
extra. Both extras have `public_ipv4: true`. One out-of-scope rule, two
unmapped compiled groups, and one unmapped observed group remain for review.

## Input contract

- Use the same account, region, and VPC scope as the local discovery ID
  snapshot. Supply an explicit mapping from compiled group addresses to IDs,
  anchored by the VPC mapping.
- The snapshot is operator-normalized version 1 with
  `coverage: "complete_ipv4_tcp_udp_all"`. Include every discovered group,
  its owner and VPC IDs, a complete list of in-scope rule tuples, and the count
  of remaining peer/protocol entries per group (`out_of_scope_rule_count`).
  Coverage is an assertion by the snapshot preparer, not independently verified.
- Flatten each IPv4 peer CIDR to its own record, in both ingress and egress.
  Use lower-case `tcp` / `udp` and inclusive integer ports (0–65535).
  Normalize AWS protocol -1 to `all` with explicit null ports. Other protocols
  (including ICMP), IPv6, group references and prefix lists belong in the
  out-of-scope count, not these tuples. Use canonical CIDRs, deduplicate exact
  tuples, and never include descriptions or raw metadata.
- MISSING/UNEXPECTED are exact tuple differences, not reachability or semantic
  rule equivalence. Equivalent split CIDRs/ports may differ. The
  `covers_intended_tuples` field identifies extras containing an entire
  intended tuple, not partial overlap or effective access. Do not use the
  results to delete rules automatically. The public IPv4 flag means a
  0.0.0.0/0 source or destination; it does not prove exposure.

This example is entirely fictional. No AWS API, resource change, topology,
attachment, state or Terraform plan is involved. Keep real snapshots local and
validate actual policy and required traffic separately.
