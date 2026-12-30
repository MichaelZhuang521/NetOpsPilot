# Security modules

[Resource index](../RESOURCES.md) · [Design guide](../README.md)

| Implementation | Responsibility | Example input fields |
|---|---|---|
| [firewall.py](firewall.py) | Strict-order alert policy and per-zone inspection endpoints. | firewall, name |
| [nacl.py](nacl.py) | Optional data tier ACL scoped to the VPC prefixes. | cidr, ipv6, isolated_acl |
| [security_group.py](security_group.py) | Create scoped ingress or egress rules for dependent services. | cidr, name |
| [waf.py](waf.py) | Regional count-only managed rule group on an ALB. | name, waf |

Review existing custom ACLs using the local-only [isolation review lab](../../../examples/aws_nacl_review/README.md).
