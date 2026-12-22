"""Create scoped ingress or egress rules for dependent services."""


def factory(s, add, vpc):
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

    return sg
