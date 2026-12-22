"""Certificate-based client VPN, logs and app subnet access."""


def configure(s, add, sg, apps, vpc):
    if s.client_vpn:
        cv = s.client_vpn
        group = sg(
            "remote", [("tcp", 443)], True, [str(s.subnet("app", z)) for z in s.zones]
        )
        log = add(
            "cloudwatch_log_group",
            "clients",
            name="/netopspilot/" + s.name + "/vpn",
            retention_in_days=30,
        )
        ep = add(
            "ec2_client_vpn_endpoint",
            server_certificate_arn=cv.certificate,
            client_cidr_block=cv.cidr,
            vpc_id=vpc,
            security_group_ids=[group],
            split_tunnel=True,
            authentication_options=[
                dict(
                    type="certificate-authentication",
                    root_certificate_chain_arn=cv.root_certificate,
                )
            ],
            connection_log_options=[dict(enabled=True, cloudwatch_log_group=log)],
        )
        for z, sub in zip(s.zones, apps):
            add(
                "ec2_client_vpn_network_association",
                z,
                client_vpn_endpoint_id=ep,
                subnet_id=sub,
            )
            add(
                "ec2_client_vpn_authorization_rule",
                z,
                client_vpn_endpoint_id=ep,
                target_network_cidr=str(s.subnet("app", z)),
                authorize_all_groups=True,
                depends_on=["aws_ec2_client_vpn_network_association." + z],
            )
