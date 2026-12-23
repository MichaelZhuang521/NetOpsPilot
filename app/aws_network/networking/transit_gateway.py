"""Transit gateway, VPC attachment and optional organisation share."""

from ..references import ref


def configure(s, add, vpc, apps):
    tgw = None
    if s.transit:
        tgw = add(
            "ec2_transit_gateway",
            amazon_side_asn=64512,
            auto_accept_shared_attachments="disable",
            **(
                dict(default_route_table_association="disable",
                     default_route_table_propagation="disable")
                if s.transit_policy == "explicit_vpn" else {}
            ),
        )
        add(
            "ec2_transit_gateway_vpc_attachment",
            vpc_id=vpc,
            transit_gateway_id=tgw,
            subnet_ids=apps,
            **(
                dict(transit_gateway_default_route_table_association=False,
                     transit_gateway_default_route_table_propagation=False)
                if s.transit_policy == "explicit_vpn" else {}
            ),
        )
        if s.share_with:
            add("ram_resource_share", name=s.name, allow_external_principals=False)
            share = ref("ram_resource_share", attr="arn")
            add(
                "ram_resource_association",
                resource_share_arn=share,
                resource_arn=ref("ec2_transit_gateway", attr="arn"),
            )
            add(
                "ram_principal_association",
                resource_share_arn=share,
                principal=s.share_with,
            )

    return tgw



def explicit_vpn_policy(s, add, tgw):
    """Separate attachment ingress tables and manage the IPv4 route policy."""
    if s.transit_policy != "explicit_vpn":
        return
    vpc_attachment = ref("ec2_transit_gateway_vpc_attachment")
    vpn_attachment = ref("vpn_connection", attr="transit_gateway_attachment_id")
    workload = add("ec2_transit_gateway_route_table", "workload",
                   transit_gateway_id=tgw, tags={"Name": s.name + "-workload"})
    onprem = add("ec2_transit_gateway_route_table", "onprem",
                 transit_gateway_id=tgw, tags={"Name": s.name + "-onprem"})
    add("ec2_transit_gateway_route_table_association", "workload",
        transit_gateway_attachment_id=vpc_attachment,
        transit_gateway_route_table_id=workload)
    add("ec2_transit_gateway_route_table_association", "onprem",
        transit_gateway_attachment_id=vpn_attachment,
        transit_gateway_route_table_id=onprem)
    # Advertise VPC CIDR toward the VPN; do not propagate arbitrary learned
    # on-prem BGP prefixes into the workload table. Manage the allowed route.
    add("ec2_transit_gateway_route_table_propagation", "vpc_to_onprem",
        transit_gateway_attachment_id=vpc_attachment,
        transit_gateway_route_table_id=onprem)
    add("ec2_transit_gateway_route", "remote",
        destination_cidr_block=s.vpn.remote,
        transit_gateway_attachment_id=vpn_attachment,
        transit_gateway_route_table_id=workload)
    for prefix in sorted(s.transit_blackholes):
        key = "deny_" + prefix.replace(".", "_").replace("/", "_")
        add("ec2_transit_gateway_route", key,
            destination_cidr_block=prefix, blackhole=True,
            transit_gateway_route_table_id=workload)
