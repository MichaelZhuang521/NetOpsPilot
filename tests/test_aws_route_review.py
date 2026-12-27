import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.route_review import review_routes

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/aws_routes"


@pytest.fixture
def inputs():
    return (NetworkSpec(**EXAMPLES["private"]),
            *[json.loads((EXAMPLE / name).read_text()) for name in
              ("discovery.json", "route_snapshot.json", "mapping.json")])


def test_sample(inputs):
    before = copy.deepcopy(inputs)
    report = review_routes(*inputs)
    assert report["review_only"] and report["status"] == "REVIEW_REQUIRED"
    assert report["route_summary"] == {
        "MATCH": 2, "DIFFERENT": 0, "MISSING": 0,
        "BLACKHOLE": 1, "UNKNOWN": 0, "UNEXPECTED": 1,
    }
    assert report["association_summary"] == {"MATCH": 1, "DIFFERENT": 1, "UNKNOWN": 0}
    assert report["associations"][0]["association"] == "implicit_main"
    assert report["associations"][0]["observed_id"] == "rtb-00000001"
    assert report["out_of_scope_observed_routes"][0]["observed"]["origin"] == "propagated"
    assert "aws_route_table.edge_b" in report["unmapped_design_tables"]
    assert inputs == before


def test_determinism_and_allowlisting(inputs):
    baseline = review_routes(*inputs)
    spec, discovery, snapshot, mapping = inputs
    snapshot["route_tables"].reverse()
    for row in snapshot["route_tables"]:
        row["routes"].reverse()
        row["private_note"] = "never-copy"
    assert review_routes(spec, discovery, snapshot, dict(reversed(list(mapping.items())))) == baseline


@pytest.mark.parametrize("mode,status", [
    ("missing", "MISSING"), ("wrong_target", "DIFFERENT"), ("unknown_target", "UNKNOWN"),
    ("unmapped_target", "UNKNOWN"), ("propagated", "DIFFERENT"), ("correct", "MATCH")
])
def test_expected_route_outcomes(inputs, mode, status):
    route = inputs[2]["route_tables"][0]["routes"][1]
    route["state"] = "active"
    if mode == "missing":
        inputs[2]["route_tables"][0]["routes"].pop()
    elif mode == "wrong_target":
        route["target"] = "igw-00000002"
    elif mode == "unknown_target":
        route["target"] = None
    elif mode == "unmapped_target":
        inputs[3].pop("aws_internet_gateway.main")
    elif mode == "propagated":
        route["origin"] = "propagated"
    row = next(r for r in review_routes(*inputs)["routes"]
               if r["expected_route"] == "aws_route.edge_a_public")
    assert row["status"] == status


def test_association_main_same_table_still_differs(inputs):
    inputs[2]["route_tables"][0]["explicit_subnet_ids"] = []
    row = next(r for r in review_routes(*inputs)["associations"] if r["subnet"] == "aws_subnet.edge_a")
    assert row["expected_id"] == row["observed_id"]
    assert row["status"] == "DIFFERENT"


def test_association_unmapped_expected_is_unknown(inputs):
    inputs[3].pop("aws_route_table.app_a")
    row = next(r for r in review_routes(*inputs)["associations"] if r["subnet"] == "aws_subnet.app_a")
    assert row["status"] == "UNKNOWN"


def test_explicit_association_correct(inputs):
    inputs[2]["route_tables"][1]["explicit_subnet_ids"] = ["subnet-00000002"]
    assert review_routes(*inputs)["association_summary"] == {"MATCH": 2, "DIFFERENT": 0, "UNKNOWN": 0}


@pytest.mark.parametrize("field,value", [
    ("schema_version", True), ("schema_version", 2), ("coverage", "partial"),
    ("account", "111111111111"), ("region", "us-east-1"), ("vpc", "vpc-00000002")
])
def test_scope_and_coverage(inputs, field, value):
    inputs[2][field] = value
    with pytest.raises(ValueError):
        review_routes(*inputs)


@pytest.mark.parametrize("mode", ["duplicate_route", "duplicate_table", "missing_table", "two_main",
                                 "no_main", "duplicate_association", "foreign_subnet", "owner", "vpc"])
def test_invalid_snapshot(inputs, mode):
    tables = inputs[2]["route_tables"]
    if mode == "duplicate_route":
        tables[0]["routes"].append(tables[0]["routes"][0])
    elif mode == "duplicate_table":
        tables.append(tables[0])
    elif mode == "missing_table":
        tables.pop()
    elif mode == "two_main":
        tables[1]["main"] = True
    elif mode == "no_main":
        tables[0]["main"] = False
    elif mode == "duplicate_association":
        tables[1]["explicit_subnet_ids"] = ["subnet-00000001"]
    elif mode == "foreign_subnet":
        tables[1]["explicit_subnet_ids"] = ["subnet-11111111"]
    elif mode == "owner":
        tables[0]["owner_id"] = "111111111111"
    elif mode == "vpc":
        tables[0]["vpc_id"] = "vpc-00000002"
    with pytest.raises(ValueError):
        review_routes(*inputs)


@pytest.mark.parametrize("field,value", [
    ("destination", "10.50.0.1/16"), ("destination", "::/0"),
    ("destination", "0.0.0.0/0x"), ("state", "unknown"),
    ("origin", "unknown"), ("target", "secret"), ("target", {"id": "igw-00000001"}),
])
def test_invalid_route(inputs, field, value):
    inputs[2]["route_tables"][0]["routes"][0][field] = value
    with pytest.raises(ValueError):
        review_routes(*inputs)


@pytest.mark.parametrize("address,value", [
    ("aws_vpc.main", "vpc-00000002"),
    ("aws_subnet.edge_b", "subnet-00000001"),
    ("aws_route_table.unknown", "rtb-00000002"),
    ("aws_route_table.edge_a", "subnet-00000001"),
])
def test_invalid_mapping(inputs, address, value):
    inputs[3][address] = value
    with pytest.raises(ValueError):
        review_routes(*inputs)


def test_dualstack_ignores_ipv6(inputs):
    _, discovery, snapshot, mapping = inputs
    report = review_routes(NetworkSpec(**EXAMPLES["dualstack"]), discovery, snapshot, mapping)
    assert not any(":" in r["destination"] for r in report["routes"])
    app_route = next(r for r in report["routes"] if r["expected_route"] == "aws_route.app_a_nat")
    assert app_route["status"] == "UNKNOWN"  # NAT target unassigned


def test_dynamic_firewall_endpoint_is_unknown(inputs):
    _, discovery, snapshot, mapping = inputs
    report = review_routes(NetworkSpec(**EXAMPLES["hybrid"]), discovery, snapshot, mapping)
    row = next(r for r in report["routes"] if r["expected_route"] == "aws_route.app_a_inspect")
    assert row["status"] == "UNKNOWN"


def test_cli():
    run = subprocess.run([sys.executable, "-m", "app.aws_network", "route-review", "private",
                          "--discovery", str(EXAMPLE / "discovery.json"),
                          "--route-snapshot", str(EXAMPLE / "route_snapshot.json"),
                          "--mapping", str(EXAMPLE / "mapping.json")],
                         cwd=ROOT, check=True, capture_output=True, text=True)
    assert json.loads(run.stdout)["route_summary"]["BLACKHOLE"] == 1
