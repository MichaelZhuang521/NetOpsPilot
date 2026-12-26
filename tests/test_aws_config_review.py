import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from app.aws_network.config_review import review_configuration
from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples/aws_import"


@pytest.fixture
def inputs():
    return (NetworkSpec(**EXAMPLES["private"]),
            *[json.loads((FIXTURES / name).read_text()) for name in
              ("discovery.json", "attributes.json", "mapping.json")])


def test_sample_review(inputs):
    before = copy.deepcopy(inputs)
    review = review_configuration(*inputs)
    assert review["review_only"] and review["status"] == "REVIEW_REQUIRED"
    assert review["summary"] == {"MATCH": 4, "DIFFERENT": 1, "UNKNOWN": 1}
    diff = next(c for c in review["checks"] if c["status"] == "DIFFERENT")
    assert diff["field"] == "map_public_ip_on_launch"
    assert diff["expected"] is False and diff["observed"] is True
    unknown = next(c for c in review["checks"] if c["status"] == "UNKNOWN")
    assert unknown["field"] == "enable_dns_hostnames" and unknown["observed"] is None
    assert review["unmapped_observed_ids"] == ["subnet-00000002"]
    assert "aws_subnet.app_b" in review["unmapped_design_addresses"]
    assert review["mapped_but_unsupported_addresses"] == ["aws_route_table.app_a"]
    assert inputs == before


def test_deterministic_and_allowlisted(inputs):
    spec, discovery, attributes, mapping = inputs
    baseline = review_configuration(*inputs)
    attributes["resources"]["aws_subnet"].reverse()
    attributes["resources"]["aws_vpc"][0]["private_note"] = "never-print-me"
    assert review_configuration(spec, discovery, attributes, dict(reversed(list(mapping.items())))) == baseline


@pytest.mark.parametrize("field,value", [
    ("schema_version", True), ("schema_version", 2), ("account", "123456789012"),
    ("region", "us-east-1"), ("vpc", "vpc-00000002"),
])
def test_scope_mismatch(inputs, field, value):
    inputs[2][field] = value
    with pytest.raises(ValueError, match="version or scope"):
        review_configuration(*inputs)


@pytest.mark.parametrize("field,value", [
    ("owner_id", "111111111111"), ("vpc_id", "vpc-00000002"),
    ("id", "subnet-99999999"), ("cidr_block", "10.50.4.1/24"),
    ("cidr_block", "2001:db8::/64"), ("availability_zone", "us-east-1a"),
    ("map_public_ip_on_launch", 0), ("map_public_ip_on_launch", "false"),
])
def test_bad_attributes(inputs, field, value):
    inputs[2]["resources"]["aws_subnet"][0][field] = value
    with pytest.raises(ValueError):
        review_configuration(*inputs)


@pytest.mark.parametrize("mode", ["missing", "duplicate", "wrong_category"])
def test_snapshot_completeness(inputs, mode):
    rows = inputs[2]["resources"]["aws_subnet"]
    if mode == "missing":
        rows.pop()
    elif mode == "duplicate":
        rows.append(rows[0])
    else:
        del inputs[2]["resources"]["aws_vpc"]
    with pytest.raises(ValueError):
        review_configuration(*inputs)


@pytest.mark.parametrize("address,rid", [
    ("aws_vpc.main", "vpc-00000002"),
    ("aws_subnet.app_b", "subnet-00000001"),
    ("aws_subnet.unknown", "subnet-00000002"),
    ("aws_subnet.app_b", "rtb-00000001"),
])
def test_mapping_validation(inputs, address, rid):
    inputs[3][address] = rid
    with pytest.raises(ValueError):
        review_configuration(*inputs)


def test_false_is_known_and_unset_ipv6_not_inferred(inputs):
    row = inputs[2]["resources"]["aws_subnet"][0]
    row["map_public_ip_on_launch"] = False
    row["assign_ipv6_address_on_creation"] = True
    report = review_configuration(*inputs)
    assert report["summary"] == {"MATCH": 5, "DIFFERENT": 0, "UNKNOWN": 1}
    assert not any(c["field"] == "assign_ipv6_address_on_creation" for c in report["checks"])


def test_dualstack_explicit_assignment(inputs):
    _, discovery, attributes, mapping = inputs
    spec = NetworkSpec(**EXAMPLES["dualstack"])
    report = review_configuration(spec, discovery, attributes, mapping)
    check = next(c for c in report["checks"] if c["field"] == "assign_ipv6_address_on_creation")
    assert check["expected"] is True and check["status"] == "UNKNOWN"
    attributes["resources"]["aws_subnet"][0]["assign_ipv6_address_on_creation"] = False
    report = review_configuration(spec, discovery, attributes, mapping)
    check = next(c for c in report["checks"] if c["field"] == "assign_ipv6_address_on_creation")
    assert check["status"] == "DIFFERENT"


def test_cli():
    result = subprocess.run(
        [sys.executable, "-m", "app.aws_network", "config-review", "private",
         "--discovery", str(FIXTURES / "discovery.json"),
         "--attributes", str(FIXTURES / "attributes.json"),
         "--mapping", str(FIXTURES / "mapping.json")],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    assert json.loads(result.stdout)["summary"] == {"MATCH": 4, "DIFFERENT": 1, "UNKNOWN": 1}
