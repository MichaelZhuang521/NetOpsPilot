# AWS resource index

Generated from all bundled designs. Each number counts generated instances. A zero means the example skips this type. Source links follow main. For a specific route or security group, use the Studio filter or run `python -m app.aws_network inventory hybrid` to find the requesting feature.

| Terraform type | Definition | private | dualstack | hybrid | edge | tgw_policy |
|---|---|---:|---:|---:|---:|---:|
| aws_cloudfront_distribution | [edge/cloudfront.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/edge/cloudfront.py#L6) | 0 | 0 | 0 | 1 | 0 |
| aws_cloudwatch_log_group | [networking/client_vpn.py#L10](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/client_vpn.py#L10) | 0 | 0 | 0 | 1 | 0 |
| aws_customer_gateway | [networking/vpn.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/vpn.py#L6) | 0 | 0 | 1 | 0 | 1 |
| aws_dx_gateway_association | [networking/direct_connect.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/direct_connect.py#L6) | 0 | 0 | 1 | 0 | 0 |
| aws_ec2_client_vpn_authorization_rule | [networking/client_vpn.py#L38](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/client_vpn.py#L38) | 0 | 0 | 0 | 2 | 0 |
| aws_ec2_client_vpn_endpoint | [networking/client_vpn.py#L16](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/client_vpn.py#L16) | 0 | 0 | 0 | 1 | 0 |
| aws_ec2_client_vpn_network_association | [networking/client_vpn.py#L32](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/client_vpn.py#L32) | 0 | 0 | 0 | 2 | 0 |
| aws_ec2_transit_gateway | [networking/transit_gateway.py#L9](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L9) | 0 | 0 | 1 | 0 | 1 |
| aws_ec2_transit_gateway_route | [networking/transit_gateway.py#L69](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L69), [networking/transit_gateway.py#L75](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L75) | 0 | 0 | 0 | 0 | 2 |
| aws_ec2_transit_gateway_route_table | [networking/transit_gateway.py#L54](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L54), [networking/transit_gateway.py#L56](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L56) | 0 | 0 | 0 | 0 | 2 |
| aws_ec2_transit_gateway_route_table_association | [networking/transit_gateway.py#L58](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L58), [networking/transit_gateway.py#L61](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L61) | 0 | 0 | 0 | 0 | 2 |
| aws_ec2_transit_gateway_route_table_propagation | [networking/transit_gateway.py#L66](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L66) | 0 | 0 | 0 | 0 | 1 |
| aws_ec2_transit_gateway_vpc_attachment | [networking/transit_gateway.py#L19](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L19) | 0 | 0 | 1 | 0 | 1 |
| aws_egress_only_internet_gateway | [networking/vpc.py#L16](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/vpc.py#L16) | 0 | 1 | 0 | 0 | 0 |
| aws_eip | [networking/nat.py#L11](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/nat.py#L11) | 0 | 1 | 3 | 0 | 0 |
| aws_flow_log | [monitoring/flow_logs.py#L18](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/monitoring/flow_logs.py#L18) | 0 | 0 | 1 | 0 | 1 |
| aws_globalaccelerator_accelerator | [edge/accelerator.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/edge/accelerator.py#L8) | 0 | 0 | 0 | 1 | 0 |
| aws_globalaccelerator_endpoint_group | [edge/accelerator.py#L20](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/edge/accelerator.py#L20) | 0 | 0 | 0 | 1 | 0 |
| aws_globalaccelerator_listener | [edge/accelerator.py#L14](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/edge/accelerator.py#L14) | 0 | 0 | 0 | 1 | 0 |
| aws_internet_gateway | [networking/vpc.py#L13](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/vpc.py#L13) | 1 | 1 | 1 | 1 | 1 |
| aws_lb | [load_balancing/listener.py#L22](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/load_balancing/listener.py#L22) | 0 | 1 | 1 | 1 | 0 |
| aws_lb_listener | [load_balancing/listener.py#L40](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/load_balancing/listener.py#L40) | 0 | 1 | 1 | 1 | 0 |
| aws_lb_target_group | [load_balancing/listener.py#L31](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/load_balancing/listener.py#L31) | 0 | 1 | 1 | 1 | 0 |
| aws_lb_target_group_attachment | [load_balancing/listener.py#L34](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/load_balancing/listener.py#L34) | 0 | 1 | 2 | 0 | 0 |
| aws_nat_gateway | [networking/nat.py#L12](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/nat.py#L12) | 0 | 1 | 3 | 0 | 0 |
| aws_network_acl | [security/nacl.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/nacl.py#L8) | 0 | 1 | 1 | 0 | 0 |
| aws_network_acl_rule | [security/nacl.py#L18](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/nacl.py#L18) | 0 | 4 | 2 | 0 | 0 |
| aws_networkfirewall_firewall | [security/firewall.py#L20](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/firewall.py#L20) | 0 | 0 | 1 | 0 | 0 |
| aws_networkfirewall_firewall_policy | [security/firewall.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/firewall.py#L8) | 0 | 0 | 1 | 0 | 0 |
| aws_networkmanager_vpc_attachment | [networking/cloud_wan.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/cloud_wan.py#L8) | 0 | 0 | 0 | 1 | 0 |
| aws_ram_principal_association | [networking/transit_gateway.py#L38](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L38) | 0 | 0 | 1 | 0 | 0 |
| aws_ram_resource_association | [networking/transit_gateway.py#L33](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L33) | 0 | 0 | 1 | 0 | 0 |
| aws_ram_resource_share | [networking/transit_gateway.py#L31](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/transit_gateway.py#L31) | 0 | 0 | 1 | 0 | 0 |
| aws_route | [networking/routing.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/routing.py#L8) | 2 | 8 | 18 | 2 | 4 |
| aws_route53_record | [dns/route53.py#L40](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/dns/route53.py#L40) | 0 | 1 | 1 | 0 | 0 |
| aws_route53_resolver_endpoint | [dns/route53.py#L22](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/dns/route53.py#L22) | 0 | 0 | 2 | 0 | 0 |
| aws_route53_resolver_rule | [dns/route53.py#L31](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/dns/route53.py#L31) | 0 | 0 | 1 | 0 | 0 |
| aws_route53_resolver_rule_association | [dns/route53.py#L38](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/dns/route53.py#L38) | 0 | 0 | 1 | 0 | 0 |
| aws_route53_zone | [dns/route53.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/dns/route53.py#L8) | 0 | 1 | 1 | 0 | 0 |
| aws_route_table | [networking/routing.py#L12](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/routing.py#L12) | 6 | 6 | 12 | 6 | 6 |
| aws_route_table_association | [networking/routing.py#L13](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/routing.py#L13) | 6 | 6 | 12 | 6 | 6 |
| aws_s3_bucket | [monitoring/flow_logs.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/monitoring/flow_logs.py#L8) | 0 | 0 | 1 | 0 | 1 |
| aws_s3_bucket_public_access_block | [monitoring/flow_logs.py#L10](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/monitoring/flow_logs.py#L10) | 0 | 0 | 1 | 0 | 1 |
| aws_security_group | [security/security_group.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/security_group.py#L6) | 0 | 2 | 4 | 3 | 0 |
| aws_security_group_rule | [load_balancing/listener.py#L12](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/load_balancing/listener.py#L12), [security/security_group.py#L11](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/security_group.py#L11) | 0 | 3 | 11 | 5 | 0 |
| aws_subnet | [networking/subnet.py#L20](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/subnet.py#L20) | 6 | 6 | 12 | 6 | 6 |
| aws_vpc | [networking/vpc.py#L5](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/vpc.py#L5) | 1 | 1 | 1 | 1 | 1 |
| aws_vpc_endpoint | [networking/endpoints.py#L17](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/endpoints.py#L17), [networking/endpoints.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/endpoints.py#L6) | 1 | 3 | 5 | 1 | 1 |
| aws_vpc_endpoint_service | [load_balancing/listener.py#L56](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/load_balancing/listener.py#L56) | 0 | 1 | 0 | 0 | 0 |
| aws_vpc_ipam | [ipam/pool.py#L8](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/ipam/pool.py#L8) | 0 | 0 | 1 | 0 | 0 |
| aws_vpc_ipam_pool | [ipam/pool.py#L9](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/ipam/pool.py#L9) | 0 | 0 | 1 | 0 | 0 |
| aws_vpc_ipam_pool_cidr | [ipam/pool.py#L16](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/ipam/pool.py#L16) | 0 | 0 | 1 | 0 | 0 |
| aws_vpc_peering_connection | [networking/peering.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/peering.py#L6) | 0 | 0 | 1 | 0 | 0 |
| aws_vpclattice_service_network | [networking/lattice.py#L6](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/lattice.py#L6) | 0 | 0 | 0 | 1 | 0 |
| aws_vpclattice_service_network_vpc_association | [networking/lattice.py#L7](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/lattice.py#L7) | 0 | 0 | 0 | 1 | 0 |
| aws_vpn_connection | [networking/vpn.py#L12](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/networking/vpn.py#L12) | 0 | 0 | 1 | 0 | 1 |
| aws_wafv2_web_acl | [security/waf.py#L13](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/waf.py#L13) | 0 | 0 | 1 | 0 | 0 |
| aws_wafv2_web_acl_association | [security/waf.py#L38](https://github.com/MichaelZhuang521/NetOpsPilot/blob/main/app/aws_network/security/waf.py#L38) | 0 | 0 | 1 | 0 | 0 |
