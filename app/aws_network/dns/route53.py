"""Private zone, application alias and conditional forwarding."""

from ..references import ref


def configure(s, add, vpc, apps, sg):
    if s.private_zone:
        zone = add("route53_zone", name=s.private_zone, vpc=[dict(vpc_id=vpc)])
    dns_ports = [("tcp", 53), ("udp", 53)]
    for direction, active in [("inbound", s.inbound_dns), ("outbound", s.forward)]:
        if not active:
            continue
        outbound = direction == "outbound"
        ranges = (
            [a + "/32" for a in s.forward.servers]
            if outbound
            else [s.cidr]
            + ([s.vpn.remote] if s.vpn else [])
            + ([s.peer.cidr] if s.peer else [])
        )
        group = sg(direction, dns_ports, outbound, ranges)
        ep = add(
            "route53_resolver_endpoint",
            direction,
            direction=direction.upper(),
            name=s.name + "-" + direction,
            security_group_ids=[group],
            ip_address=[dict(subnet_id=n) for n in apps],
        )
        if outbound:
            rule = add(
                "route53_resolver_rule",
                domain_name=s.forward.domain,
                rule_type="FORWARD",
                resolver_endpoint_id=ep,
                target_ip=[dict(ip=a) for a in s.forward.servers],
            )
            add("route53_resolver_rule_association", resolver_rule_id=rule, vpc_id=vpc)
    if s.private_zone and s.balancer != "none":
        add(
            "route53_record",
            zone_id=zone,
            name="app." + s.private_zone,
            type="A",
            alias=[
                dict(
                    name=ref("lb", attr="dns_name"),
                    zone_id=ref("lb", attr="zone_id"),
                    evaluate_target_health=True,
                )
            ],
        )
