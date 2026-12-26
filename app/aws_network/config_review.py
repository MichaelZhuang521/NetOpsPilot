"""Offline comparison of explicitly mapped VPC/subnet attributes.

The normalized snapshot is operator-supplied evidence, not a claim of live
discovery or Terraform drift. Never infer identity from matching attributes.
"""

from ipaddress import IPv4Network

from .compiler import build
from .import_review import _snapshot, _valid_id

# Compare only literal settings explicitly configured by the compiler.
FIELDS = {
    "aws_vpc": ("cidr_block", "enable_dns_support", "enable_dns_hostnames"),
    "aws_subnet": (
        "cidr_block", "availability_zone", "map_public_ip_on_launch",
        "assign_ipv6_address_on_creation",
    ),
}


def _normalize(field, value, region):
    if field == "cidr_block":
        if not isinstance(value, str) or "/" not in value:
            raise ValueError("Expected an IPv4 CIDR attribute")
        try:
            return str(IPv4Network(value, strict=True))
        except ValueError:
            raise ValueError("Expected a canonical IPv4 CIDR attribute") from None
    if field == "availability_zone":
        if (not isinstance(value, str) or not value.startswith(region)
                or len(value) != len(region) + 1 or value[-1] not in "abcdefghijklmnopqrstuvwxyz"):
            raise ValueError("Expected a standard availability zone in the selected region")
        return value
    if type(value) is not bool:
        raise ValueError("Expected a boolean attribute")
    return value


def review_configuration(spec, discovery, attributes, mapping):
    """Return a deterministic field comparison without provider calls or writes."""
    discovered, vpc_id = _snapshot(spec, discovery)
    scope = {"account": spec.account, "region": spec.region, "vpc": vpc_id}
    if (not isinstance(attributes, dict)
            or type(attributes.get("schema_version")) is not int
            or attributes["schema_version"] != 1
            or any(attributes.get(k) != v for k, v in scope.items())):
        raise ValueError("Attribute snapshot version or scope mismatch")
    rows = attributes.get("resources")
    if not isinstance(rows, dict) or set(rows) != set(FIELDS):
        raise ValueError("Attribute snapshot requires VPC and subnet categories")
    observed = {}
    for kind, fields in FIELDS.items():
        bucket = rows[kind]
        if not isinstance(bucket, list):
            raise ValueError("Expected a list of attribute records")
        seen = set()
        for row in bucket:
            if not isinstance(row, dict):
                raise ValueError("Invalid attribute record")
            rid = row.get("id")
            if not _valid_id(kind, rid) or rid not in discovered[kind] or rid in seen:
                raise ValueError("Attribute ID missing, duplicated or outside discovery")
            if row.get("owner_id") != spec.account or row.get("vpc_id") != vpc_id:
                raise ValueError("Attribute resource owner or VPC mismatch")
            seen.add(rid)
            # Missing or null values are unknown, not defaults. Ignore all
            # unrelated input fields; do not copy tags or raw records.
            observed[rid] = {
                field: _normalize(field, row[field], spec.region)
                for field in fields if field in row and row[field] is not None
            }
        if seen != discovered[kind]:
            raise ValueError("Attribute snapshot does not cover all discovered IDs")

    design = build(spec)
    expected = {
        f"{kind}.{key}": (kind, settings)
        for kind, bucket in design["terraform"]["resource"].items()
        for key, settings in bucket.items()
    }
    if not isinstance(mapping, dict) or mapping.get("aws_vpc.main") != vpc_id:
        raise ValueError("Explicit mapping must anchor the discovered VPC")
    used, skipped, checks = set(), [], []
    for address, rid in sorted(mapping.items()):
        if address not in expected:
            raise ValueError("Mapping address is absent from the compiled design")
        kind, settings = expected[address]
        if kind not in discovered or not _valid_id(kind, rid) or rid not in discovered[kind]:
            raise ValueError("Mapping ID is outside its discovery category")
        if rid in used:
            raise ValueError("Duplicate mapped ID")
        used.add(rid)
        if kind not in FIELDS:
            skipped.append(address)
            continue
        for field in FIELDS[kind]:
            if field not in settings:
                continue  # no explicit intent (e.g. IPv6 assignment on IPv4 design)
            intent = _normalize(field, settings[field], spec.region)
            actual = observed[rid].get(field)
            status = "UNKNOWN" if actual is None else "MATCH" if actual == intent else "DIFFERENT"
            checks.append({"address": address, "id": rid, "field": field,
                           "expected": intent, "observed": actual, "status": status})

    return {
        "review_only": True,
        "status": "REVIEW_REQUIRED",
        "scope": scope,
        "design_sha256": design["sha256"],
        "summary": {status: sum(c["status"] == status for c in checks)
                    for status in ("MATCH", "DIFFERENT", "UNKNOWN")},
        "checks": checks,
        "unmapped_design_addresses": sorted(a for a, (k, _) in expected.items()
                                            if k in FIELDS and a not in mapping),
        "unmapped_observed_ids": sorted(set(observed) - used),
        "mapped_but_unsupported_addresses": skipped,
        "limitations": [
            "Operator-supplied snapshot; no independent verification of identity, ownership or freshness.",
            "Only explicit primary IPv4 CIDR, DNS flags, standard subnet AZ and address assignment flags are compared.",
            "No secondary or IPv6 CIDRs, routes, security controls, tags, state or replacement semantics are evaluated.",
            "No Terraform plan, commands, AWS calls or writes are produced.",
        ],
    }
