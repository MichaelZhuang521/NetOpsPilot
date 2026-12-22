"""Create route tables, subnet bindings and the shared route writer."""


def configure(s, add, vpc, subnets, igw, eigw):
    tables = {}

    def route(key, dest, **target):
        add("route", key + "_" + dest, route_table_id=tables[key], **target)

    for k in subnets:
        tier = k.split("_")[0]
        tables[k] = add("route_table", k, vpc_id=vpc, tags={"Name": s.name + "-" + k})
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

    return tables, route
