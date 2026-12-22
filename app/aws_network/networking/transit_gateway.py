"""Transit gateway, VPC attachment and optional organisation share."""

from ..references import ref


def configure(s, add, vpc, apps):
    tgw = None
    if s.transit:
        tgw = add(
            "ec2_transit_gateway",
            amazon_side_asn=64512,
            auto_accept_shared_attachments="disable",
        )
        add(
            "ec2_transit_gateway_vpc_attachment",
            vpc_id=vpc,
            transit_gateway_id=tgw,
            subnet_ids=apps,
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
