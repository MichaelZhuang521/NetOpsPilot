# Network ACL isolation incident (offline)

A synthetic hybrid VPC has a custom ACL intended to cover its three data-tier
subnets. The operator's hypothetical inventory shows a broad inbound allow, an
outbound allow replaced by a deny, and incorrect subnet membership. Investigate
with the same design compiler used for Terraform export:

```bash
python -m app.aws_network nacl-review hybrid \
  --discovery examples/aws_nacl_review/discovery.json \
  --nacl-snapshot examples/aws_nacl_review/nacl_snapshot.json \
  --mapping examples/aws_nacl_review/mapping.json
```

Expected findings:

| Section | Findings |
|---|---|
| Rules | 1 MATCH, 1 DIFFERENT, 2 UNEXPECTED |
| Associations | 2 MATCH, 1 MISSING, 1 UNEXPECTED |
| Properties | 1 MATCH (custom ACL, not default) |

Ingress 50 is an unexpected all-protocol public IPv4 allow, preceding both
intended ingress 100 and unexpected TCP/443 deny 110. Both earlier allow rules
fully contain the later deny's match set; the report records the earlier rule
numbers and actions. Outbound 100 has the intended number and VPC prefix but
the wrong action. `data_c` is not associated with the intended ACL, whereas
`app_a` is unexpectedly associated. Review all of these before considering a
change. The default and alternate ACLs remain listed as unmapped; the tool does
not nominate a replacement ACL or generate removals.

## Snapshot contract v1

All identifiers in the fixture are synthetic. Use local JSON only; the loader
rejects duplicate JSON keys and files over 10 MB. Do not commit live snapshots.
Discovery follows the existing eight-category discovery contract, with account,
region and VPC; the mapping anchors `aws_vpc.main` and explicitly maps compiled
custom ACL and subnet addresses to discovered IDs. Partial mappings are allowed,
but unresolved associations remain UNKNOWN. Every observed subnet must be
associated with exactly one discovered ACL and the complete list must contain
exactly one default ACL. All ACLs, even unmapped ones, are checked for consistent
scope and association membership.

The separate `nacl_snapshot.json` requires `schema_version: 1`, identical
`account`, `region`, `vpc`, and coverage declaration
`complete_explicit_rules_and_subnet_associations`. Each `network_acls` record has
`id`, `owner_id`, `vpc_id`, `is_default` (boolean), `subnet_ids` and `rules`.
Normalize all **explicit** AWS numbered entries, excluding AWS's immutable
terminal deny entries. Each rule has:

- `direction`: `ingress` or `egress`; `number`: integer 1–32766, unique within a direction (across both IP families).
- `action`: `allow` or `deny`; `protocol`: integer -1 (all) or 0–255.
- `cidr`: canonical IPv4 or IPv6 CIDR (source on ingress, destination on egress).
- `from_port`, `to_port`: inclusive integers 0–65535 for TCP (6) and UDP (17), otherwise null.
- `icmp_type`, `icmp_code`: integers -1 (wildcard) or 0–255 for IPv4 ICMP (1) or IPv6 ICMP (58); otherwise null. A wildcard type requires wildcard code.

All fields are required; unused port/type/code values must explicitly be null.
The operator is responsible for complete and consistent evidence. The reviewer
cannot independently prove snapshot freshness, AWS ownership or completeness.
Rules compare exact direction + number slots, then all normalized fields. A
missing slot is MISSING, an extra slot UNEXPECTED, a changed slot DIFFERENT.
A compiler-generated AWS-assigned IPv6 prefix is unresolved and remains UNKNOWN
when other rule fields match and the observed rule is IPv6. Rule-number shifts
are reported even if two policies happen to be equivalent. One earlier rule
fully containing a later observed rule's match set is a containment hint, not
an exhaustive analysis of multiple overlapping rules or packet flow.

AWS NACLs are stateless; return flows, security groups, actual routes,
service-specific exceptions, live connectivity, and Terraform plan/replacement
semantics are outside scope. No AWS calls, credentials, Terraform plans or writes
are required. Every result remains REVIEW_REQUIRED, even with no differences.

References: [AWS network ACL rules and limitations](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html),
[AWS CreateNetworkAclEntry protocol semantics](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_CreateNetworkAclEntry.html),
[AWS network ACL subnet associations](https://docs.aws.amazon.com/vpc/latest/userguide/network-acl-associations.html).
