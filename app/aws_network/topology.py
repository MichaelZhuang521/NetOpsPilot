"""Offline topology and route-table analysis for compiled AWS designs.

Edges describe Terraform references, not packet flow. Route lookups describe
only the configured VPC forwarding decision, not end-to-end reachability.
"""
from collections import defaultdict
from ipaddress import ip_address, ip_network
import json
import re

from .compiler import build

_REF = re.compile(r"\b(aws_[a-z0-9_]+\.[a-zA-Z0-9_]+)\b")
TARGETS = (
    "gateway_id", "egress_only_gateway_id", "nat_gateway_id",
    "vpc_endpoint_id", "transit_gateway_id", "vpc_peering_connection_id",
    "network_interface_id", "instance_id", "local_gateway_id",
    "carrier_gateway_id", "core_network_arn",
)
NETWORK_TYPES = frozenset({
    "aws_vpc", "aws_subnet", "aws_internet_gateway",
    "aws_egress_only_internet_gateway", "aws_route_table",
    "aws_route_table_association", "aws_route", "aws_nat_gateway",
    "aws_vpc_endpoint", "aws_ec2_transit_gateway",
    "aws_ec2_transit_gateway_route_table", "aws_ec2_transit_gateway_route_table_association",
    "aws_ec2_transit_gateway_route_table_propagation", "aws_ec2_transit_gateway_route",
    "aws_ec2_transit_gateway_vpc_attachment", "aws_vpc_peering_connection",
    "aws_customer_gateway", "aws_vpn_connection", "aws_dx_gateway_association",
    "aws_networkfirewall_firewall", "aws_ec2_client_vpn_endpoint",
    "aws_ec2_client_vpn_network_association", "aws_networkmanager_vpc_attachment",
})


def _references(value):
    """Find addresses inside generated expressions and explicit dependencies."""
    if isinstance(value, str):
        if "${" in value:
            yield from _REF.findall(value)
        elif _REF.fullmatch(value):
            yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _references(child)
    elif isinstance(value, list):
        for child in value:
            yield from _references(child)


def topology(spec):
    resources = build(spec)["terraform"]["resource"]
    blocks = {f"{kind}.{key}": value for kind, bucket in resources.items()
              for key, value in bucket.items()}
    nodes = []
    edges = []
    for address, block in sorted(blocks.items()):
        kind, name = address.split(".", 1)
        item = {"address": address, "type": kind, "name": name}
        for field in ("cidr_block", "availability_zone"):
            if field in block:
                item[field] = block[field]
        nodes.append(item)
        by_target = defaultdict(set)
        for attribute, value in block.items():
            for target in _references(value):
                if target in blocks and target != address:
                    by_target[target].add(attribute)
        edges.extend(
            {"source": address, "target": target, "attributes": sorted(attributes)}
            for target, attributes in sorted(by_target.items())
        )
    return {
        "kind": "terraform_dependency_graph",
        "nodes": nodes, "edges": edges,
        "limitations": [
            "Edges show references, not live network connectivity or packet direction.",
            "External IDs and provider-created resources are not graph nodes.",
        ],
    }


def to_dot(graph, *, network_only=True):
    """Return deterministic Graphviz DOT, quoting labels to prevent injection."""
    nodes = [n for n in graph["nodes"]
             if not network_only or n["type"] in NETWORK_TYPES]
    allowed = {n["address"] for n in nodes}
    quote = json.dumps
    lines = ['digraph network {', 'rankdir=LR;',
             'node [shape=box style=rounded fontsize=10];',
             'edge [color="#64748b"];']
    for node in nodes:
        label = node["address"]
        if "cidr_block" in node:
            label += "\n" + node["cidr_block"]
        lines.append(f'{quote(node["address"])} [label={quote(label)}];')
    for edge in graph["edges"]:
        if edge["source"] in allowed and edge["target"] in allowed:
            lines.append(f'{quote(edge["source"])} -> {quote(edge["target"])};')
    return "\n".join(lines + ["}"])


def route_table(spec):
    """Return a normalized inventory with an implicit VPC-local IPv4 route."""
    resources = build(spec)["terraform"]["resource"]
    rows = []
    for key in sorted(resources["aws_subnet"]):
        rows.append(dict(
            subnet=key, route_table=f"aws_route_table.{key}", route="implicit_local",
            destination=spec.cidr, target_kind="local", target="local",
        ))
    associations = {}
    for key, assoc in resources["aws_route_table_association"].items():
        subnet = next(_references(assoc["subnet_id"])).split(".", 1)[1]
        table = next(_references(assoc["route_table_id"]))
        associations[table] = subnet
    for key, route in sorted(resources["aws_route"].items()):
        table = next(_references(route["route_table_id"]))
        destination = route.get("destination_cidr_block") or route.get(
            "destination_ipv6_cidr_block"
        )
        if not destination or table not in associations:
            continue
        targets = [field for field in TARGETS if field in route]
        if len(targets) != 1:
            raise ValueError(f"Unsupported route target: {key}")
        field = targets[0]
        rows.append(dict(
            subnet=associations[table], route_table=table, route=f"aws_route.{key}",
            destination=destination, target_kind=field, target=route[field],
        ))
    return sorted(rows, key=lambda r: (r["subnet"], r["destination"], r["route"]))


def lookup(spec, subnet, destination):
    """Perform longest-prefix matching on known routes, including IPv4 local."""
    address = ip_address(destination)
    rows = route_table(spec)
    if subnet not in {r["subnet"] for r in rows}:
        raise ValueError("Unknown source subnet")
    matches = []
    for row in rows:
        if row["subnet"] != subnet:
            continue
        network = ip_network(row["destination"])
        if network.version == address.version and address in network:
            matches.append((network.prefixlen, row))
    matches.sort(key=lambda item: (-item[0], item[1]["route"]))
    candidates = [row for _, row in matches]
    selected = candidates[0] if candidates else None
    ambiguous = len(matches) > 1 and matches[0][0] == matches[1][0]
    limitations = [
        "This is a static VPC route lookup, not a reachability guarantee.",
        "Security groups, NACLs, firewall policy, prefix-list routes, live BGP, "
        "remote routes and resource status are not evaluated.",
    ]
    if address.version == 6:
        limitations.append("AWS-assigned IPv6 local subnet prefixes are unknown before deployment.")
    return {
        "subnet": subnet, "destination": str(address),
        "status": "ambiguous" if ambiguous else "route_found" if selected else "no_known_route",
        "selected": None if ambiguous else selected, "candidates": candidates,
        "limitations": limitations,
    }
