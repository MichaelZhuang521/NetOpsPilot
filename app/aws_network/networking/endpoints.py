"""Gateway and interface VPC endpoints for application subnets."""


def configure(s, add, vpc, tables, apps, sg):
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
