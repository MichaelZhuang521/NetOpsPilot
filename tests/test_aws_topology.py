import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.aws_network.compiler import build
from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.topology import lookup, route_table, to_dot, topology
from app.main import app


@pytest.mark.parametrize("profile", EXAMPLES)
def test_graph_is_complete_and_deterministic(profile):
    spec = NetworkSpec(**EXAMPLES[profile])
    graph = topology(spec)
    assert graph == topology(spec)
    nodes = {n["address"] for n in graph["nodes"]}
    assert len(nodes) == build(spec)["count"]
    assert all(e["source"] in nodes and e["target"] in nodes for e in graph["edges"])
    assert len({(e["source"], e["target"]) for e in graph["edges"]}) == len(graph["edges"])
    assert any(e["source"] == "aws_subnet.app_a" and e["target"] == "aws_vpc.main"
               and "vpc_id" in e["attributes"] for e in graph["edges"])
    assert "digraph network" in to_dot(graph)
    assert '"aws_vpc.main"' in to_dot(graph)
    assert len(route_table(spec)) >= len(spec.zones) * 3


def test_hybrid_route_priority():
    spec = NetworkSpec(**EXAMPLES["hybrid"])
    assert lookup(spec, "app_b", "10.1.1.53")["selected"]["route"] == "aws_route.app_b_vpn"
    assert lookup(spec, "app_b", "10.60.0.5")["selected"]["target_kind"] == "vpc_peering_connection_id"
    assert lookup(spec, "app_b", "8.8.8.8")["selected"]["route"] == "aws_route.app_b_inspect"
    assert lookup(spec, "edge_b", "10.50.5.10")["selected"]["route"] == "aws_route.edge_b_return"
    assert lookup(spec, "app_b", "10.50.8.10")["selected"]["target_kind"] == "local"
    assert lookup(spec, "data_b", "8.8.8.8")["status"] == "no_known_route"
    graph = topology(spec)
    assert any(e["source"] == "aws_route.app_b_inspect" and
               e["target"] == "aws_networkfirewall_firewall.main" for e in graph["edges"])
    with pytest.raises(ValueError, match="Unknown source subnet"):
        lookup(spec, "missing", "8.8.8.8")
    with pytest.raises(ValueError):
        lookup(spec, "app_b", "invalid")


def test_ipv6_and_shared_nat():
    spec = NetworkSpec(**EXAMPLES["dualstack"])
    assert lookup(spec, "app_b", "8.8.8.8")["selected"]["target"] == "${aws_nat_gateway.a.id}"
    result = lookup(spec, "app_b", "2001:4860:4860::8888")
    assert result["selected"]["target_kind"] == "egress_only_gateway_id"
    assert any("IPv6" in note for note in result["limitations"])


def test_api_and_cli():
    client = TestClient(app)
    payload = EXAMPLES["hybrid"]
    assert client.post("/api/v1/aws/topology", json=payload).json() == topology(NetworkSpec(**payload))
    response = client.post("/api/v1/aws/route-lookup", params={"subnet": "app_b", "destination": "10.1.1.53"}, json=payload)
    assert response.status_code == 200 and response.json()["selected"]["route"] == "aws_route.app_b_vpn"
    assert client.post("/api/v1/aws/route-lookup", params={"subnet": "missing", "destination": "1.1.1.1"}, json=payload).status_code == 422
    assert client.post("/api/v1/aws/routes", json=payload).status_code == 200
    output = subprocess.check_output([sys.executable, "-m", "app.aws_network", "route-lookup",
                                      "hybrid", "--subnet", "app_b", "--destination", "10.1.1.53"])
    assert json.loads(output) == response.json()


def test_ui_route_diagnostics():
    from streamlit.testing.v1 import AppTest
    from pathlib import Path

    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "frontend/Home.py"), default_timeout=30).run()
    ui.sidebar.radio[0].set_value("AWS Network Studio").run()
    ui.selectbox[0].select("hybrid").run()
    ui.selectbox(key="aws_route_source").select("app_b").run()
    ui.text_input(key="aws_route_dest").set_value("10.1.1.53").run()
    assert not ui.exception
    assert any("aws_route.app_b_vpn" in element.value for element in ui.json)
