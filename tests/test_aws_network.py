from pathlib import Path
import json
import re

import pytest
from fastapi.testclient import TestClient

from app.aws_network import __main__ as cli
from app.aws_network.compiler import build
from app.aws_network.examples import BASE, EXAMPLES
from app.aws_network.model import NetworkSpec
from app.main import app


@pytest.mark.parametrize("name", EXAMPLES)
def test_profiles(name):
    spec = NetworkSpec(**EXAMPLES[name])
    result = build(spec)
    tf = result["terraform"]
    assert result == build(spec)
    resources = tf["resource"]
    assert result["count"] == sum(len(r) for r in resources.values())
    assert tf["provider"]["aws"]["allowed_account_ids"] == [spec.account]
    assert len(resources["aws_route_table_association"]) == len(resources["aws_subnet"])
    for k, item in resources["aws_subnet"].items():
        assert not item["map_public_ip_on_launch"]
        assert item["availability_zone"] == spec.region + k[-1]
    assert not any(k.startswith("data_") for k in resources["aws_route"])
    for kind, key in re.findall(r"(aws_\w+)\.(\w+)", json.dumps(tf)):
        assert key in resources[kind]
    client = TestClient(app)
    data = client.get("/api/v1/aws/examples").json()[name]
    assert client.post("/api/v1/aws/preview", json=data).json() == result


@pytest.mark.parametrize(
    "patch",
    [
        {"cidr": "10.0.0.0/24"},
        {"cidr": "8.8.0.0/16"},
        {"zones": ["a", "a"]},
        {"name": '${file("config")}'},
        {"private_zone": "${bad}"},
        {"account": "123"},
        {"vpn": EXAMPLES["hybrid"]["vpn"]},
        {"firewall": True},
        {"nat": "per_az", "firewall": True, "ipv6": True},
        {"balancer": "nlb", "waf": True},
        {"endpoints_service": True},
        {"peer": dict(vpc="vpc-abcdef01", cidr="10.50.1.0/24")},
        {"targets": ["10.50.4.3"], "balancer": "alb"},
        {"gateway": ["s3", "s3"]},
        {"provisioner": "local-exec"},
        {"interfaces": ["unknown"]},
        {"forward": {"domain": "corp.example", "servers": ["203.0.113.1"]}},
    ],
)
def test_invalid(patch):
    assert (
        TestClient(app).post("/api/v1/aws/preview", json=BASE | patch).status_code
        == 422
    )


def test_routes():
    dual = build(NetworkSpec(**EXAMPLES["dualstack"]))["terraform"]["resource"]
    assert len(dual["aws_nat_gateway"]) == 1
    assert dual["aws_route"]["app_b_nat"]["nat_gateway_id"] == "${aws_nat_gateway.a.id}"
    assert "egress_only_gateway_id" in dual["aws_route"]["app_a_v6"]
    assert "aws_vpc_endpoint_service" in dual
    hybrid = build(NetworkSpec(**EXAMPLES["hybrid"]))["terraform"]["resource"]
    for z in "abc":
        routes = hybrid["aws_route"]
        assert (
            routes["app_" + z + "_inspect"]["vpc_endpoint_id"]
            == routes["edge_" + z + "_return"]["vpc_endpoint_id"]
        )
        assert (
            routes["inspect_" + z + "_nat"]["nat_gateway_id"]
            == f"${{aws_nat_gateway.{z}.id}}"
        )
    assert "aws_wafv2_web_acl_association" in hybrid


def test_saved_plan(tmp_path, monkeypatch):
    calls = []

    def fake(folder, *args):
        calls.append(args[0])
        if args[0] == "plan":
            (folder / "change.tfplan").write_bytes(b"plan")

    monkeypatch.setattr(cli, "command", fake)
    report = build(NetworkSpec(**BASE))
    cli.lifecycle("plan", report, tmp_path)
    plan = tmp_path / "change.tfplan"
    sha = cli.digest(plan)
    with pytest.raises(ValueError):
        cli.lifecycle("apply", report, tmp_path, "bad")
    with pytest.raises(ValueError):
        cli.lifecycle("apply", build(NetworkSpec(**BASE, ipv6=True)), tmp_path, sha)
    plan.write_bytes(b"mutated")
    with pytest.raises(ValueError):
        cli.lifecycle("apply", report, tmp_path, sha)
    cli.lifecycle("plan", report, tmp_path)
    cli.lifecycle("apply", report, tmp_path, sha)
    assert not plan.exists() and calls.count("apply") == 1
    cli.lifecycle("drift", report, tmp_path)
    assert not plan.exists()


def test_studio():
    from streamlit.testing.v1 import AppTest

    ui = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "frontend/Home.py"),
        default_timeout=20,
    ).run()
    ui.sidebar.radio[0].set_value("AWS Network Studio").run()
    assert not ui.exception and ui.metric[0].value == "23"
    ui.selectbox[0].select("hybrid").run()
    assert not ui.exception and ui.metric[0].value == "115"


def test_edge():
    tf = build(NetworkSpec(**EXAMPLES["edge"]))["terraform"]["resource"]
    for kind in ["aws_cloudfront_distribution", "aws_globalaccelerator_accelerator"]:
        assert tf[kind]["main"]["enabled"] is False
    assert tf["aws_lb_listener"]["main"]["protocol"] == "HTTPS"
    assert tf["aws_vpclattice_service_network"]["main"]["auth_type"] == "AWS_IAM"
    with pytest.raises(ValueError):
        NetworkSpec(**(EXAMPLES["edge"] | {"account": "111111111111"}))
    with pytest.raises(ValueError):
        NetworkSpec(
            **(
                EXAMPLES["edge"]
                | {
                    "client_vpn": EXAMPLES["edge"]["client_vpn"]
                    | {"cidr": "10.50.0.0/22"}
                }
            )
        )


def test_preserve_unmanaged_config(tmp_path):
    path = tmp_path / "main.tf.json"
    path.write_text("existing")
    with pytest.raises(ValueError):
        cli.lifecycle("plan", build(NetworkSpec(**BASE)), tmp_path)
    assert path.read_text() == "existing"
