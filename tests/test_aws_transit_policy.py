"""Check explicit TGW route policy without cloud credentials."""
from copy import deepcopy
from ipaddress import ip_address, ip_network

import pytest
from fastapi.testclient import TestClient

from app.aws_network.compiler import build
from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.topology import topology
from app.main import app


def resources(**patch):
    spec = NetworkSpec(**(deepcopy(EXAMPLES["tgw_policy"]) | patch))
    return build(spec)["terraform"]["resource"]


def test_explicit_tgw_resources():
    r = resources()
    tgw = r["aws_ec2_transit_gateway"]["main"]
    assert tgw["default_route_table_association"] == "disable"
    assert tgw["default_route_table_propagation"] == "disable"
    attachment = r["aws_ec2_transit_gateway_vpc_attachment"]["main"]
    assert attachment["transit_gateway_default_route_table_association"] is False
    assert attachment["transit_gateway_default_route_table_propagation"] is False
    assert set(r["aws_ec2_transit_gateway_route_table"]) == {"workload", "onprem"}
    association = r["aws_ec2_transit_gateway_route_table_association"]
    assert association["workload"]["transit_gateway_attachment_id"] == "${aws_ec2_transit_gateway_vpc_attachment.main.id}"
    assert association["onprem"]["transit_gateway_attachment_id"] == "${aws_vpn_connection.main.transit_gateway_attachment_id}"
    assert association["workload"]["transit_gateway_route_table_id"] == "${aws_ec2_transit_gateway_route_table.workload.id}"
    assert association["onprem"]["transit_gateway_route_table_id"] == "${aws_ec2_transit_gateway_route_table.onprem.id}"
    propagation = r["aws_ec2_transit_gateway_route_table_propagation"]
    assert set(propagation) == {"vpc_to_onprem"}
    assert propagation["vpc_to_onprem"] == {
       "transit_gateway_attachment_id": "${aws_ec2_transit_gateway_vpc_attachment.main.id}",
       "transit_gateway_route_table_id": "${aws_ec2_transit_gateway_route_table.onprem.id}",
    }


def test_explicit_policy_longest_prefix_and_stable_keys():
    routes = resources()["aws_ec2_transit_gateway_route"]
    assert routes["remote"]["transit_gateway_attachment_id"] == "${aws_vpn_connection.main.transit_gateway_attachment_id}"
    blackhole = routes["deny_10_1_128_0_17"]
    assert blackhole["blackhole"] is True and "transit_gateway_attachment_id" not in blackhole
    def lookup(ip):
        return max((r for r in routes.values() if ip_address(ip) in ip_network(r["destination_cidr_block"])),
                   key=lambda r: ip_network(r["destination_cidr_block"]).prefixlen, default=None)
    assert lookup("10.1.5.5") == routes["remote"]
    assert lookup("10.1.200.1") == blackhole
    assert lookup("10.2.0.1") is None
    a = resources(transit_blackholes=["10.1.4.0/24", "10.1.128.0/17"])
    b = resources(transit_blackholes=["10.1.128.0/17", "10.1.4.0/24"])
    assert a == b


@pytest.mark.parametrize("patch", [
    {"transit": False}, {"vpn": None}, {"ipv6": True},
    {"share_with": "111111111111"},
    {"dx_gateway": "01234567-0123-0123-0123-0123456789ab"},
    {"transit_policy": "default"},
    {"transit_blackholes": ["10.1.0.0/16"]},
    {"transit_blackholes": ["10.2.0.0/24"]},
    {"transit_blackholes": ["10.1.0.0/25", "10.1.0.0/24"]},
    {"transit_blackholes": ["10.1.0.1/24"]},
])
def test_invalid_policy(patch):
    with pytest.raises(ValueError):
        resources(**patch)


def test_api_graph_and_ui():
    values = EXAMPLES["tgw_policy"]
    assert TestClient(app).post("/api/v1/aws/preview", json=values).json()["count"] == 39
    graph = topology(NetworkSpec(**values))
    assert any(edge["source"] == "aws_ec2_transit_gateway_route.remote" and edge["target"] == "aws_vpn_connection.main" for edge in graph["edges"])
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"frontend/Home.py"), default_timeout=30).run()
    ui.sidebar.radio[0].set_value("AWS Network Studio").run()
    ui.selectbox[0].select("tgw_policy").run()
    assert not ui.exception
    assert ui.metric[0].value == "39"
    assert any("Transit Gateway route policy" in e.label for e in ui.expander)
