import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.import_review import review_imports, load_review_json

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples/aws_import"


@pytest.fixture
def example():
    return (
        NetworkSpec(**EXAMPLES["private"]),
        *[json.loads((FIXTURES / file).read_text()) for file in
          ("discovery.json", "state.json", "mapping.json")],
    )


def state_row(address, kind, resource_id):
    return {"address": address, "mode": "managed", "type": kind,
            "values": {"id": resource_id, "secret": "do-not-print"}}


def test_review_manifest_and_non_mutation(example):
    spec, discovery, state, mapping = example
    before = copy.deepcopy((discovery, state, mapping))
    report = review_imports(*example)
    assert report["review_only"] and report["status"] == "REVIEW_REQUIRED"
    assert len(report["candidates"]) == 3
    assert [x["address"] for x in report["candidates"]] == sorted(mapping)
    assert "aws_subnet.app_b" in report["unmapped_supported_addresses"]
    assert "aws_route_table_association.app_a" in report["unsupported_addresses"]
    assert report["unassigned_discovered_counts"]["aws_subnet"] == 1
    assert report["unassigned_discovered_counts"]["aws_vpc"] == 0
    assert (discovery, state, mapping) == before
    assert report == review_imports(spec, discovery, state, dict(reversed(list(mapping.items()))))


@pytest.mark.parametrize("field,value", [
    ("account", "111111111111"), ("region", "us-east-1"),
    ("vpc", "vpc-not-an-id"), ("vpc", "vpc-00000002"),
])
def test_discovery_scope_mismatch(example, field, value):
    example[1][field] = value
    with pytest.raises(ValueError):
        review_imports(*example)


def test_incomplete_or_malformed_discovery(example):
    discovery = example[1]
    del discovery["resources"]["aws_nat_gateway"]
    with pytest.raises(ValueError, match="all eight"):
        review_imports(*example)
    discovery["resources"]["aws_nat_gateway"] = ["sg-00000001"]
    with pytest.raises(ValueError, match="Invalid discovered"):
        review_imports(*example)


@pytest.mark.parametrize("address,resource_id", [
    ("aws_subnet.missing", "subnet-00000001"),
    ("aws_subnet.app_b", "vpc-00000001"),
    ("aws_subnet.app_b", "subnet-11111111"),
    ("aws_subnet.app_b", "subnet-00000001"),
    ("aws_route_table_association.app_a", "rtb-00000001"),
])
def test_invalid_map(example, address, resource_id):
    example[3][address] = resource_id
    with pytest.raises(ValueError):
        review_imports(*example)


def test_vpc_anchor_and_existing_state(example):
    spec, discovery, state, mapping = example
    mapping.pop("aws_vpc.main")
    with pytest.raises(ValueError, match="Map the discovered VPC"):
        review_imports(*example)
    rows = state["values"]["root_module"]["resources"]
    rows.append(state_row("aws_vpc.main", "aws_vpc", "vpc-00000001"))
    result = review_imports(*example)
    assert len(result["candidates"]) == 2
    assert result["already_managed_addresses"] == ["aws_vpc.main"]
    assert "do-not-print" not in json.dumps(result)
    rows[0]["values"]["id"] = "vpc-00000002"
    with pytest.raises(ValueError, match="Managed VPC"):
        review_imports(*example)


def test_duplicate_id_in_child_module(example):
    example[2]["values"]["root_module"]["child_modules"] = [{
        "resources": [state_row("module.legacy.aws_subnet.old", "aws_subnet", "subnet-00000001")]
    }]
    with pytest.raises(ValueError, match="already managed or mapped"):
        review_imports(*example)


def test_existing_address_and_other_state_id(example):
    rows = example[2]["values"]["root_module"]["resources"]
    rows.append(state_row("aws_subnet.app_a", "aws_subnet", "subnet-00000002"))
    with pytest.raises(ValueError, match="already managed in state"):
        review_imports(*example)
    rows[:] = [state_row("aws_subnet.app_b", "aws_subnet", "subnet-11111111")]
    with pytest.raises(ValueError, match="outside discovery"):
        review_imports(*example)


def test_plan_json_and_duplicate_keys_rejected(example, tmp_path):
    example[2]["planned_values"] = {}
    with pytest.raises(ValueError, match="not a plan"):
        review_imports(*example)
    path = tmp_path / "mapping.json"
    path.write_text('{"aws_vpc.main":"vpc-00000001","aws_vpc.main":"vpc-00000002"}')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_review_json(path)


def test_cli_offline(example):
    command = [sys.executable, "-m", "app.aws_network", "import-review", "private",
               "--discovery", str(FIXTURES / "discovery.json"), "--state", str(FIXTURES / "state.json"),
               "--mapping", str(FIXTURES / "mapping.json")]
    assert json.loads(subprocess.check_output(command, cwd=ROOT, text=True)) == review_imports(*example)


@pytest.mark.parametrize("rows", [
    [{"mode": ["managed"]}],
    [{"mode": "managed", "address": "aws_vpc.main", "type": "aws_vpc", "values": {}}],
    [state_row("aws_vpc.main", "aws_vpc", "vpc-00000001"),
     state_row("aws_vpc.main", "aws_vpc", "vpc-00000001")],
])
def test_malformed_and_duplicate_state_fails_closed(example, rows):
    example[2]["values"]["root_module"]["resources"] = rows
    with pytest.raises(ValueError):
        review_imports(*example)
