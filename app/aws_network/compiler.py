"""Pure Terraform JSON compiler, no network or filesystem access."""

import json
from hashlib import sha256

from .advanced import advanced
from .dns import route53
from .ipam import pool
from .load_balancing import listener
from .model import NetworkSpec
from .monitoring import flow_logs
from .networking import (
    direct_connect,
    endpoints,
    nat,
    peering,
    routing,
    subnet,
    transit_gateway,
    vpn,
)
from .networking import vpc as vpc_module
from .references import ref
from .security import firewall, nacl, security_group, waf


def build(s: NetworkSpec, *, trace=None):
    resources = {}

    def add(kind, key="main", **args):
        bucket = resources.setdefault("aws_" + kind, {})
        if key in bucket:
            raise ValueError("Duplicate resource")
        bucket[key] = args
        if trace is not None:
            trace("aws_" + kind, key)
        return ref(kind, key)

    vpc, igw, eigw = vpc_module.configure(s, add)
    subnets, ids, apps = subnet.configure(s, add, vpc)
    tables, route = routing.configure(s, add, vpc, subnets, igw, eigw)
    nacl.configure(s, add, vpc, ids)
    firewall.configure(s, add, vpc, ids)
    nat.configure(s, add, subnets, route)
    sg = security_group.factory(s, add, vpc)
    endpoints.configure(s, add, vpc, tables, apps, sg)
    peering.configure(s, add, vpc, route)
    tgw = transit_gateway.configure(s, add, vpc, apps)
    vpn.configure(s, add, tgw, route)
    transit_gateway.explicit_vpn_policy(s, add, tgw)
    direct_connect.configure(s, add, tgw)
    route53.configure(s, add, vpc, apps, sg)
    listener.configure(s, add, vpc, apps, sg)
    waf.configure(s, add)
    flow_logs.configure(s, add, vpc)
    pool.configure(s, add)
    advanced(s, add, sg, apps, vpc)
    doc = {
        "terraform": {
            "required_version": ">= 1.6.0",
            "required_providers": {
                "aws": {"source": "hashicorp/aws", "version": "= 6.75.0"}
            },
        },
        "provider": {
            "aws": {
                "region": s.region,
                "allowed_account_ids": [s.account],
                "default_tags": [
                    {"tags": {"ManagedBy": "NetOpsPilot", "Project": s.name}}
                ],
            }
        },
        "resource": resources,
        "output": {
            "vpc_id": {"value": vpc},
            "subnets": {"value": subnets},
            "route_tables": {"value": tables},
        },
    }
    warnings = [
        "Review costs, quotas, remote routes and state protection before planning."
    ]
    if s.client_vpn:
        warnings.append(
            "All authenticated certificate holders receive app-subnet authorisation. Review trust and revocation."
        )
    if s.accelerator or s.cdn_origin:
        warnings.append("Edge resources start disabled but may still incur charges.")
    if s.nat == "single":
        warnings.append("Single NAT creates cross-AZ traffic and a failure domain.")
    if s.firewall:
        warnings.append(
            "Inspection only. Supply and test blocking rules before enforcement."
        )
    if s.waf:
        warnings.append("WAF runs in count mode.")
    if s.balancer != "none":
        warnings.append(
            "Internal load balancer. Verify targets, security groups and backend encryption."
        )
    if s.vpn:
        warnings.append(
            "VPN state contains sensitive tunnel material. Configure customer BGP separately."
        )
    if s.transit_policy == "explicit_vpn":
        warnings.append("Explicit TGW route policy controls workload-side IPv4 forwarding only. Verify VPN BGP, return routing and security policy independently.")
    if s.peer:
        warnings.append("Add the return route on the peer VPC.")
    return {
        "terraform": doc,
        "warnings": warnings,
        "count": sum(map(len, resources.values())),
        "sha256": sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest(),
    }
