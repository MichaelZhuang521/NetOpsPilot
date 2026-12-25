"""Build an offline, non-executable import review from explicit ID mappings."""

import json
from pathlib import Path
import re

from .compiler import build
from .discovery import READERS

# These resources use a single AWS resource ID; composite IDs are deliberately
# unsupported. No discovery membership or address match proves configuration fit.
PREFIXES = {
    "aws_vpc": "vpc",
    "aws_subnet": "subnet",
    "aws_route_table": "rtb",
    "aws_network_acl": "acl",
    "aws_security_group": "sg",
    "aws_internet_gateway": "igw",
    "aws_nat_gateway": "nat",
    "aws_vpc_endpoint": "vpce",
}


def _valid_id(kind, value):
    return isinstance(value, str) and re.fullmatch(
        PREFIXES[kind] + r"-(?:[0-9a-f]{8}|[0-9a-f]{17})", value
    ) is not None


def _snapshot(spec, snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("Expected a discovery snapshot")
    if snapshot.get("account") != spec.account or snapshot.get("region") != spec.region:
        raise ValueError("Discovery account or region differs from the design")
    vpc = snapshot.get("vpc")
    if not _valid_id("aws_vpc", vpc):
        raise ValueError("Invalid discovery VPC ID")
    resources = snapshot.get("resources")
    if not isinstance(resources, dict) or set(resources) != set(READERS):
        raise ValueError("Discovery snapshot must contain all eight supported resource categories")
    discovered = {}
    for kind, values in resources.items():
        if not isinstance(values, list) or not all(_valid_id(kind, item) for item in values):
            raise ValueError("Invalid discovered resource ID or category")
        if len(values) != len(set(values)):
            raise ValueError("Duplicate discovery ID")
        discovered[kind] = set(values)
    if discovered["aws_vpc"] != {vpc}:
        raise ValueError("Discovery VPC membership mismatch")
    return discovered, vpc


def _state_index(state):
    """Inspect only managed address/type/ID fields, including child modules."""
    if (not isinstance(state, dict)
            or not isinstance(state.get("format_version"), str)
            or not re.fullmatch(r"1\.\d+", state["format_version"])
            or "planned_values" in state or "resource_changes" in state):
        raise ValueError("Expected Terraform state JSON v1, not a plan")
    values = state.get("values")
    if not isinstance(values, dict) or not isinstance(values.get("root_module"), dict):
        raise ValueError("Missing state root module")
    by_address, ids = {}, set()
    stack = [values["root_module"]]
    while stack:
        module = stack.pop()
        rows, children = module.get("resources", []), module.get("child_modules", [])
        if not isinstance(rows, list) or not isinstance(children, list) or not all(
            isinstance(child, dict) for child in children
        ):
            raise ValueError("Malformed state module")
        stack.extend(children)
        for row in rows:
            if not isinstance(row, dict) or row.get("mode") not in ("data", "managed"):
                raise ValueError("Malformed state resource")
            if row["mode"] != "managed":
                continue
            address, kind = row.get("address"), row.get("type")
            if not isinstance(address, str) or not address or not isinstance(kind, str):
                raise ValueError("Missing state resource address/type")
            if address in by_address:
                raise ValueError("Duplicate managed address in state")
            values = row.get("values")
            if not isinstance(values, dict):
                raise ValueError("Missing managed state values")
            resource_id = values.get("id")
            if kind in PREFIXES and not _valid_id(kind, resource_id):
                raise ValueError("Invalid managed AWS resource ID in state")
            by_address[address] = (kind, resource_id)
            if isinstance(resource_id, str):
                ids.add(resource_id)
    return by_address, ids


def review_imports(spec, snapshot, state, mapping):
    """Review explicit mappings; never infer identity from resource names.

    The result is not a Terraform configuration, plan, or authorization.
    """
    discovered, vpc = _snapshot(spec, snapshot)
    by_address, state_ids = _state_index(state)
    report = build(spec)
    expected = {
        f"{kind}.{key}": kind
        for kind, bucket in report["terraform"]["resource"].items()
        for key in bucket
    }
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("Provide a non-empty explicit address-to-ID mapping")
    candidates, used = [], set()
    for address, resource_id in mapping.items():
        if not isinstance(address, str) or address not in expected:
            raise ValueError("Mapping address is absent from the compiled design")
        kind = expected[address]
        if kind not in PREFIXES:
            raise ValueError("This resource type is not supported for import review")
        if not _valid_id(kind, resource_id) or resource_id not in discovered[kind]:
            raise ValueError("Mapping ID does not belong to the corresponding discovery category")
        if address in by_address:
            raise ValueError("Mapping address is already managed in state")
        if resource_id in state_ids or resource_id in used:
            raise ValueError("Mapping ID is already managed or mapped elsewhere")
        used.add(resource_id)
        candidates.append({"address": address, "id": resource_id, "type": kind})
    # A child-resource adoption must be anchored to the same discovered VPC.
    if "aws_vpc.main" in by_address:
        if by_address["aws_vpc.main"] != ("aws_vpc", vpc):
            raise ValueError("Managed VPC does not match discovery")
    elif mapping.get("aws_vpc.main") != vpc:
        raise ValueError("Map the discovered VPC or provide its existing managed state entry")
    already_managed = sorted(set(expected) & set(by_address))
    # Don't hide different IDs for existing supported design objects.
    for address in already_managed:
        kind = expected[address]
        if kind in PREFIXES:
            state_kind, resource_id = by_address[address]
            if state_kind != kind or resource_id not in discovered[kind]:
                raise ValueError("An existing supported design address is outside discovery")
    candidate_addresses = set(mapping)
    outstanding = sorted(set(expected) - set(by_address) - candidate_addresses)
    return {
        "review_only": True,
        "status": "REVIEW_REQUIRED",
        "scope": {"account": spec.account, "region": spec.region, "vpc": vpc},
        "design_sha256": report["sha256"],
        "candidates": sorted(candidates, key=lambda x: x["address"]),
        "already_managed_addresses": already_managed,
        "unmapped_supported_addresses": [a for a in outstanding if expected[a] in PREFIXES],
        "unsupported_addresses": [a for a in outstanding if expected[a] not in PREFIXES],
        "unassigned_discovered_counts": {
            kind: len(ids - used - state_ids) for kind, ids in sorted(discovered.items())
        },
        "limitations": [
            "Membership and identity checks only; actual configuration, ownership, freshness and drift are unverified.",
            "Unmapped design addresses may be created by a future plan; unsupported addresses require separate review.",
            "No Terraform commands, import blocks, provider calls, or state writes are produced.",
        ],
    }


def load_review_json(path):
    """Use local files only, limit size, and reject duplicate JSON keys."""
    path = Path(path)
    if path.stat().st_size > 10_000_000:
        raise ValueError("Import review input exceeds 10 MB")

    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON key in review input")
            obj[key] = value
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
