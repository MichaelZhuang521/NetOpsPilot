"""Regional VPC and internet gateways. IPv6 adds an egress-only gateway."""


def configure(s, add):
    vpc = add(
        "vpc",
        cidr_block=s.cidr,
        enable_dns_support=True,
        enable_dns_hostnames=True,
        assign_generated_ipv6_cidr_block=s.ipv6,
        tags={"Name": s.name},
    )
    igw = add("internet_gateway", vpc_id=vpc)
    eigw = None
    if s.ipv6:
        eigw = add("egress_only_internet_gateway", vpc_id=vpc)

    return vpc, igw, eigw
