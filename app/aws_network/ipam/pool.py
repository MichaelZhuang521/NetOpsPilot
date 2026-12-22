"""Mirror the VPC prefix in a regional private pool."""

from ..references import ref


def configure(s, add):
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
