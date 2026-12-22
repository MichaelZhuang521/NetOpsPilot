# Networking modules

[Resource index](../RESOURCES.md) · [Design guide](../README.md)

| Implementation | Responsibility | Example input fields |
|---|---|---|
| [client_vpn.py](client_vpn.py) | Certificate-based client VPN, logs and app subnet access. | client_vpn, name, zones |
| [cloud_wan.py](cloud_wan.py) | Attach this VPC to an existing Cloud WAN core. | core_network, zones |
| [direct_connect.py](direct_connect.py) | Associate an existing DX gateway with the transit gateway. | cidr, dx_gateway |
| [endpoints.py](endpoints.py) | Gateway and interface VPC endpoints for application subnets. | gateway, interfaces, region, zones |
| [lattice.py](lattice.py) | IAM service network and VPC association. | lattice, name |
| [nat.py](nat.py) | Single or zonal NAT, with symmetric firewall return routes. | firewall, nat, region, zones |
| [peering.py](peering.py) | Same-region peering and local application routes. | peer, zones |
| [routing.py](routing.py) | Create route tables, subnet bindings and the shared route writer. | ipv6, name |
| [subnet.py](subnet.py) | Allocate stable per-tier /24s and optional IPv6 /64s. | firewall, ipv6, name, region, zones |
| [transit_gateway.py](transit_gateway.py) | Transit gateway, VPC attachment and optional organisation share. | name, share_with, transit |
| [vpc.py](vpc.py) | Regional VPC and internet gateways. IPv6 adds an egress-only gateway. | cidr, ipv6, name |
| [vpn.py](vpn.py) | BGP customer gateway, IPsec connection and remote routes. | vpn, zones |
