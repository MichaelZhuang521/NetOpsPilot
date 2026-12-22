"""Allocate stable per-tier /24s and optional IPv6 /64s."""

from ..references import expr


def configure(s, add, vpc):
    tiers = ["edge", "app", "data"] + (["inspect"] if s.firewall else [])
    subnets = {}
    for i, tier in enumerate(tiers):
        for j, z in enumerate(s.zones):
            k = tier + "_" + z
            extra = {}
            if s.ipv6:
                extra = dict(
                    ipv6_cidr_block=expr(
                        f"cidrsubnet(aws_vpc.main.ipv6_cidr_block,8,{4 * i + j})"
                    ),
                    assign_ipv6_address_on_creation=True,
                )
            subnets[k] = add(
                "subnet",
                k,
                vpc_id=vpc,
                cidr_block=str(s.subnet(tier, z)),
                availability_zone=s.region + z,
                map_public_ip_on_launch=False,
                tags={"Name": s.name + "-" + k},
                **extra,
            )

    def ids(tier):
        return [subnets[tier + "_" + z] for z in s.zones]

    apps = ids("app")

    return subnets, ids, apps
