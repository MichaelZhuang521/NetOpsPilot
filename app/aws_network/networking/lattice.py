"""IAM service network and VPC association."""


def configure(s, add, sg, vpc):
    if s.lattice:
        network = add("vpclattice_service_network", name=s.name, auth_type="AWS_IAM")
        add(
            "vpclattice_service_network_vpc_association",
            service_network_identifier=network,
            vpc_identifier=vpc,
            security_group_ids=[sg("lattice", [("tcp", 443)])],
        )
