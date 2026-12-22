"""Optional data tier ACL scoped to the VPC prefixes."""

from ..references import ref


def configure(s, add, vpc, ids):
    if s.isolated_acl:
        acl = add("network_acl", vpc_id=vpc, subnet_ids=ids("data"))
        for direction in (True, False):
            for number, (family, cidr) in enumerate(
                [("cidr_block", s.cidr)]
                + (
                    [("ipv6_cidr_block", ref("vpc", attr="ipv6_cidr_block"))]
                    if s.ipv6
                    else []
                )
            ):
                add(
                    "network_acl_rule",
                    ("out" if direction else "in") + str(number),
                    network_acl_id=acl,
                    rule_number=100 + number,
                    protocol="-1",
                    rule_action="allow",
                    egress=direction,
                    **{family: cidr},
                )
