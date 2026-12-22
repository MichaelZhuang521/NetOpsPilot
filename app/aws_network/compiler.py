"""Pure Terraform JSON compiler, no network or filesystem access."""

import json
from hashlib import sha256

from .model import NetworkSpec
from .advanced import advanced


def expr(s):
    return "$" + "{" + s + "}"


def ref(kind, key="main", attr="id"):
    return expr(f"aws_{kind}.{key}.{attr}")


def build(s: NetworkSpec):
    resources = {}

    def add(kind, key="main", **args):
        bucket = resources.setdefault("aws_" + kind, {})
        if key in bucket:
            raise ValueError("Duplicate resource")
        bucket[key] = args
        return ref(kind, key)

    vpc = add(
        "vpc",
        cidr_block=s.cidr,
        enable_dns_support=True,
        enable_dns_hostnames=True,
        assign_generated_ipv6_cidr_block=s.ipv6,
        tags={"Name": s.name},
    )
    igw = add("internet_gateway", vpc_id=vpc)
    if s.ipv6:
        eigw = add("egress_only_internet_gateway", vpc_id=vpc)
    tiers = ["edge", "app", "data"] + (["inspect"] if s.firewall else [])
    subnets = {}
    tables = {}

    def route(key, dest, **target):
        add("route", key + "_" + dest, route_table_id=tables[key], **target)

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
            tables[k] = add(
                "route_table", k, vpc_id=vpc, tags={"Name": s.name + "-" + k}
            )
            add(
                "route_table_association",
                k,
                subnet_id=subnets[k],
                route_table_id=tables[k],
            )
            if tier == "edge":
                route(k, "public", destination_cidr_block="0.0.0.0/0", gateway_id=igw)
            if s.ipv6 and tier in ("app", "edge"):
                route(
                    k,
                    "v6",
                    destination_ipv6_cidr_block="::/0",
                    **(
                        {"gateway_id": igw}
                        if tier == "edge"
                        else {"egress_only_gateway_id": eigw}
                    ),
                )

    def ids(tier):
        return [subnets[tier + "_" + z] for z in s.zones]

    apps = ids("app")
    if s.isolated_acl:
        acl = add("network_acl", vpc_id=vpc, subnet_ids=ids("data"))
        for direction in (True, False):
            for number, (family, cidr) in enumerate(
                [("cidr_block", s.cidr)]
                + (
                    [("ipv6_cidr_block", ref("vpc", attr="ipv6_cidr_block"))]
                    if s.ipv6
                    else []
                )
            ):
                add(
                    "network_acl_rule",
                    ("out" if direction else "in") + str(number),
                    network_acl_id=acl,
                    rule_number=100 + number,
                    protocol="-1",
                    rule_action="allow",
                    egress=direction,
                    **{family: cidr},
                )

    if s.firewall:
        add(
            "networkfirewall_firewall_policy",
            name=s.name,
            firewall_policy=[
                dict(
                    stateless_default_actions=["aws:forward_to_sfe"],
                    stateless_fragment_default_actions=["aws:forward_to_sfe"],
                    stateful_engine_options=[dict(rule_order="STRICT_ORDER")],
                    stateful_default_actions=["aws:alert_established"],
                )
            ],
        )
        add(
            "networkfirewall_firewall",
            name=s.name,
            vpc_id=vpc,
            firewall_policy_arn=ref("networkfirewall_firewall_policy", attr="arn"),
            subnet_mapping=[dict(subnet_id=n) for n in ids("inspect")],
        )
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

    def sg(label, ports, egress=False, cidrs=None):
        group = add(
            "security_group", label, vpc_id=vpc, name_prefix=s.name + "-" + label + "-"
        )
        for protocol, port in ports:
            for i, cidr in enumerate(cidrs or [s.cidr]):
                add(
                    "security_group_rule",
                    f"{label}_{protocol}_{port}_{i}",
                    security_group_id=group,
                    type="egress" if egress else "ingress",
                    protocol=protocol,
                    from_port=port,
                    to_port=port,
                    cidr_blocks=[cidr],
                )
        return group

    for service in s.gateway:
        add(
            "vpc_endpoint",
            service,
            vpc_id=vpc,
            service_name=f"com.amazonaws.{s.region}.{service}",
            vpc_endpoint_type="Gateway",
            route_table_ids=[tables["app_" + z] for z in s.zones],
        )
    if s.interfaces:
        group = sg("https", [("tcp", 443)])
        for service in s.interfaces:
            add(
                "vpc_endpoint",
                service.replace(".", "_"),
                vpc_id=vpc,
                service_name=f"com.amazonaws.{s.region}.{service}",
                vpc_endpoint_type="Interface",
                private_dns_enabled=True,
                subnet_ids=apps,
                security_group_ids=[group],
            )
    if s.peer:
        pcx = add(
            "vpc_peering_connection",
            vpc_id=vpc,
            peer_vpc_id=s.peer.vpc,
            auto_accept=True,
        )
        for z in s.zones:
            route(
                "app_" + z,
                "peer",
                destination_cidr_block=s.peer.cidr,
                vpc_peering_connection_id=pcx,
            )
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
        if s.dx_gateway:
            add(
                "dx_gateway_association",
                dx_gateway_id=s.dx_gateway,
                associated_gateway_id=tgw,
                allowed_prefixes=[s.cidr],
            )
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
    if s.balancer != "none":
        alb = s.balancer == "alb"
        proto = "HTTP" if alb else "TCP"
        port = 443 if s.certificate else 80
        group = sg("lb", [("tcp", port)])
        add(
            "security_group_rule",
            "backends",
            security_group_id=group,
            type="egress",
            protocol="tcp",
            from_port=8080,
            to_port=8080,
            cidr_blocks=[str(s.subnet("app", z)) for z in s.zones],
        )
        add(
            "lb",
            name=s.name,
            internal=True,
            load_balancer_type="application" if alb else "network",
            security_groups=[group],
            subnets=apps,
        )
        arn = ref("lb", attr="arn")
        add("lb_target_group", vpc_id=vpc, target_type="ip", protocol=proto, port=8080)
        tg = ref("lb_target_group", attr="arn")
        for ip in s.targets:
            add(
                "lb_target_group_attachment",
                "ip_" + ip.replace(".", "_"),
                target_group_arn=tg,
                target_id=ip,
            )
        add(
            "lb_listener",
            load_balancer_arn=arn,
            port=port,
            protocol=("HTTPS" if alb else "TLS") if s.certificate else proto,
            **(
                {
                    "certificate_arn": s.certificate,
                    "ssl_policy": "ELBSecurityPolicy-TLS13-1-2-2021-06",
                }
                if s.certificate
                else {}
            ),
            default_action=[dict(type="forward", target_group_arn=tg)],
        )
        if s.private_zone:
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
        if s.endpoints_service:
            add(
                "vpc_endpoint_service",
                acceptance_required=True,
                network_load_balancer_arns=[arn],
            )
        if s.waf:
            metrics = dict(
                cloudwatch_metrics_enabled=True,
                metric_name=s.name,
                sampled_requests_enabled=False,
            )
            add(
                "wafv2_web_acl",
                scope="REGIONAL",
                name=s.name,
                default_action=[{"allow": [{}]}],
                visibility_config=[metrics],
                rule=[
                    dict(
                        name="common",
                        priority=1,
                        override_action=[{"count": [{}]}],
                        visibility_config=[
                            dict(metrics, metric_name=s.name + "Common")
                        ],
                        statement=[
                            dict(
                                managed_rule_group_statement=[
                                    dict(
                                        name="AWSManagedRulesCommonRuleSet",
                                        vendor_name="AWS",
                                    )
                                ]
                            )
                        ],
                    )
                ],
            )
            add(
                "wafv2_web_acl_association",
                resource_arn=arn,
                web_acl_arn=ref("wafv2_web_acl", attr="arn"),
            )
    if s.flow_logs:
        add("s3_bucket", "logs", bucket_prefix=s.name + "-flows-", force_destroy=False)
        bucket = ref("s3_bucket", "logs")
        add(
            "s3_bucket_public_access_block",
            bucket=bucket,
            block_public_acls=True,
            block_public_policy=True,
            ignore_public_acls=True,
            restrict_public_buckets=True,
        )
        add(
            "flow_log",
            vpc_id=vpc,
            traffic_type="ALL",
            log_destination_type="s3",
            log_destination=ref("s3_bucket", "logs", "arn"),
            depends_on=["aws_s3_bucket_public_access_block.main"],
        )
    if s.mirror_ipam:
        add("vpc_ipam", operating_regions=[dict(region_name=s.region)])
        pool = add(
            "vpc_ipam_pool",
            address_family="ipv4",
            ipam_scope_id=ref("vpc_ipam", attr="private_default_scope_id"),
            locale=s.region,
            auto_import=True,
        )
        add("vpc_ipam_pool_cidr", ipam_pool_id=pool, cidr=s.cidr)

    advanced(s, add, ref, sg, apps, vpc)
    doc = {
        "terraform": {
            "required_version": ">= 1.6.0",
            "required_providers": {
                "aws": {"source": "hashicorp/aws", "version": "= 6.75.0"}
            },
        },
        "provider": {
            "aws": {
                "region": s.region,
                "allowed_account_ids": [s.account],
                "default_tags": [
                    {"tags": {"ManagedBy": "NetOpsPilot", "Project": s.name}}
                ],
            }
        },
        "resource": resources,
        "output": {
            "vpc_id": {"value": vpc},
            "subnets": {"value": subnets},
            "route_tables": {"value": tables},
        },
    }
    warnings = [
        "Review costs, quotas, remote routes and state protection before planning."
    ]
    if s.client_vpn:
        warnings.append(
            "All authenticated certificate holders receive app-subnet authorisation. Review trust and revocation."
        )
    if s.accelerator or s.cdn_origin:
        warnings.append("Edge resources start disabled but may still incur charges.")
    if s.nat == "single":
        warnings.append("Single NAT creates cross-AZ traffic and a failure domain.")
    if s.firewall:
        warnings.append(
            "Inspection only. Supply and test blocking rules before enforcement."
        )
    if s.waf:
        warnings.append("WAF runs in count mode.")
    if s.balancer != "none":
        warnings.append(
            "Internal load balancer. Verify targets, security groups and backend encryption."
        )
    if s.vpn:
        warnings.append(
            "VPN state contains sensitive tunnel material. Configure customer BGP separately."
        )
    if s.peer:
        warnings.append("Add the return route on the peer VPC.")
    return {
        "terraform": doc,
        "warnings": warnings,
        "count": sum(map(len, resources.values())),
        "sha256": sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest(),
    }
