"""Associate an existing DX gateway with the transit gateway."""


def configure(s, add, tgw):
    if s.dx_gateway:
        add(
            "dx_gateway_association",
            dx_gateway_id=s.dx_gateway,
            associated_gateway_id=tgw,
            allowed_prefixes=[s.cidr],
        )
