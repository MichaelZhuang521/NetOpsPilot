"""Same-region peering and local application routes."""


def configure(s, add, vpc, route):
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
