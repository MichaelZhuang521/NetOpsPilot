import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest
from app.services.upgrade_review import review_upgrade

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/cisco_upgrade'

@pytest.fixture
def snapshots():
    return [json.loads((EXAMPLE / (name+'.json')).read_text()) for name in ('before','after')]


def healthy(snapshots):
    a, b = snapshots
    b = copy.deepcopy(a)
    b.update(captured_at='2026-12-31T00:20:00+00:00', version='17.9.5')
    return a, b


def test_incident(snapshots):
    originals = copy.deepcopy(snapshots)
    report = review_upgrade(*snapshots, '17.9.5')
    assert report['status'] == 'BLOCKED' and report['review_only']
    assert report['summary'] == dict(MATCH=6, BLOCK=4, REVIEW=0, UNKNOWN=0)
    assert {c['section'] for c in report['checks'] if c['status']=='BLOCK'} == {'interface','route','adjacency','cpu'}
    assert snapshots == originals


def test_good(snapshots):
    a,b = healthy(snapshots)
    assert review_upgrade(a,b,'17.9.5')['status']=='CHECKS_PASSED'
    assert review_upgrade(a,b,'17.12.1')['status']=='BLOCKED'
    assert review_upgrade(a,b,'17.9.5',20)['status']=='BLOCKED'


def test_missing_unknown(snapshots):
    a,b = healthy(snapshots)
    b['interfaces'][0]['oper'] = None
    b['adjacencies'][0]['state'] = None
    b['cpu_5min_percent'] = None
    r=review_upgrade(a,b,'17.9.5')
    assert r['status']=='REVIEW_REQUIRED' and r['summary']['UNKNOWN']==3


def test_changed_inventory(snapshots):
    a,b = healthy(snapshots)
    b['interfaces'].pop(0)
    b['adjacencies'].pop(0)
    b['ipv4_global_routes'].append('203.0.113.0/24')
    assert review_upgrade(a,b,'17.9.5')['summary'] == dict(MATCH=8,BLOCK=2,REVIEW=1,UNKNOWN=0)


def test_existing_issues(snapshots):
    a,b = healthy(snapshots)
    for s in [a,b]:
        s['interfaces'][0]['oper']='down'
        s['adjacencies'][0]['state']='not_established'
    assert review_upgrade(a,b,'17.9.5')['summary']['REVIEW']==2


def test_order_and_allowlist(snapshots):
    x=review_upgrade(*snapshots,'17.9.5')
    for s in snapshots:
        s['private_note']='do not copy'
        for k in ['ipv4_global_routes','interfaces','adjacencies']: s[k].reverse()
        for row in s['interfaces']: row['description']='do not copy'
    assert x==review_upgrade(*snapshots,'17.9.5')


@pytest.mark.parametrize('field,value', [('schema_version',True),('platform','cisco_asa'),('coverage','partial'),('captured_at','2026-12-31T00:00:00'),('captured_at','2026-12-30T00:00:00+00:00'),('device','other'),('version',''),('cpu_5min_percent',True),('cpu_5min_percent',101),('ipv4_global_routes',['192.0.2.1/24']),('ipv4_global_routes',['0.0.0.0/0']*2),('interfaces',[]),('adjacencies',None)])
def test_invalid_scope(snapshots,field,value):
    snapshots[1][field]=value
    with pytest.raises(ValueError): review_upgrade(*snapshots,'17.9.5')


@pytest.mark.parametrize('case', ['duplicate_iface','duplicate_peer','bad_admin','bad_oper','inconsistent_iface','bad_peer','bad_state','missing_ospf_interface','bgp_interface','other_protocol'])
def test_invalid_rows(snapshots,case):
    b=snapshots[1]
    if case=='duplicate_iface': b['interfaces'].append(b['interfaces'][0])
    elif case=='duplicate_peer': b['adjacencies'].append(b['adjacencies'][0])
    elif case=='bad_admin': b['interfaces'][0]['admin']='unknown'
    elif case=='bad_oper': b['interfaces'][0]['oper']='unknown'
    elif case=='inconsistent_iface': b['interfaces'][0]['admin']='down'
    elif case=='bad_peer': b['adjacencies'][0]['peer']='::1'
    elif case=='bad_state': b['adjacencies'][0]['state']='full'
    elif case=='missing_ospf_interface': b['adjacencies'][1].pop('interface')
    elif case=='bgp_interface': b['adjacencies'][0]['interface']='Gi1/0/1'
    elif case=='other_protocol': b['adjacencies'][0]['protocol']='isis'
    with pytest.raises(ValueError): review_upgrade(*snapshots,'17.9.5')


def test_cli(snapshots,tmp_path):
    cli=[sys.executable,'-m','app.services.upgrade_review',str(EXAMPLE/'before.json'),str(EXAMPLE/'after.json'),'--expected-version','17.9.5']
    p=subprocess.run(cli,cwd=ROOT,capture_output=True)
    assert p.returncode==2 and json.loads(p.stdout)==review_upgrade(*snapshots,'17.9.5')
    a,b=healthy(snapshots); target=tmp_path/'post.json'; target.write_text(json.dumps(b)); cli[4]=str(target)
    assert subprocess.run(cli,cwd=ROOT,capture_output=True).returncode==0
    b['cpu_5min_percent']=None;target.write_text(json.dumps(b))
    assert subprocess.run(cli,cwd=ROOT,capture_output=True).returncode==3
