"""Offline review of the explicit IPv4 Transit Gateway VPN design.

The caller supplies a normalized snapshot and exact identity mappings. No
network requests, route discovery, Terraform plan or changes are performed.
"""

from ipaddress import IPv4Network
import re

from .compiler import build

_TGW = "aws_ec2_transit_gateway.main"
_VPC = "aws_ec2_transit_gateway_vpc_attachment.main"
_VPN = "aws_vpn_connection.main.transit_gateway_attachment_id"
_TABLE = "aws_ec2_transit_gateway_route_table."


def _id(value, prefix):
    return isinstance(value, str) and re.fullmatch(
        prefix + r"-(?:[0-9a-f]{8}|[0-9a-f]{17})", value) is not None


def _cidr(value):
    if not isinstance(value, str) or "/" not in value:
        raise ValueError("Expected canonical IPv4 route prefix")
    try:
        parsed = IPv4Network(value, strict=True)
    except ValueError:
        raise ValueError("Expected canonical IPv4 route prefix") from None
    if str(parsed) != value:
        raise ValueError("Expected canonical IPv4 route prefix")
    return str(parsed)


def _snapshot(spec, snapshot):
    if (not isinstance(snapshot, dict)
            or type(snapshot.get("schema_version")) is not int
            or snapshot["schema_version"] != 1
            or snapshot.get("coverage") != "complete_ipv4"
            or snapshot.get("account") != spec.account
            or snapshot.get("region") != spec.region):
        raise ValueError("Transit gateway snapshot scope, version or coverage mismatch")
    tgw = snapshot.get("transit_gateway_id")
    if not _id(tgw, "tgw"):
        raise ValueError("Invalid transit gateway ID")
    flags = ("default_association", "default_propagation")
    if any(type(snapshot.get(flag)) is not bool for flag in flags):
        raise ValueError("Expected explicit default association and propagation booleans")
    attachments, tables = snapshot.get("attachments"), snapshot.get("route_tables")
    if not isinstance(attachments, list) or not isinstance(tables, list):
        raise ValueError("Expected complete attachment and route table lists")

    observed_attachments, observed_tables = {}, {}
    for row in attachments:
        if not isinstance(row, dict):
            raise ValueError("Invalid attachment record")
        aid = row.get("id")
        if (not _id(aid, "tgw-attach") or aid in observed_attachments
                or row.get("transit_gateway_id") != tgw
                or row.get("kind") not in ("vpc", "vpn", "other")
                or "associated_table_id" not in row):
            raise ValueError("Attachment ID, scope, kind or association invalid")
        associated = row["associated_table_id"]
        if associated is not None and not _id(associated, "tgw-rtb"):
            raise ValueError("Invalid associated route table ID")
        observed_attachments[aid] = {
            "kind": row["kind"], "associated_table_id": associated,
        }

    for row in tables:
        if not isinstance(row, dict):
            raise ValueError("Invalid route table record")
        tid = row.get("id")
        if (not _id(tid, "tgw-rtb") or tid in observed_tables
                or row.get("transit_gateway_id") != tgw):
            raise ValueError("Route table ID duplicated or outside transit gateway")
        props, routes = row.get("propagating_attachment_ids"), row.get("routes")
        excluded = row.get("out_of_scope_route_count")
        if (not isinstance(props, list) or not isinstance(routes, list)
                or type(excluded) is not int or excluded < 0):
            raise ValueError("Expected complete propagation and route lists and excluded count")
        if (not all(_id(a, "tgw-attach") and a in observed_attachments for a in props)
                or len(set(props)) != len(props)):
            raise ValueError("Propagation attachment duplicated or outside transit gateway")
        normalized = {}
        for raw in routes:
            if not isinstance(raw, dict) or "attachment_ids" not in raw:
                raise ValueError("Invalid route record")
            destination = _cidr(raw.get("destination"))
            state, origin, targets = raw.get("state"), raw.get("origin"), raw["attachment_ids"]
            if (destination in normalized or state not in ("active", "blackhole")
                    or origin not in ("static", "propagated")
                    or not isinstance(targets, list)
                    or not all(_id(a, "tgw-attach") and a in observed_attachments for a in targets)
                    or len(targets) != len(set(targets))):
                raise ValueError("Invalid or duplicate route destination/state/origin/target")
            # A blackhole may still identify a failed attachment. Preserve that
            # distinction rather than matching it to an intentional null target.
            if state == "active" and not targets:
                raise ValueError("An active route must identify at least one attachment")
            if origin == "static" and len(targets) > 1:
                raise ValueError("A normalized static route cannot have multiple targets")
            normalized[destination] = {
                "state": state, "origin": origin, "attachment_ids": sorted(targets),
            }
        observed_tables[tid] = {"propagations": set(props), "routes": normalized,
                                "out_of_scope_route_count": excluded}

    if any(a["associated_table_id"] is not None and
           a["associated_table_id"] not in observed_tables for a in observed_attachments.values()):
        raise ValueError("Attachment association refers to unknown route table")
    return tgw, observed_attachments, observed_tables


def review_tgw_policy(spec, snapshot, mapping):
    """Compare default flags, attachment association, propagation and IPv4 routes."""
    if spec.transit_policy != "explicit_vpn":
        raise ValueError("Transit gateway review requires the explicit_vpn policy")
    design = build(spec)
    resources = design["terraform"]["resource"]
    tgw, attachments, tables = _snapshot(spec, snapshot)
    expected_keys = {_TGW, _VPC, _VPN, _TABLE + "workload", _TABLE + "onprem"}
    if not isinstance(mapping, dict) or set(mapping) != expected_keys or mapping[_TGW] != tgw:
        raise ValueError("Explicit mapping must identify the gateway, both attachments and both tables")
    vpc, vpn = mapping[_VPC], mapping[_VPN]
    workload, onprem = mapping[_TABLE + "workload"], mapping[_TABLE + "onprem"]
    if (not _id(vpc, "tgw-attach") or not _id(vpn, "tgw-attach")
            or vpc == vpn or attachments.get(vpc, {}).get("kind") != "vpc"
            or attachments.get(vpn, {}).get("kind") != "vpn"):
        raise ValueError("Mapped VPC/VPN identities must be distinct known matching attachment kinds")
    if (not _id(workload, "tgw-rtb") or not _id(onprem, "tgw-rtb")
            or workload == onprem or workload not in tables or onprem not in tables):
        raise ValueError("Mapped route table identities must be distinct known tables")

    settings = resources["aws_ec2_transit_gateway"]["main"]
    expected_flags = {"default_association": settings["default_route_table_association"] == "enable",
                      "default_propagation": settings["default_route_table_propagation"] == "enable"}
    defaults = [{"field": name, "expected": wanted, "observed": snapshot[name],
                 "status": "MATCH" if snapshot[name] == wanted else "DIFFERENT"}
                for name, wanted in sorted(expected_flags.items())]
    # Resolve the compiler's exact references into the explicitly mapped
    # IDs. Fail closed if the compiler adds a different attachment/table.
    attachment_refs = {
        "${aws_ec2_transit_gateway_vpc_attachment.main.id}": vpc,
        "${aws_vpn_connection.main.transit_gateway_attachment_id}": vpn,
    }
    table_refs = {
        "${aws_ec2_transit_gateway_route_table.workload.id}": workload,
        "${aws_ec2_transit_gateway_route_table.onprem.id}": onprem,
    }

    def pair(row):
        aid = attachment_refs.get(row.get("transit_gateway_attachment_id"))
        tid = table_refs.get(row.get("transit_gateway_route_table_id"))
        if aid is None or tid is None:
            raise ValueError("Unsupported compiled transit attachment/table reference")
        return aid, tid

    association_intent = {}
    for row in resources["aws_ec2_transit_gateway_route_table_association"].values():
        aid, tid = pair(row)
        if aid in association_intent:
            raise ValueError("Duplicate compiled transit association")
        association_intent[aid] = tid
    propagation_intent = {workload: set(), onprem: set()}
    for row in resources["aws_ec2_transit_gateway_route_table_propagation"].values():
        aid, tid = pair(row)
        propagation_intent[tid].add(aid)
    if association_intent != {vpc: workload, vpn: onprem} or propagation_intent != {
        workload: set(), onprem: {vpc}
    }:
        raise ValueError("Unsupported compiled explicit VPN association/propagation policy")
    associations = []
    for aid, row in sorted(attachments.items()):
        expected = association_intent.get(aid)
        actual = row["associated_table_id"]
        if aid not in association_intent:
            status = "UNEXPECTED_ATTACHMENT"
        else:
            status = "MATCH" if actual == expected else "MISSING" if actual is None else "DIFFERENT"
        associations.append({"id": aid, "expected_table_id": expected,
                             "observed_table_id": actual, "status": status})
    propagations = []
    for tid, table in sorted(tables.items()):
        expected = propagation_intent.get(tid, set())
        actual = table["propagations"]
        for aid in sorted(actual | expected):
            status = ("MATCH" if aid in expected and aid in actual
                      else "MISSING" if aid in expected else "UNEXPECTED")
            propagations.append({"table_id": tid, "attachment_id": aid, "status": status})

    intended = {workload: {}, onprem: {}}
    for name, route in sorted(resources["aws_ec2_transit_gateway_route"].items()):
        if route.get("transit_gateway_route_table_id") != "${aws_ec2_transit_gateway_route_table.workload.id}":
            raise ValueError("Unsupported explicit transit route table")
        blackhole = route.get("blackhole") is True
        if not blackhole and route.get("transit_gateway_attachment_id") != "${aws_vpn_connection.main.transit_gateway_attachment_id}":
            raise ValueError("Unsupported explicit transit route target")
        intended[workload][_cidr(route["destination_cidr_block"])] = {
            "origin": "static", "state": "blackhole" if blackhole else "active",
            "attachment_ids": [] if blackhole else [vpn],
        }
    # VPC primary CIDR is expected to appear via VPC propagation in the
    # on-prem route table, not as Terraform's managed static route.
    intended[onprem][_cidr(spec.cidr)] = {
        "origin": "propagated", "state": "active", "attachment_ids": [vpc],
    }
    routes = []
    blackhole_shadow_candidates = []
    for tid, table in sorted(tables.items()):
        expected = intended.get(tid, {})
        actual = table["routes"]
        denied = [IPv4Network(prefix) for prefix, row in expected.items()
                  if row["state"] == "blackhole"]
        # A more specific active prefix inside an intended deny prefix is
        # relevant even when the exact blackhole itself matches. No claim is
        # made about intervening even-more-specific routes or reachability.
        for prefix, row in sorted(actual.items()):
            net = IPv4Network(prefix)
            if row["state"] == "active":
                for deny in denied:
                    if net != deny and net.subnet_of(deny):
                        blackhole_shadow_candidates.append({
                            "table_id": tid, "expected_blackhole": str(deny),
                            "active_more_specific_prefix": prefix,
                            "observed": row,
                        })
        for dest in sorted(set(expected) | set(actual)):
            wanted, observed = expected.get(dest), actual.get(dest)
            status = ("MATCH" if wanted == observed else "MISSING" if observed is None
                      else "UNEXPECTED" if wanted is None else "DIFFERENT")
            routes.append({"table_id": tid, "destination": dest, "expected": wanted,
                           "observed": observed, "status": status})
    return {
        "review_only": True, "status": "REVIEW_REQUIRED",
        "scope": {"account": spec.account, "region": spec.region, "transit_gateway_id": tgw},
        "design_sha256": design["sha256"],
        "summary": {key: {status: sum(r["status"] == status for r in rows)
                          for status in sorted({r["status"] for r in rows})}
                    for key, rows in (("defaults", defaults), ("associations", associations),
                                      ("propagations", propagations), ("routes", routes))},
        "defaults": defaults, "associations": associations,
        "propagations": propagations, "routes": routes,
        "blackhole_shadow_candidates": blackhole_shadow_candidates,
        "extra_route_tables": sorted(set(tables) - {workload, onprem}),
        "out_of_scope_route_counts": {tid: table["out_of_scope_route_count"]
                                      for tid, table in sorted(tables.items())},
        "limitations": [
            "Operator-normalized snapshot; identity, scope, freshness and complete coverage are not independently verified.",
            "IPv4 CIDR route entries only; unsupported routes are counted, not evaluated. No IPv6, prefix-list resolution, BGP or tunnel state.",
            "Exact winning-route tuple comparison, not route equivalence or reachability. Multipath targets are compared as a set.",
            "More-specific active prefixes inside intended deny prefixes are candidates for review, not proof of accessible traffic.",
            "Unexpected routes or propagation require investigation; none are instructions to remove resources.",
            "Workload-side transit policy is not a firewall or bidirectional security boundary. No AWS API, Terraform state, plan or writes.",
        ],
    }
