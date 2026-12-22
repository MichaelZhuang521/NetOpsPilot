"""Optional edge and private-access resources."""


def advanced(s, add, ref, sg, apps, vpc):
    if s.core_network:
        add(
            "networkmanager_vpc_attachment",
            core_network_id=s.core_network,
            vpc_arn=ref("vpc", attr="arn"),
            subnet_arns=[ref("subnet", "app_" + z, "arn") for z in s.zones],
        )
    if s.lattice:
        network = add("vpclattice_service_network", name=s.name, auth_type="AWS_IAM")
        add(
            "vpclattice_service_network_vpc_association",
            service_network_identifier=network,
            vpc_identifier=vpc,
            security_group_ids=[sg("lattice", [("tcp", 443)])],
        )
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
    if s.accelerator:
        add(
            "globalaccelerator_accelerator",
            name=s.name,
            ip_address_type="IPV4",
            enabled=False,
        )
        add(
            "globalaccelerator_listener",
            accelerator_arn=ref("globalaccelerator_accelerator", attr="arn"),
            protocol="TCP",
            port_range=[dict(from_port=443, to_port=443)],
        )
        add(
            "globalaccelerator_endpoint_group",
            listener_arn=ref("globalaccelerator_listener", attr="arn"),
            endpoint_group_region=s.region,
            endpoint_configuration=[
                dict(endpoint_id=ref("lb", attr="arn"), weight=100)
            ],
            depends_on=["aws_lb_listener.main"],
        )
    if s.cdn_origin:
        add(
            "cloudfront_distribution",
            enabled=False,
            is_ipv6_enabled=True,
            origin=[
                dict(
                    domain_name=s.cdn_origin,
                    origin_id="origin",
                    custom_origin_config=[
                        dict(
                            http_port=80,
                            https_port=443,
                            origin_protocol_policy="https-only",
                            origin_ssl_protocols=["TLSv1.2"],
                        )
                    ],
                )
            ],
            default_cache_behavior=[
                dict(
                    target_origin_id="origin",
                    viewer_protocol_policy="redirect-to-https",
                    allowed_methods=["GET", "HEAD"],
                    cached_methods=["GET", "HEAD"],
                    cache_policy_id="4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
                )
            ],
            restrictions=[dict(geo_restriction=[dict(restriction_type="none")])],
            viewer_certificate=[dict(cloudfront_default_certificate=True)],
        )
