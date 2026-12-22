"""Attach this VPC to an existing Cloud WAN core."""

from ..references import ref


def configure(s, add):
    if s.core_network:
        add(
            "networkmanager_vpc_attachment",
            core_network_id=s.core_network,
            vpc_arn=ref("vpc", attr="arn"),
            subnet_arns=[ref("subnet", "app_" + z, "arn") for z in s.zones],
        )
