"""Internal ALB or NLB, targets, listener and optional PrivateLink service."""

from ..references import ref


def configure(s, add, vpc, apps, sg):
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
        if s.endpoints_service:
            add(
                "vpc_endpoint_service",
                acceptance_required=True,
                network_load_balancer_arns=[arn],
            )
