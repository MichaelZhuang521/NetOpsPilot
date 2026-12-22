"""Single or zonal NAT, with symmetric firewall return routes."""

from ..references import expr


def configure(s, add, subnets, route):
    for z in s.zones:
        if s.nat == "none":
            break
        if s.nat == "per_az" or z == s.zones[0]:
            eip = add("eip", z, domain="vpc")
            nat = add(
                "nat_gateway",
                z,
                allocation_id=eip,
                subnet_id=subnets["edge_" + z],
                depends_on=["aws_internet_gateway.main"],
            )
        if s.firewall:
            endpoint = expr(
                'one([for x in aws_networkfirewall_firewall.main.firewall_status[0].sync_states : x.attachment[0].endpoint_id if x.availability_zone == "'
                + s.region
                + z
                + '"])'
            )
            route(
                "app_" + z,
                "inspect",
                destination_cidr_block="0.0.0.0/0",
                vpc_endpoint_id=endpoint,
            )
            route(
                "edge_" + z,
                "return",
                destination_cidr_block=str(s.subnet("app", z)),
                vpc_endpoint_id=endpoint,
            )
            route(
                "inspect_" + z,
                "nat",
                destination_cidr_block="0.0.0.0/0",
                nat_gateway_id=nat,
            )
        else:
            route(
                "app_" + z,
                "nat",
                destination_cidr_block="0.0.0.0/0",
                nat_gateway_id=nat,
            )
