import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.security_group_review import _expected, review_security_groups

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/aws_security_groups"


@pytest.fixture
def inputs():
    return (NetworkSpec(**EXAMPLES["hybrid"]),
            *[json.loads((EXAMPLE / name).read_text()) for name in
              ("discovery.json", "sg_snapshot.json", "mapping.json")])


def test_sample(inputs):
    before = copy.deepcopy(inputs)
    report = review_security_groups(*inputs)
    assert report["review_only"] and report["status"] == "REVIEW_REQUIRED"
    assert report["summary"] == {"MATCH": 4, "MISSING": 1, "UNEXPECTED": 2}
    assert report["unmapped_design_groups"] == ["aws_security_group.inbound",
                                               "aws_security_group.outbound"]
    assert report["unmapped_observed_groups"] == ["sg-00000003"]
    assert report["mapped_group_coverage"][0]["out_of_scope_rule_count"] == 1
    public = [r for r in report["rules"] if r["public_ipv4"]]
    assert len(public) == 2
    assert public[0]["covers_intended_tuples"] == []
    assert public[1]["covers_intended_tuples"] == [{
        "direction": "ingress", "protocol": "tcp", "from_port": 443,
        "to_port": 443, "cidr": "10.50.0.0/16",
        "expected_rules": ["aws_security_group_rule.https_tcp_443_0"],
    }]
    assert inputs == before


def test_order_and_allowlist(inputs):
    baseline = review_security_groups(*inputs)
    spec, discovery, snapshot, mapping = inputs
    snapshot["security_groups"].reverse()
    for group in snapshot["security_groups"]:
        group["rules"].reverse()
        group["private_note"] = "never-copy"
        for row in group["rules"]:
            row["description"] = "never-copy"
    assert review_security_groups(spec, discovery, snapshot,
                                  dict(reversed(list(mapping.items())))) == baseline


def test_exact_match_remains_review_required(inputs):
    group = inputs[2]["security_groups"][0]
    group["rules"] = [dict(group["rules"][0], cidr="10.50.0.0/16")]
    group["out_of_scope_rule_count"] = 0
    report = review_security_groups(*inputs)
    assert report["summary"] == {"MATCH": 5, "MISSING": 0, "UNEXPECTED": 0}
    assert report["status"] == "REVIEW_REQUIRED"


def test_multi_cidr_rule_checked_individually(inputs):
    group = inputs[2]["security_groups"][1]
    group["rules"].pop()
    report = review_security_groups(*inputs)
    missing = next(r for r in report["rules"] if r["cidr"] == "10.50.6.0/24")
    assert missing["expected_rules"] == ["aws_security_group_rule.backends"]
    assert missing["status"] == "MISSING"


@pytest.mark.parametrize("direction,protocol,start,end,cidr,covered", [
    ("ingress", "all", None, None, "10.0.0.0/8", True),
    ("ingress", "tcp", 400, 500, "10.50.0.0/16", True),
    ("ingress", "udp", 400, 500, "10.50.0.0/16", False),
    ("egress", "tcp", 400, 500, "10.50.0.0/16", False),
    ("ingress", "tcp", 400, 500, "10.50.0.0/17", False),
    ("ingress", "tcp", 400, 442, "10.50.0.0/16", False),
])
def test_cover_hints_do_not_replace_missing(inputs, direction, protocol, start, end, cidr, covered):
    inputs[2]["security_groups"][0]["rules"] = [{
        "direction": direction, "protocol": protocol, "from_port": start,
        "to_port": end, "cidr": cidr,
    }]
    report = review_security_groups(*inputs)
    extra = next(r for r in report["rules"] if r["status"] == "UNEXPECTED")
    assert bool(extra["covers_intended_tuples"]) is covered
    assert report["summary"]["MISSING"] == 1


@pytest.mark.parametrize("field,value", [
    ("schema_version", True), ("schema_version", 2), ("coverage", "partial"),
    ("account", "111111111111"), ("region", "us-east-1"), ("vpc", "vpc-00000002"),
])
def test_scope_and_coverage(inputs, field, value):
    inputs[2][field] = value
    with pytest.raises(ValueError):
        review_security_groups(*inputs)


@pytest.mark.parametrize("field,value", [
    ("direction", "input"), ("protocol", "icmp"), ("protocol", "6"),
    ("cidr", "10.50.0.1/16"), ("cidr", "::/0"), ("cidr", "0.0.0.0"),
    ("from_port", -1), ("from_port", True), ("to_port", 65536),
    ("to_port", 442), ("from_port", None),
])
def test_bad_normalized_rules(inputs, field, value):
    inputs[2]["security_groups"][0]["rules"][0][field] = value
    with pytest.raises(ValueError):
        review_security_groups(*inputs)


@pytest.mark.parametrize("mode", [
    "duplicate_group", "missing_group", "foreign_group", "owner", "vpc", "duplicate_rule",
    "negative_excluded", "bool_excluded", "all_port", "missing_port",
])
def test_invalid_group_or_snapshot(inputs, mode):
    groups = inputs[2]["security_groups"]
    if mode == "duplicate_group":
        groups.append(groups[0])
    elif mode == "missing_group":
        groups.pop()
    elif mode == "foreign_group":
        groups[0]["id"] = "sg-11111111"
    elif mode == "owner":
        groups[0]["owner_id"] = "111111111111"
    elif mode == "vpc":
        groups[0]["vpc_id"] = "vpc-11111111"
    elif mode == "duplicate_rule":
        groups[0]["rules"].append(groups[0]["rules"][0])
    elif mode == "negative_excluded":
        groups[0]["out_of_scope_rule_count"] = -1
    elif mode == "bool_excluded":
        groups[0]["out_of_scope_rule_count"] = False
    elif mode == "all_port":
        groups[0]["rules"][1]["from_port"] = 0
    elif mode == "missing_port":
        del groups[0]["rules"][1]["from_port"]
    with pytest.raises(ValueError):
        review_security_groups(*inputs)


@pytest.mark.parametrize("address,value", [
    ("aws_vpc.main", "vpc-00000002"),
    ("aws_security_group.lb", "sg-00000001"),
    ("aws_security_group.unknown", "sg-00000003"),
    ("aws_security_group.lb", "subnet-00000001"),
])
def test_bad_mappings(inputs, address, value):
    inputs[3][address] = value
    with pytest.raises(ValueError):
        review_security_groups(*inputs)


def test_at_least_one_group_mapping(inputs):
    _, _, _, mapping = inputs
    del mapping["aws_security_group.lb"], mapping["aws_security_group.https"]
    with pytest.raises(ValueError, match="Map at least one"):
        review_security_groups(*inputs)


@pytest.mark.parametrize("kind,attrs", [
    ("aws_vpc_security_group_ingress_rule", {"new": {}}),
    ("aws_security_group", {"new": {"ingress": []}}),
    ("aws_security_group_rule", {"new": {"security_group_id": "unknown"}}),
])
def test_future_compiler_rule_types_fail_closed(kind, attrs):
    with pytest.raises(ValueError):
        _expected({"terraform": {"resource": {kind: attrs}}})


def test_cover_hint_preserves_each_cidr_of_multi_peer_rule(inputs):
    group = inputs[2]["security_groups"][1]
    group["rules"][1]["cidr"] = "10.50.4.0/23"
    report = review_security_groups(*inputs)
    extra = next(r for r in report["rules"] if r["cidr"] == "10.50.4.0/23")
    assert [row["cidr"] for row in extra["covers_intended_tuples"]] == [
        "10.50.4.0/24", "10.50.5.0/24",
    ]
    assert all(row["expected_rules"] == ["aws_security_group_rule.backends"]
               for row in extra["covers_intended_tuples"])


def test_cli():
    run = subprocess.run([sys.executable, "-m", "app.aws_network", "sg-review", "hybrid",
                          "--discovery", str(EXAMPLE / "discovery.json"),
                          "--sg-snapshot", str(EXAMPLE / "sg_snapshot.json"),
                          "--mapping", str(EXAMPLE / "mapping.json")],
                         cwd=ROOT, check=True, capture_output=True, text=True)
    assert json.loads(run.stdout)["summary"]["UNEXPECTED"] == 2


def test_cli_requires_snapshot():
    run = subprocess.run([sys.executable, "-m", "app.aws_network", "sg-review", "hybrid"],
                         cwd=ROOT, capture_output=True, text=True)
    assert run.returncode != 0 and "--sg-snapshot" in run.stderr
