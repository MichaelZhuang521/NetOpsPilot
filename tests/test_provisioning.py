import pytest
from app.models.schemas import ChangeRequest,DeviceTarget
from app.services.provisioning import build_plan

def test_vlan_plan():
    req=ChangeRequest(change_type='vlan',device=DeviceTarget(host='192.0.2.1'),parameters={'vlan_id':120,'name':'VOICE'})
    plan=build_plan(req)
    assert plan['commands']==['vlan 120',' name VOICE']
    assert plan['status']=='pending_approval'

def test_invalid_vlan_rejected():
    req=ChangeRequest(change_type='vlan',device=DeviceTarget(host='192.0.2.1'),parameters={'vlan_id':5000,'name':'BAD'})
    with pytest.raises(ValueError): build_plan(req)


@pytest.mark.parametrize("kind,parameters", [
    ("interface", {"interface": "Gi1/0/1", "description": "ok\nshutdown"}),
    ("interface", {"interface": "Gi1/0/1", "shutdown": "false"}),
    ("interface", {"interface": "Gi1/0/1", "description": "ok\x1b"}),
    ("vlan", {"vlan_id": True, "name": "bad"}),
    ("vlan", {"vlan_id": 20, "name": "bad\rshutdown"}),
    ("static_route", {"prefix": "2001:db8::/64", "next_hop": "192.0.2.1"}),
    ("static_route", {"prefix": "10.1.1.10/24", "next_hop": "192.0.2.1"}),
    ("static_route", {"prefix": "10.1.1.0/24", "next_hop": "224.0.0.1"}),
    ("vlan", {"vlan_id": 1, "name": "ok", "command": "shutdown"}),
])
def test_unsafe_or_invalid_parameters(kind, parameters):
    with pytest.raises(ValueError):
        build_plan(ChangeRequest(change_type=kind, device=DeviceTarget(host="192.0.2.1"), parameters=parameters))


def test_ios_static_route_mask():
    req = ChangeRequest(change_type="static_route", device=DeviceTarget(host="192.0.2.1"),
                        parameters={"prefix": "10.1.0.0/16", "next_hop": "192.0.2.1"})
    assert build_plan(req)["commands"] == ["ip route 10.1.0.0 255.255.0.0 192.0.2.1"]


def test_protected_one_time_execution(monkeypatch):
    from fastapi.testclient import TestClient
    from unittest.mock import Mock
    import app.main as api

    client = TestClient(api.app)
    send = Mock(return_value="ok")
    monkeypatch.setattr(api, "send_config", send)
    monkeypatch.setattr(api.settings, "allow_device_writes", True)
    monkeypatch.setattr(api.settings, "approval_secret", "test-secret-" * 4)
    headers = {"X-Approval-Secret": api.settings.approval_secret}
    plan = client.post("/api/v1/provision/preview", json={
        "change_type": "vlan", "device": {"host": "192.0.2.1"},
        "parameters": {"vlan_id": 120, "name": "VOICE"}}).json()
    path = "/api/v1/provision/" + plan["change_id"]
    assert client.post(path+"/approve", json={"approved_by":"reviewer"}).status_code == 403
    approval = client.post(path+"/approve", json={"approved_by":"reviewer"}, headers=headers)
    assert approval.status_code == 200
    assert client.post(path+"/approve", json={"approved_by":"reviewer"}, headers=headers).status_code == 409
    token = approval.json()["approval_token"]
    assert client.post(path+"/execute", params={"approval_token":token}, headers={"X-Approval-Secret":"wrong"}).status_code == 403
    assert client.post(path+"/execute", params={"approval_token":"wrong"}, headers=headers).status_code == 403
    send.assert_not_called()
    result = client.post(path+"/execute", params={"approval_token":token}, headers=headers)
    assert result.status_code == 200 and not result.json()["dry_run"]
    assert client.post(path+"/execute", params={"approval_token":token}, headers=headers).status_code == 403
    send.assert_called_once()
    assert "approval_token" not in result.json()
