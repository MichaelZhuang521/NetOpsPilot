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
