BASE = {"account": "000000000000"}
EXAMPLES = {
    "private": BASE,
    "dualstack": dict(
        BASE,
        ipv6=True,
        isolated_acl=True,
        nat="single",
        balancer="nlb",
        targets=["10.50.4.10"],
        endpoints_service=True,
        private_zone="pilot.internal",
        interfaces=["ssm", "ecr.api"],
    ),
    "hybrid": dict(
        BASE,
        nat="per_az",
        zones=["a", "b", "c"],
        isolated_acl=True,
        transit=True,
        share_with="111111111111",
        gateway=["s3", "dynamodb"],
        interfaces=["logs", "kms", "sts"],
        peer=dict(vpc="vpc-0123456789abcdef0", cidr="10.60.0.0/16"),
        vpn=dict(customer_ip="192.0.2.10", customer_asn=65001, remote="10.1.0.0/16"),
        dx_gateway="01234567-0123-0123-0123-0123456789ab",
        private_zone="pilot.internal",
        inbound_dns=True,
        forward=dict(domain="corp.example", servers=["10.1.1.53"]),
        balancer="alb",
        targets=["10.50.4.10", "10.50.5.10"],
        waf=True,
        flow_logs=True,
        mirror_ipam=True,
        firewall=True,
    ),
}

CERT = "arn:aws:acm:ap-southeast-2:000000000000:certificate/01234567-0123-0123-0123-0123456789ab"
EXAMPLES["edge"] = dict(
    BASE,
    balancer="alb",
    certificate=CERT,
    accelerator=True,
    cdn_origin="origin.example.com",
    lattice=True,
    core_network="core-network-0123456789abcdef0",
    client_vpn=dict(certificate=CERT, root_certificate=CERT, cidr="10.80.0.0/22"),
)

# Opt-in explicit routing: two ingress tables, controlled VPN prefix and deny subnet.
EXAMPLES["tgw_policy"] = dict(
    BASE,
    name="pilotpolicy",
    transit=True,
    transit_policy="explicit_vpn",
    vpn=dict(customer_ip="192.0.2.10", customer_asn=65001, remote="10.1.0.0/16"),
    transit_blackholes=["10.1.128.0/17"],
    flow_logs=True,
)
