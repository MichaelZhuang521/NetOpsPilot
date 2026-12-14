from app.services.analyzer import analyze_snapshot

def test_down_interface_detected():
    snap={'name':'sw1','host':'192.0.2.1','raw':{'show interfaces':'Gi1/0/1 is up, line protocol is up\nGi1/0/2 is down, line protocol is down'}}
    result=analyze_snapshot(snap)
    assert len(result['interfaces'])==2
    assert result['risks'][0]['severity']=='warning'
