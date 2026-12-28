"""Review exact, normalized IPv4 security group rules against a compiled design.

Review-only: no AWS calls, policy equivalence, reachability or Terraform plan.
"""

from ipaddress import IPv4Network
import re

from .compiler import build
from .import_review import _snapshot, _valid_id

_GROUP_REF = re.compile(r"\$\{(aws_security_group\.[A-Za-z0-9_]+)\.id\}")


def _rule(direction, protocol, start, end, cidr):
    if direction not in ("ingress", "egress") or protocol not in ("tcp", "udp", "all"):
        raise ValueError("Expected IPv4 TCP, UDP or all-protocol rule")
    if protocol == "all":
        if start is not None or end is not None:
            raise ValueError("All-protocol rule must use null ports")
    elif (type(start) is not int or type(end) is not int
          or not 0 <= start <= end <= 65535):
        raise ValueError("Invalid TCP/UDP port range")
    if not isinstance(cidr, str) or "/" not in cidr:
        raise ValueError("Expected canonical IPv4 CIDR")
    try:
        canonical = str(IPv4Network(cidr, strict=True))
    except ValueError:
        raise ValueError("Expected canonical IPv4 CIDR") from None
    if canonical != cidr:
        raise ValueError("Expected canonical IPv4 CIDR")
    return direction, protocol, start, end, canonical


def _observed(spec, discovery, snapshot):
    discovered, vpc = _snapshot(spec, discovery)
    scope = {"account": spec.account, "region": spec.region, "vpc": vpc}
    if (not isinstance(snapshot, dict)
            or type(snapshot.get("schema_version")) is not int
            or snapshot["schema_version"] != 1
            or any(snapshot.get(k) != v for k, v in scope.items())):
        raise ValueError("Security group snapshot version or scope mismatch")
    if snapshot.get("coverage") != "complete_ipv4_tcp_udp_all":
        raise ValueError("Snapshot must declare complete IPv4 TCP, UDP and all-protocol coverage")
    groups = snapshot.get("security_groups")
    if not isinstance(groups, list):
        raise ValueError("Expected security group records")
    observed = {}
    for group in groups:
        if not isinstance(group, dict):
            raise ValueError("Invalid security group record")
        gid = group.get("id")
        if (not _valid_id("aws_security_group", gid)
                or gid not in discovered["aws_security_group"] or gid in observed):
            raise ValueError("Security group ID duplicated or outside discovery")
        if group.get("owner_id") != spec.account or group.get("vpc_id") != vpc:
            raise ValueError("Security group owner or VPC mismatch")
        rows = group.get("rules")
        excluded = group.get("out_of_scope_rule_count")
        if not isinstance(rows, list) or type(excluded) is not int or excluded < 0:
            raise ValueError("Expected complete rules and an explicit out-of-scope rule count")
        rules = set()
        for row in rows:
            if (not isinstance(row, dict) or any(k not in row for k in
                    ("direction", "protocol", "from_port", "to_port", "cidr"))):
                raise ValueError("Invalid normalized security group rule")
            rule = _rule(row["direction"], row["protocol"], row["from_port"],
                         row["to_port"], row["cidr"])
            if rule in rules:
                raise ValueError("Duplicate normalized security group rule")
            rules.add(rule)
        observed[gid] = (rules, excluded)
    if set(observed) != discovered["aws_security_group"]:
        raise ValueError("Snapshot must include every discovered security group")
    return scope, discovered, observed


def _expected(design):
    resources = design["terraform"]["resource"]
    groups = {f"aws_security_group.{key}": {}
              for key in resources.get("aws_security_group", {})}
    # If the compiler gains new rule types, fail closed instead of silently
    # treating those rules as absent or giving misleading MATCH findings.
    if any(resources.get(kind) for kind in
           ("aws_vpc_security_group_ingress_rule", "aws_vpc_security_group_egress_rule")):
        raise ValueError("Review does not support the compiled standalone VPC rule type")
    for group in resources.get("aws_security_group", {}).values():
        if "ingress" in group or "egress" in group:
            raise ValueError("Review does not support inline compiled security group rules")
    for key, settings in resources.get("aws_security_group_rule", {}).items():
        ref = _GROUP_REF.fullmatch(settings.get("security_group_id", ""))
        cidrs = settings.get("cidr_blocks")
        if (not ref or ref.group(1) not in groups or not isinstance(cidrs, list)
                or not cidrs or any(k in settings for k in
                    ("ipv6_cidr_blocks", "prefix_list_ids", "source_security_group_id", "self"))):
            raise ValueError("Unsupported compiled security group rule")
        group = groups[ref.group(1)]
        for cidr in cidrs:
            rule = _rule(settings.get("type"), settings.get("protocol"),
                         settings.get("from_port"), settings.get("to_port"), cidr)
            group.setdefault(rule, []).append(f"aws_security_group_rule.{key}")
    return groups


def _covers(observed, expected):
    """Does an extra rule contain an entire intended tuple, not policy equivalence?"""
    direction, protocol, start, end, cidr = observed
    edirection, eprotocol, estart, eend, ecidr = expected
    return (direction == edirection
            and (protocol == "all" or (protocol == eprotocol and start <= estart and end >= eend))
            and IPv4Network(ecidr).subnet_of(IPv4Network(cidr)))


def review_security_groups(spec, discovery, snapshot, mapping):
    """Report exact tuple differences, broad extras, and coverage omissions."""
    scope, discovered, observed = _observed(spec, discovery, snapshot)
    design = build(spec)
    groups = _expected(design)
    expected_types = {f"{kind}.{key}": kind
                      for kind, bucket in design["terraform"]["resource"].items()
                      for key in bucket}
    if not isinstance(mapping, dict) or mapping.get("aws_vpc.main") != scope["vpc"]:
        raise ValueError("Explicit mapping must anchor the discovered VPC")
    used = set()
    for address, rid in mapping.items():
        kind = expected_types.get(address)
        if (kind not in discovered or not _valid_id(kind, rid)
                or rid not in discovered[kind] or rid in used):
            raise ValueError("Mapping address/ID invalid, duplicated or outside discovery")
        used.add(rid)
    if not any(address in groups for address in mapping):
        raise ValueError("Map at least one compiled security group")

    findings, coverage = [], []
    for address, intended in sorted(groups.items()):
        gid = mapping.get(address)
        if gid is None:
            continue
        actual, excluded = observed[gid]
        coverage.append({"address": address, "id": gid, "out_of_scope_rule_count": excluded})
        for rule in sorted(set(intended) | actual):
            direction, protocol, start, end, cidr = rule
            status = ("MATCH" if rule in intended and rule in actual
                      else "MISSING" if rule in intended else "UNEXPECTED")
            covers = [
                {"direction": e[0], "protocol": e[1], "from_port": e[2],
                 "to_port": e[3], "cidr": e[4], "expected_rules": sorted(intended[e])}
                for e in sorted(intended) if status == "UNEXPECTED" and _covers(rule, e)
            ]
            findings.append({
                "address": address, "id": gid, "direction": direction, "protocol": protocol,
                "from_port": start, "to_port": end, "cidr": cidr, "status": status,
                "expected_rules": sorted(intended.get(rule, [])),
                "public_ipv4": cidr == "0.0.0.0/0",
                "covers_intended_tuples": covers,
            })
    return {
        "review_only": True, "status": "REVIEW_REQUIRED", "scope": scope,
        "design_sha256": design["sha256"],
        "summary": {status: sum(row["status"] == status for row in findings)
                    for status in ("MATCH", "MISSING", "UNEXPECTED")},
        "mapped_group_coverage": coverage,
        "rules": findings,
        "unmapped_design_groups": sorted(set(groups) - set(mapping)),
        "unmapped_observed_groups": sorted(set(observed) - used),
        "limitations": [
            "Operator-normalized snapshot; identity, scope, coverage and freshness are not independently verified.",
            "Only IPv4 CIDR TCP, UDP and all-protocol tuples are compared; IPv6, ICMP, prefix lists and group references are counted but not evaluated.",
            "Exact tuple comparison is not semantic equivalence: equivalent split/summarized rules can differ. Extra rules covering intended tuples are not authorization.",
            "Public IPv4 flag marks a 0.0.0.0/0 tuple, not effective exposure; other groups, ENI attachments, routing and NACLs are not evaluated.",
            "No AWS calls, Terraform state, plan, recommendations to delete rules or writes.",
        ],
    }
