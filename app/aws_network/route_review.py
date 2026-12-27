"""Compare a compiled VPC IPv4 routing design with a normalized local snapshot.

No route discovery, reachability simulation, Terraform plan or writes occur.
Explicit resource ID mappings are the only source of intended target identity.
"""

from ipaddress import IPv4Network
import re

from .compiler import build
from .import_review import _snapshot, _valid_id
from .topology import route_table

_ID = re.compile(r"(?:igw|vgw|nat|vpce|tgw|pcx|eni|i|lgw|cagw)-[0-9a-f]{8}(?:[0-9a-f]{9})?")
_REF = re.compile(r"\$\{(aws_[a-z0-9_]+\.[A-Za-z0-9_]+)\.id\}")


def _ipv4(value):
    if not isinstance(value, str) or "/" not in value:
        raise ValueError("Expected canonical IPv4 route destination")
    try:
        canonical = str(IPv4Network(value, strict=True))
    except ValueError:
        raise ValueError("Expected canonical IPv4 route destination") from None
    if canonical != value:
        raise ValueError("Expected canonical IPv4 route destination")
    return canonical


def _observed_tables(spec, discovery, snapshot):
    discovered, vpc = _snapshot(spec, discovery)
    scope = {"account": spec.account, "region": spec.region, "vpc": vpc}
    if (not isinstance(snapshot, dict)
            or type(snapshot.get("schema_version")) is not int
            or snapshot["schema_version"] != 1
            or any(snapshot.get(k) != v for k, v in scope.items())):
        raise ValueError("Route snapshot version or scope mismatch")
    if snapshot.get("coverage") != "complete_ipv4":
        raise ValueError("Route snapshot must declare complete IPv4 coverage")
    records = snapshot.get("route_tables")
    if not isinstance(records, list):
        raise ValueError("Expected route table records")
    tables, explicit, mains = {}, {}, []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Invalid route table record")
        rid = record.get("id")
        if not _valid_id("aws_route_table", rid) or rid not in discovered["aws_route_table"] or rid in tables:
            raise ValueError("Route table ID duplicated or outside discovery")
        if record.get("owner_id") != spec.account or record.get("vpc_id") != vpc:
            raise ValueError("Route table owner or VPC mismatch")
        if type(record.get("main")) is not bool:
            raise ValueError("Expected explicit main route table flag")
        if record["main"]:
            mains.append(rid)
        subnets = record.get("explicit_subnet_ids")
        if not isinstance(subnets, list):
            raise ValueError("Expected complete explicit subnet association list")
        for subnet in subnets:
            if (not _valid_id("aws_subnet", subnet)
                    or subnet not in discovered["aws_subnet"] or subnet in explicit):
                raise ValueError("Subnet association duplicated or outside discovery")
            explicit[subnet] = rid
        raw_routes = record.get("routes")
        if not isinstance(raw_routes, list):
            raise ValueError("Expected complete IPv4 route list")
        routes = {}
        for raw in raw_routes:
            if not isinstance(raw, dict):
                raise ValueError("Invalid route record")
            destination = _ipv4(raw.get("destination"))
            if destination in routes:
                raise ValueError("Duplicate IPv4 destination in route table")
            state, origin, target = raw.get("state"), raw.get("origin"), raw.get("target")
            if state not in ("active", "blackhole") or origin not in ("static", "local", "propagated"):
                raise ValueError("Unknown route state or origin")
            # Null target is allowed for missing/unsupported identity; it is never a match.
            if target is not None and (
                not isinstance(target, str) or (target != "local" and not _ID.fullmatch(target))
            ):
                raise ValueError("Invalid route target ID")
            routes[destination] = {"target": target, "state": state, "origin": origin}
        tables[rid] = routes
    if set(tables) != discovered["aws_route_table"] or len(mains) != 1:
        raise ValueError("Snapshot requires all discovered route tables and exactly one main table")
    return scope, discovered, tables, explicit, mains[0]


def review_routes(spec, discovery, snapshot, mapping):
    """Audit explicit subnet associations and destination/target/state differences."""
    scope, discovered, observed, explicit, main = _observed_tables(spec, discovery, snapshot)
    design = build(spec)
    resources = design["terraform"]["resource"]
    expected = {f"{kind}.{key}": kind for kind, group in resources.items() for key in group}
    if not isinstance(mapping, dict) or mapping.get("aws_vpc.main") != scope["vpc"]:
        raise ValueError("Explicit mapping must anchor the discovered VPC")
    used = set()
    for address, rid in mapping.items():
        kind = expected.get(address)
        if (kind not in discovered or not _valid_id(kind, rid)
                or rid not in discovered[kind] or rid in used):
            raise ValueError("Mapped address/ID invalid, duplicated or outside discovery")
        used.add(rid)
    if not any(expected[a] == "aws_route_table" for a in mapping):
        raise ValueError("Map at least one compiled route table")

    associations = []
    for key in sorted(resources["aws_subnet"]):
        addr, table = f"aws_subnet.{key}", f"aws_route_table.{key}"
        subnet_id, intended = mapping.get(addr), mapping.get(table)
        if subnet_id is None:
            continue
        effective = explicit.get(subnet_id, main)
        mode = "explicit" if subnet_id in explicit else "implicit_main"
        result = ("UNKNOWN" if intended is None else
                  "MATCH" if effective == intended and mode == "explicit" else "DIFFERENT")
        associations.append({"subnet": addr, "id": subnet_id, "expected_table": table,
                             "expected_id": intended, "observed_id": effective,
                             "association": mode, "status": result})

    checks, skipped = [], []
    by_table = {}
    for row in route_table(spec):
        if ":" in row["destination"]:
            continue
        rows = by_table.setdefault(row["route_table"], {})
        destination = _ipv4(row["destination"])
        if destination in rows:
            raise ValueError("Duplicate compiled IPv4 route destination")
        rows[destination] = row
    for table, intended_routes in sorted(by_table.items()):
        rid = mapping.get(table)
        if rid is None:
            continue
        actual_routes = observed[rid]
        for destination, row in sorted(intended_routes.items()):
            local = row["target_kind"] == "local"
            ref = _REF.fullmatch(row["target"])
            intended_id = "local" if local else mapping.get(ref.group(1)) if ref else None
            actual = actual_routes.get(destination)
            if actual is None:
                status = "MISSING"
            elif actual["state"] == "blackhole":
                status = "BLACKHOLE"
            elif actual["origin"] != ("local" if local else "static"):
                status = "DIFFERENT"
            elif intended_id is None or actual["target"] is None:
                status = "UNKNOWN"
            else:
                status = "MATCH" if actual["target"] == intended_id else "DIFFERENT"
            checks.append({"table": table, "id": rid, "destination": destination,
                           "expected_route": row["route"], "expected_target": intended_id,
                           "observed": actual, "status": status})
        for destination in sorted(set(actual_routes) - set(intended_routes)):
            actual = actual_routes[destination]
            entry = {"table": table, "id": rid, "destination": destination,
                     "expected_route": None, "expected_target": None, "observed": actual}
            if actual["origin"] == "static":
                checks.append(dict(entry, status="UNEXPECTED"))
            else:
                skipped.append(entry)

    return {
        "review_only": True,
        "status": "REVIEW_REQUIRED",
        "scope": scope,
        "design_sha256": design["sha256"],
        "route_summary": {status: sum(r["status"] == status for r in checks)
                          for status in ("MATCH", "DIFFERENT", "MISSING", "BLACKHOLE", "UNKNOWN", "UNEXPECTED")},
        "association_summary": {status: sum(r["status"] == status for r in associations)
                                for status in ("MATCH", "DIFFERENT", "UNKNOWN")},
        "associations": associations,
        "routes": checks,
        "out_of_scope_observed_routes": skipped,
        "unmapped_design_tables": sorted(a for a, kind in expected.items()
                                         if kind == "aws_route_table" and a not in mapping),
        "unmapped_design_subnets": sorted(a for a, kind in expected.items()
                                          if kind == "aws_subnet" and a not in mapping),
        "unmapped_observed_tables": sorted(set(observed) - used),
        "unmapped_observed_subnets": sorted(discovered["aws_subnet"] - used),
        "limitations": [
            "Operator-normalized snapshot; scope, coverage and freshness are not independently verified.",
            "Only VPC IPv4 CIDR routes and subnet associations are compared; IPv6, prefix lists, gateway associations and TGW forwarding are excluded.",
            "Unmapped or dynamic target expressions remain UNKNOWN; additional local and propagated routes are listed separately.",
            "No security group, NACL, BGP, live connectivity, Terraform state, plan or changes are evaluated.",
        ],
    }
