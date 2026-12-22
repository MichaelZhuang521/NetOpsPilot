"""BGP customer gateway, IPsec connection and remote routes."""


def configure(s, add, tgw, route):
    if s.vpn:
        cgw = add(
            "customer_gateway",
            bgp_asn=s.vpn.customer_asn,
            ip_address=s.vpn.customer_ip,
            type="ipsec.1",
        )
        add(
            "vpn_connection",
            customer_gateway_id=cgw,
            transit_gateway_id=tgw,
            type="ipsec.1",
            static_routes_only=False,
        )
        for z in s.zones:
            route(
                "app_" + z,
                "vpn",
                destination_cidr_block=s.vpn.remote,
                transit_gateway_id=tgw,
                depends_on=["aws_ec2_transit_gateway_vpc_attachment.main"],
            )
