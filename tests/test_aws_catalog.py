from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.aws_network.catalog import catalog, inventory, markdown
from app.aws_network.compiler import build
from app.aws_network.discovery import READERS, compare, discover
from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.main import app

ROOT = Path(__file__).resolve().parents[1] / "app/aws_network"
BASELINES = {
    "private": "56d1da41b0dbc35a75b3ab8c0501adf9f2a4ac01286440238e707271f3a30772",
    "dualstack": "5a5fecfa92701b36b34eb5a5a1e8b4c8f3cc7ffe4443f2dea3e310cf4ee1cf08",
    "hybrid": "1513a1aa2b6267793dfcc675acb98e2d10c1de5b49be1c8a8509f8775dd0643b",
    "edge": "ad6c8ffb5ea27f091306963999a565b4548958f067cf042a4b5485235a30ca99",
    "tgw_policy": "bcb6483c8877ebadf20b432e7c0794e651d0167f7eed54c11245f1b0ccb777cc",
}


@pytest.mark.parametrize("profile", EXAMPLES)
def test_no_resource_churn(profile):
    spec = NetworkSpec(**EXAMPLES[profile])
    report = build(spec)
    assert report["sha256"] == BASELINES[profile]
    rows = inventory(spec)
    assert len(rows) == report["count"]
    assert {r["address"] for r in rows} == {
        k + "." + v
        for k, bucket in report["terraform"]["resource"].items()
        for v in bucket
    }
    for row in rows:
        for key in ("source", "requested_by"):
            file, num = row[key].split("#L")
            assert (ROOT / file).read_text().splitlines()[int(num) - 1].strip()


def test_lookup():
    client = TestClient(app)
    assert client.get("/api/v1/aws/catalog").json() == catalog()
    assert len(catalog()) == 58
    assert markdown() == (ROOT / "RESOURCES.md").read_text()
    items = client.post("/api/v1/aws/inventory", json=EXAMPLES["hybrid"]).json()
    vpn = next(r for r in items if r["address"] == "aws_route.app_b_vpn")
    assert "routing.py" in vpn["source"] and "vpn.py" in vpn["requested_by"]


def test_state():
    def entry(address):
        return dict(
            address=address,
            type="aws_vpc",
            mode="managed",
            values={"secret": "never expose"},
        )

    root = dict(
        resources=[entry("aws_vpc.main")],
        child_modules=[dict(resources=[entry("module.a.aws_vpc.other")])],
    )
    spec = NetworkSpec(**EXAMPLES["private"])
    result = compare(spec, {"format_version": "1.0", "values": dict(root_module=root)})
    assert result["in_both"] == ["aws_vpc.main"] and result["only_in_state"] == [
        "module.a.aws_vpc.other"
    ]
    assert len(result["only_in_design"]) == 22 and "secret" not in str(result)
    with pytest.raises(ValueError):
        compare(spec, {"format_version": "1.0", "planned_values": {}})


def test_discovery():
    spec = NetworkSpec(account="123456789012")
    vpc = "vpc-12345678"
    session = Mock()
    api = session.client.return_value
    api.get_caller_identity.return_value = {"Account": spec.account}
    for action, key, field, scope in READERS.values():
        getattr(api, action).return_value = {key: []}
    api.describe_vpcs.return_value = {"Vpcs": [dict(VpcId=vpc, OwnerId=spec.account)]}
    api.describe_subnets.side_effect = [
        {"Subnets": [], "NextToken": "test"},
        {"Subnets": [dict(SubnetId="subnet-1", Tags=["private"])]},
    ]
    result = discover(spec, vpc, session)
    assert result["resources"]["aws_subnet"] == ["subnet-1"] and "private" not in str(
        result
    )
    assert api.describe_subnets.call_args.kwargs["NextToken"] == "test"
    assert api.describe_nat_gateways.call_args.kwargs["Filter"][0]["Values"] == [vpc]
    api.describe_vpcs.return_value = {"Vpcs": [dict(VpcId=vpc, OwnerId="other")]}
    with pytest.raises(ValueError):
        discover(spec, vpc, session)
    api.get_caller_identity.return_value = {"Account": "other"}
    with pytest.raises(ValueError):
        discover(spec, vpc, session)
    assert api.describe_subnets.call_count == 2


def test_search_ui():
    from streamlit.testing.v1 import AppTest

    ui = AppTest.from_file(
        str(ROOT.parents[1] / "frontend/Home.py"), default_timeout=20
    ).run()
    ui.sidebar.radio[0].set_value("AWS Network Studio").run()
    ui.selectbox[0].select("hybrid").run()
    ui.text_input(key="aws_filter").set_value("aws_route.app_b_vpn").run()
    assert not ui.exception and ui.selectbox[-1].value == "aws_route.app_b_vpn"
