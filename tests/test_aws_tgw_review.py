"""Offline explicit-VPN TGW review, including an isolation regression."""
import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.tgw_review import review_tgw_policy

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/aws_tgw_review"


@pytest.fixture
def inputs():
    return (NetworkSpec(**EXAMPLES["tgw_policy"]),
            *[json.loads((EXAMPLE / name).read_text()) for name in
              ("tgw_snapshot.json", "mapping.json")])


def test_incident(inputs):
    before = copy.deepcopy(inputs)
    report = review_tgw_policy(*inputs)
    assert report["review_only"] and report["status"] == "REVIEW_REQUIRED"
    assert report["summary"] == {
        "defaults": {"DIFFERENT": 1, "MATCH": 1},
        "associations": {"DIFFERENT": 1, "MATCH": 1},
        "propagations": {"MISSING": 1, "UNEXPECTED": 1},
        "routes": {"DIFFERENT": 1, "MATCH": 1, "MISSING": 1, "UNEXPECTED": 1},
    }
    deny = next(row for row in report["routes"] if row["destination"] == "10.1.128.0/17")
    assert deny["expected"]["state"] == "blackhole"
    assert deny["observed"]["state"] == "active"
    assert report["out_of_scope_route_counts"]["tgw-rtb-00000002"] == 1
    assert inputs == before


def test_intended_policy_matches(inputs):
    spec, snap, _ = inputs
    snap["default_propagation"] = False
    snap["attachments"][1]["associated_table_id"] = "tgw-rtb-00000002"
    workload, onprem = snap["route_tables"]
    workload["propagating_attachment_ids"] = []
    workload["routes"][1].update(origin="static", state="blackhole", attachment_ids=[])
    workload["routes"].pop()
    onprem["propagating_attachment_ids"] = ["tgw-attach-00000001"]
    onprem["routes"] = [{"destination": spec.cidr, "origin": "propagated",
                         "state": "active", "attachment_ids": ["tgw-attach-00000001"]}]
    onprem["out_of_scope_route_count"] = 0
    report = review_tgw_policy(*inputs)
    assert report["summary"] == {"defaults": {"MATCH": 2}, "associations": {"MATCH": 2},
                                  "propagations": {"MATCH": 1}, "routes": {"MATCH": 3}}
    assert report["status"] == "REVIEW_REQUIRED"


def test_order_and_allowlist(inputs):
    before = review_tgw_policy(*inputs)
    spec, snap, mapping = inputs
    snap["attachments"].reverse()
    snap["route_tables"].reverse()
    for table in snap["route_tables"]:
        table["routes"].reverse()
        table["private"] = "never-copy"
        for row in table["routes"]:
            row["metadata"] = "never-copy"
    assert review_tgw_policy(spec, snap, dict(reversed(list(mapping.items())))) == before


def test_blackhole_with_failed_target_is_different(inputs):
    row = inputs[1]["route_tables"][0]["routes"][1]
    row.update(origin="static", state="blackhole")
    report = review_tgw_policy(*inputs)
    assert next(r for r in report["routes"] if r["destination"] == row["destination"])["status"] == "DIFFERENT"


def test_more_specific_active_prefix_can_shadow_matching_blackhole(inputs):
    table = inputs[1]["route_tables"][0]
    table["routes"][1].update(origin="static", state="blackhole", attachment_ids=[])
    table["routes"].append(dict(destination="10.1.192.0/18", origin="propagated",
                                state="active", attachment_ids=["tgw-attach-00000002"]))
    report = review_tgw_policy(*inputs)
    assert report["blackhole_shadow_candidates"] == [{
        "table_id": "tgw-rtb-00000001", "expected_blackhole": "10.1.128.0/17",
        "active_more_specific_prefix": "10.1.192.0/18",
        "observed": {"origin": "propagated", "state": "active",
                     "attachment_ids": ["tgw-attach-00000002"]},
    }]
    assert next(r for r in report["routes"] if r["destination"] == "10.1.128.0/17")["status"] == "MATCH"


def test_missing_association(inputs):
    inputs[1]["attachments"][0]["associated_table_id"] = None
    assert review_tgw_policy(*inputs)["associations"][0]["status"] == "MISSING"


def test_extra_table_attachment_and_multipath(inputs):
    snap = inputs[1]
    extra_table = "tgw-rtb-00000003"
    extra_attachment = "tgw-attach-00000003"
    snap["attachments"].append(dict(id=extra_attachment, transit_gateway_id=snap["transit_gateway_id"],
                                    kind="other", associated_table_id=extra_table))
    snap["route_tables"].append(dict(id=extra_table, transit_gateway_id=snap["transit_gateway_id"],
                                     propagating_attachment_ids=[extra_attachment],
                                     routes=[dict(destination="10.3.0.0/16", origin="propagated",
                                                  state="active", attachment_ids=[extra_attachment,
                                                  "tgw-attach-00000001"])], out_of_scope_route_count=0))
    report = review_tgw_policy(*inputs)
    assert report["extra_route_tables"] == [extra_table]
    assert report["associations"][-1]["status"] == "UNEXPECTED_ATTACHMENT"
    assert report["routes"][-1]["status"] == "UNEXPECTED"
    assert report["routes"][-1]["observed"]["attachment_ids"] == [
        "tgw-attach-00000001", extra_attachment]


@pytest.mark.parametrize("field,value", [
    ("schema_version", True), ("schema_version", 2), ("coverage", "partial"),
    ("account", "111111111111"), ("region", "us-east-1"),
    ("transit_gateway_id", "bad"), ("default_propagation", 1), ("default_association", None),
])
def test_bad_scope(inputs, field, value):
    inputs[1][field] = value
    with pytest.raises(ValueError):
        review_tgw_policy(*inputs)


@pytest.mark.parametrize("mode", [
    "duplicate_attachment", "duplicate_table", "foreign_attachment", "foreign_table",
    "bad_kind", "missing_association_field", "foreign_association", "foreign_propagation",
    "duplicate_propagation", "duplicate_route", "negative_excluded", "bool_excluded",
    "foreign_target", "duplicate_targets", "empty_active_target", "multi_static_target",
])
def test_bad_snapshot(inputs, mode):
    snap = inputs[1]
    attachments, tables = snap["attachments"], snap["route_tables"]
    if mode == "duplicate_attachment":
        attachments.append(attachments[0])
    elif mode == "duplicate_table":
        tables.append(tables[0])
    elif mode == "foreign_attachment":
        attachments[0]["transit_gateway_id"] = "tgw-11111111"
    elif mode == "foreign_table":
        tables[0]["transit_gateway_id"] = "tgw-11111111"
    elif mode == "bad_kind":
        attachments[0]["kind"] = "unknown"
    elif mode == "missing_association_field":
        del attachments[0]["associated_table_id"]
    elif mode == "foreign_association":
        attachments[0]["associated_table_id"] = "tgw-rtb-11111111"
    elif mode == "foreign_propagation":
        tables[0]["propagating_attachment_ids"] = ["tgw-attach-11111111"]
    elif mode == "duplicate_propagation":
        tables[0]["propagating_attachment_ids"] *= 2
    elif mode == "duplicate_route":
        tables[0]["routes"].append(tables[0]["routes"][0])
    elif mode == "negative_excluded":
        tables[0]["out_of_scope_route_count"] = -1
    elif mode == "bool_excluded":
        tables[0]["out_of_scope_route_count"] = True
    elif mode == "foreign_target":
        tables[0]["routes"][0]["attachment_ids"] = ["tgw-attach-11111111"]
    elif mode == "duplicate_targets":
        tables[0]["routes"][0]["attachment_ids"] *= 2
    elif mode == "empty_active_target":
        tables[0]["routes"][0]["attachment_ids"] = []
    elif mode == "multi_static_target":
        tables[0]["routes"][0]["attachment_ids"].append("tgw-attach-00000001")
    with pytest.raises(ValueError):
        review_tgw_policy(*inputs)


@pytest.mark.parametrize("field,value", [
    ("destination", "10.1.0.1/16"), ("destination", "::/0"),
    ("state", "pending"), ("origin", "unknown"), ("attachment_ids", "not-list"),
])
def test_bad_route(inputs, field, value):
    inputs[1]["route_tables"][0]["routes"][0][field] = value
    with pytest.raises(ValueError):
        review_tgw_policy(*inputs)


@pytest.mark.parametrize("key,value", [
    ("aws_ec2_transit_gateway.main", "tgw-00000002"),
    ("aws_ec2_transit_gateway_vpc_attachment.main", "tgw-attach-00000002"),
    ("aws_vpn_connection.main.transit_gateway_attachment_id", "vpn-00000002"),
    ("aws_ec2_transit_gateway_route_table.workload", "tgw-rtb-00000002"),
    ("aws_ec2_transit_gateway_route_table.onprem", "tgw-rtb-00000003"),
])
def test_bad_explicit_mapping(inputs, key, value):
    inputs[2][key] = value
    with pytest.raises(ValueError):
        review_tgw_policy(*inputs)


def test_missing_mapping(inputs):
    inputs[2].pop(next(iter(inputs[2])))
    with pytest.raises(ValueError):
        review_tgw_policy(*inputs)


def test_unsupported_profile(inputs):
    with pytest.raises(ValueError, match="explicit_vpn"):
        review_tgw_policy(NetworkSpec(**EXAMPLES["hybrid"]), *inputs[1:])


def test_cli():
    result = subprocess.run([sys.executable, "-m", "app.aws_network", "tgw-review", "tgw_policy",
                             "--tgw-snapshot", str(EXAMPLE / "tgw_snapshot.json"),
                             "--mapping", str(EXAMPLE / "mapping.json")],
                            cwd=ROOT, check=True, capture_output=True, text=True)
    assert json.loads(result.stdout)["summary"]["propagations"]["UNEXPECTED"] == 1


def test_cli_requires_snapshot():
    result = subprocess.run([sys.executable, "-m", "app.aws_network", "tgw-review", "tgw_policy"],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0 and "--tgw-snapshot" in result.stderr
