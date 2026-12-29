# Explicit VPN transit gateway policy regression

The design uses separate TGW ingress route tables for the workload VPC and
on-premises VPN. Our synthetic incident shows an accidental default-propagation
enablement, VPN association with the workload table, an unexpected VPN
propagation, and a missing VPC propagation to the on-premises table. A more
specific VPN prefix that should be blackholed is instead a propagated active
route; an additional VPN prefix appears unexpectedly.

Run the local review from the repository root:

```bash
python -m app.aws_network tgw-review tgw_policy \
  --tgw-snapshot examples/aws_tgw_review/tgw_snapshot.json \
  --mapping examples/aws_tgw_review/mapping.json
```

Expected findings: 1 default flag difference, 1 attachment association
difference, 1 missing and 1 unexpected propagation; 1 MATCH, 1 DIFFERENT, 1
MISSING and 1 UNEXPECTED IPv4 route. The expected intentional blackhole is a
static route with no attachment targets, so a failed active route or an
unintended propagated route does not satisfy that expectation.

## Normalized local snapshot contract

- Supply the owning TGW account, region and ID, schema version 1 and
  `coverage: "complete_ipv4"`. Both default settings must be explicit
  booleans. Coverage and identity are operator assertions.
- List all TGW attachments and routing tables, each scoped to the same TGW.
  Attachment kind is `vpc`, `vpn` or `other`. Include each attachment's
  associated table ID (or null if none). List each route table's actively
  propagating attachment IDs, even when no IPv4 prefixes are visible.
- Each table must contain its effective IPv4 CIDR route entries, one per
  canonical prefix: origin `static` or `propagated`, state `active` or
  `blackhole`, and attachment IDs as an explicit array. Active routes require
  targets; an intentional blackhole has an empty target list. Multipath
  propagated targets are compared as a set. Unsupported or non-IPv4-prefix
  routes belong in the table's explicit `out_of_scope_route_count`.
- Map exactly the compiled TGW, VPC attachment, VPN **TGW attachment**
  attribute (not the VPN connection ID), and the two TGW route table addresses.
  Mapping identities are explicit; no inference from tags or network CIDRs.
- The normalized report model is not raw AWS API output. A preparer must
  account for pagination, effective/winning routes and unobserved state before
  declaring complete coverage. Transitional or unsupported route states cannot
  be accurately expressed here; do not claim a complete snapshot in that case.
  Keep real snapshots and results local.

MISSING/DIFFERENT/UNEXPECTED are exact comparisons to the explicit-VPN design,
not proof of isolation or a recommendation to delete resources. Unmapped extra
attachments/tables are reported; excluded route counts remain visible even
with exact in-scope matches. The report also flags active more-specific IPv4 prefixes within an intended
blackhole, even if the exact blackhole itself matches. This highlights a possible
longest-prefix exception, not reachable traffic or the complete winning policy.
The primary VPC prefix should be present via VPC
propagation on the on-premises table. It is not a Terraform-managed static
route. The workload-side blackhole policy does not filter remote-origin traffic.
No BGP/tunnel state, ECMP choice, VPC route tables, NACLs, SGs or end-to-end
reachability are established. No AWS API or Terraform plan/state/write is used.

See AWS's [Transit Gateway routing concepts](https://docs.aws.amazon.com/vpc/latest/tgw/how-transit-gateways-work.html)
for association, propagation and route-selection semantics.
