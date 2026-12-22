"""Strict-order alert policy and per-zone inspection endpoints."""

from ..references import ref


def configure(s, add, vpc, ids):
    if s.firewall:
        add(
            "networkfirewall_firewall_policy",
            name=s.name,
            firewall_policy=[
                dict(
                    stateless_default_actions=["aws:forward_to_sfe"],
                    stateless_fragment_default_actions=["aws:forward_to_sfe"],
                    stateful_engine_options=[dict(rule_order="STRICT_ORDER")],
                    stateful_default_actions=["aws:alert_established"],
                )
            ],
        )
        add(
            "networkfirewall_firewall",
            name=s.name,
            vpc_id=vpc,
            firewall_policy_arn=ref("networkfirewall_firewall_policy", attr="arn"),
            subnet_mapping=[dict(subnet_id=n) for n in ids("inspect")],
        )
