"""Offline review of ordered network ACL rules and subnet associations.

A snapshot is operator-normalized evidence, not a live policy or connectivity test.
"""

from ipaddress import ip_network
import re

from .compiler import build
from .import_review import _snapshot, _valid_id

_REF = re.compile(r"\$\{(aws_(?:network_acl|subnet)\.[A-Za-z0-9_]+)\.id\}")
_DYNAMIC_V6 = "${aws_vpc.main.ipv6_cidr_block}"
_FIELDS = ("direction", "number", "action", "protocol", "cidr", "from_port",
           "to_port", "icmp_type", "icmp_code")


def _rule(row, *, compiled=False):
    if not isinstance(row, dict) or not all(key in row for key in _FIELDS):
        raise ValueError("Expected a complete normalized ACL rule")
    rule = {key: row[key] for key in _FIELDS}
    direction, number, action, proto, cidr, start, end, kind, code = rule.values()
    if (direction not in ("ingress", "egress") or type(number) is not int
            or not 1 <= number <= 32766 or action not in ("allow", "deny")):
        raise ValueError("Invalid ACL direction, rule number or action")
    if type(proto) is not int or not -1 <= proto <= 255:
        raise ValueError("Expected ACL protocol number -1 through 255")
    if compiled and cidr == _DYNAMIC_V6:
        family = 6
    else:
        if not isinstance(cidr, str) or "/" not in cidr or "%" in cidr:
            raise ValueError("Expected a canonical ACL CIDR")
        try:
            network = ip_network(cidr, strict=True)
        except ValueError:
            raise ValueError("Expected a canonical ACL CIDR") from None
        if str(network) != cidr:
            raise ValueError("Expected a canonical ACL CIDR")
        family = network.version
    if proto in (6, 17):
        if (type(start) is not int or type(end) is not int
                or not 0 <= start <= end <= 65535 or kind is not None or code is not None):
            raise ValueError("Invalid TCP/UDP ACL port range")
    elif (proto, family) in ((1, 4), (58, 6)):
        if (start is not None or end is not None or type(kind) is not int
                or type(code) is not int or not -1 <= kind <= 255 or not -1 <= code <= 255
                or kind == -1 and code != -1):
            raise ValueError("Invalid ICMP ACL type/code")
    elif any(value is not None for value in (start, end, kind, code)):
        raise ValueError("Non-port ACL protocols must have null port/type/code fields")
    return rule


def _slot(rule):
    return rule["direction"], rule["number"]


def _expected(design):
    resources = design["terraform"]["resource"]
    acls = {}
    subnets = {f"aws_subnet.{key}" for key in resources.get("aws_subnet", {})}
    if resources.get("aws_default_network_acl") or resources.get("aws_network_acl_association"):
        raise ValueError("Compiled default ACLs or standalone associations are unsupported")
    assigned = set()
    for key, acl in resources.get("aws_network_acl", {}).items():
        if ("ingress" in acl or "egress" in acl or acl.get("vpc_id") != "${aws_vpc.main.id}"
                or not isinstance(acl.get("subnet_ids"), list)):
            raise ValueError("Unsupported compiled ACL or implicit association")
        refs = set()
        for item in acl["subnet_ids"]:
            match = _REF.fullmatch(item) if isinstance(item, str) else None
            if not match or match.group(1) not in subnets or match.group(1) in assigned:
                raise ValueError("Invalid or duplicate compiled subnet association")
            refs.add(match.group(1))
            assigned.add(match.group(1))
        acls[f"aws_network_acl.{key}"] = (refs, {})
    for key, settings in resources.get("aws_network_acl_rule", {}).items():
        ref = settings.get("network_acl_id")
        match = _REF.fullmatch(ref) if isinstance(ref, str) else None
        if (not match or match.group(1) not in acls or type(settings.get("egress")) is not bool
                or ("cidr_block" in settings) == ("ipv6_cidr_block" in settings)):
            raise ValueError("Unsupported compiled ACL rule reference or CIDR")
        protocol = settings.get("protocol")
        if isinstance(protocol, str) and re.fullmatch(r"-1|[0-9]{1,3}", protocol):
            protocol = int(protocol)
        if type(protocol) is not int:
            raise ValueError("Unsupported compiled ACL protocol")
        row = _rule(dict(direction="egress" if settings["egress"] else "ingress",
                         number=settings.get("rule_number"), action=settings.get("rule_action"),
                         protocol=protocol, cidr=settings.get("cidr_block", settings.get("ipv6_cidr_block")),
                         from_port=settings.get("from_port"), to_port=settings.get("to_port"),
                         icmp_type=settings.get("icmp_type"), icmp_code=settings.get("icmp_code")),
                    compiled=True)
        bucket = acls[match.group(1)][1]
        if _slot(row) in bucket:
            raise ValueError("Duplicate compiled ACL rule number")
        bucket[_slot(row)] = (row, f"aws_network_acl_rule.{key}")
    return acls


def _observed(spec, discovery, snapshot):
    discovered, vpc = _snapshot(spec, discovery)
    scope = {"account": spec.account, "region": spec.region, "vpc": vpc}
    if (not isinstance(snapshot, dict) or type(snapshot.get("schema_version")) is not int
            or snapshot["schema_version"] != 1 or any(snapshot.get(k) != v for k, v in scope.items())):
        raise ValueError("ACL snapshot version or scope mismatch")
    if snapshot.get("coverage") != "complete_explicit_rules_and_subnet_associations":
        raise ValueError("Snapshot must declare complete explicit ACL rules and subnet associations")
    records = snapshot.get("network_acls")
    if not isinstance(records, list):
        raise ValueError("Expected network ACL records")
    acls, assigned, defaults = {}, set(), 0
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Invalid ACL record")
        rid = record.get("id")
        if (not _valid_id("aws_network_acl", rid) or rid not in discovered["aws_network_acl"]
                or rid in acls or record.get("owner_id") != spec.account or record.get("vpc_id") != vpc):
            raise ValueError("ACL ID duplicated or outside discovered scope")
        default, rows, associations = (record.get(k) for k in ("is_default", "rules", "subnet_ids"))
        if type(default) is not bool or not isinstance(rows, list) or not isinstance(associations, list):
            raise ValueError("Expected default flag, explicit rules and subnet IDs")
        defaults += default
        members = set()
        for sid in associations:
            if (not _valid_id("aws_subnet", sid) or sid not in discovered["aws_subnet"] or sid in assigned):
                raise ValueError("Subnet association duplicated or outside discovery")
            assigned.add(sid)
            members.add(sid)
        rules = {}
        for row in rows:
            rule = _rule(row)
            if _slot(rule) in rules:
                raise ValueError("Duplicate ACL rule number within one direction")
            rules[_slot(rule)] = rule
        acls[rid] = (default, members, rules)
    if set(acls) != discovered["aws_network_acl"] or assigned != discovered["aws_subnet"] or defaults != 1:
        raise ValueError("Snapshot must cover every discovered ACL and subnet with exactly one default ACL")
    return scope, discovered, acls


def _covers(earlier, later):
    """Conservative single-rule match-set containment, not policy equivalence."""
    if earlier["direction"] != later["direction"] or earlier["number"] >= later["number"]:
        return False
    a, b = ip_network(earlier["cidr"]), ip_network(later["cidr"])
    if a.version != b.version or not b.subnet_of(a):
        return False
    if earlier["protocol"] == -1:
        return True
    if earlier["protocol"] != later["protocol"]:
        return False
    if earlier["from_port"] is not None:
        return earlier["from_port"] <= later["from_port"] and earlier["to_port"] >= later["to_port"]
    if earlier["icmp_type"] is not None:
        return ((earlier["icmp_type"] == -1 or earlier["icmp_type"] == later["icmp_type"])
                and (earlier["icmp_code"] == -1 or earlier["icmp_code"] == later["icmp_code"]))
    return True


def _status(expected, actual):
    if expected is None:
        return "UNEXPECTED"
    if actual is None:
        return "MISSING"
    if expected["cidr"] == _DYNAMIC_V6:
        # The AWS-assigned prefix is not present in the compiled offline design.
        if ip_network(actual["cidr"]).version == 6 and all(
            expected[key] == actual[key] for key in _FIELDS if key != "cidr"
        ):
            return "UNKNOWN"
        return "DIFFERENT"
    return "MATCH" if expected == actual else "DIFFERENT"


def review_network_acls(spec, discovery, snapshot, mapping):
    """Compare ordered rule slots and explicit subnet associations without AWS calls."""
    scope, discovered, observed = _observed(spec, discovery, snapshot)
    design = build(spec)
    acls = _expected(design)
    types = {f"{kind}.{key}": kind for kind, bucket in design["terraform"]["resource"].items() for key in bucket}
    if not isinstance(mapping, dict) or mapping.get("aws_vpc.main") != scope["vpc"]:
        raise ValueError("Explicit mapping must anchor the discovered VPC")
    reverse = {}
    for address, rid in mapping.items():
        kind = types.get(address)
        if kind not in discovered or not _valid_id(kind, rid) or rid not in discovered[kind] or rid in reverse:
            raise ValueError("Mapping address or ID invalid, duplicated or outside discovery")
        reverse[rid] = address
    if not any(address in acls for address in mapping):
        raise ValueError("Map at least one compiled custom ACL")
    checks, associations, properties, coverage = [], [], [], []
    for address, (subnets, intended) in sorted(acls.items()):
        if address not in mapping:
            continue
        rid = mapping[address]
        default, associated, actual = observed[rid]
        properties.append({"address": address, "id": rid, "field": "is_default", "expected": False,
                           "observed": default, "status": "DIFFERENT" if default else "MATCH"})
        coverage.append({"address": address, "id": rid, "observed_explicit_rules": len(actual)})
        for slot in sorted(set(intended) | set(actual)):
            expected, source = intended.get(slot, (None, None))
            row = actual.get(slot)
            checks.append({"address": address, "id": rid, "direction": slot[0], "number": slot[1],
                           "expected": expected, "expected_rule": source, "observed": row,
                           "status": _status(expected, row),
                           "covering_earlier_observed_rules": [
                               {"number": other["number"], "action": other["action"]}
                               for _, other in sorted(actual.items()) if row and _covers(other, row)]})
        for subnet in sorted(subnets | {reverse[s] for s in associated if s in reverse}):
            sid = mapping.get(subnet)
            status = ("UNKNOWN" if sid is None else "MATCH" if subnet in subnets and sid in associated
                      else "MISSING" if subnet in subnets else "UNEXPECTED")
            associations.append({"address": address, "id": rid, "subnet_address": subnet,
                                 "subnet_id": sid, "status": status})
        for sid in sorted(associated - set(reverse)):
            associations.append({"address": address, "id": rid, "subnet_address": None,
                                 "subnet_id": sid, "status": "UNKNOWN"})
    statuses = ("MATCH", "DIFFERENT", "MISSING", "UNEXPECTED", "UNKNOWN")
    return {"review_only": True, "status": "REVIEW_REQUIRED", "scope": scope,
            "design_sha256": design["sha256"],
            "summary": {name: {status: sum(row["status"] == status for row in data) for status in statuses}
                        for name, data in (("rules", checks), ("associations", associations), ("properties", properties))},
            "rules": checks, "associations": associations, "properties": properties,
            "mapped_acl_coverage": coverage,
            "unmapped_design_acls": sorted(set(acls) - set(mapping)),
            "unmapped_observed_acls": sorted(set(observed) - set(reverse)),
            "limitations": [
                "Operator-normalized snapshot; identity, coverage and freshness are not independently verified.",
                "Only explicit numbered rules are compared; AWS immutable terminal deny entries are excluded.",
                "A generated AWS-assigned IPv6 CIDR is UNKNOWN until independently resolved; unmapped associations are UNKNOWN.",
                "Earlier-rule containment hints are single-rule comparisons, not full policy equivalence or actual traffic ordering verification.",
                "NACLs are stateless; return traffic, security groups, route paths and AWS service-specific exceptions are not evaluated.",
                "No AWS calls, Terraform state, plan, authorization to change rules or writes.",
            ]}
