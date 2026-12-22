"""Disabled global accelerator with TLS endpoint group."""

from ..references import ref


def configure(s, add):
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
