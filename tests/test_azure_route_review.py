import copy
import json
from pathlib import Path
import subprocess
import sys
from ipaddress import IPv4Network

import pytest
from app.azure_network.route_review import review_routes

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/azure_route_review'

@pytest.fixture
def evidence():
    return [json.loads((EXAMPLE/(name+'.json')).read_text()) for name in ('snapshot','policy')]


def test_incident(evidence):
    original=copy.deepcopy(evidence)
    report=review_routes(*evidence)
    assert report['review_only'] and report['status']=='REVIEW_REQUIRED'
    assert report['summary']==dict(MATCH=1,DIFFERENT=1,UNKNOWN=1)
    assert report['ignored_invalid_routes']==1
    result=report['requirements'][1]
    assert result['address_counts']==dict(MATCH=65280,DIFFERENT=256,UNKNOWN=0)
    assert [s['prefix'] for s in result['segments'] if s['status']=='DIFFERENT']==['10.2.40.0/24']
    assert evidence==original


def test_segments_complete_nonoverlapping(evidence):
    for r in review_routes(*evidence)['requirements']:
        p=IPv4Network(r['prefix']); seg=[IPv4Network(s['prefix']) for s in r['segments']]
        assert all(x.subnet_of(p) for x in seg)
        assert sum(x.num_addresses for x in seg)==p.num_addresses
        assert all(not x.overlaps(y) for i,x in enumerate(seg) for y in seg[i+1:])


def test_deterministic_allowlisted_output(evidence):
    expected=review_routes(*evidence)
    for d in evidence: d['irrelevant']='never-copy'
    evidence[0]['routes'].reverse();evidence[1]['requirements'].reverse()
    for row in evidence[0]['routes']: row['tags']='never-copy'
    assert review_routes(*evidence)==expected


def test_missing_coverage_unknown(evidence):
    evidence[0]['routes']=[]
    report=review_routes(*evidence)
    assert report['summary']['UNKNOWN']==3
    assert all(r['address_counts']['UNKNOWN']==65536 for r in report['requirements'])


def test_duplicate_active_hop_same_result(evidence):
    evidence[0]['routes'][6].update(next_hop_type='VirtualAppliance',next_hop_ip='10.0.1.4')
    assert review_routes(*evidence)['summary']==dict(MATCH=2,DIFFERENT=1,UNKNOWN=0)


def test_default_ipv4_range_no_enumeration(evidence):
    evidence[1]['requirements']=[dict(id='all',prefix='0.0.0.0/0',next_hop_type='VirtualAppliance',next_hop_ip='10.0.1.4')]
    r=review_routes(*evidence)['requirements'][0]
    assert sum(r['address_counts'].values())==2**32 and len(r['segments'])<100
    assert r['address_counts']['DIFFERENT']==65536+256
    assert r['address_counts']['UNKNOWN']==65536


def test_more_specific_invalid_ignored(evidence):
    evidence[0]['routes'][3]['state']='Invalid'
    assert review_routes(*evidence)['summary']==dict(MATCH=2,DIFFERENT=0,UNKNOWN=1)

@pytest.mark.parametrize('field,value',[('schema_version',True),('coverage','partial'),('subscription','other'),('resource_group','other'),('nic','other'),('routes',None)])
def test_bad_scope(evidence,field,value):
    evidence[0][field]=value
    with pytest.raises(ValueError): review_routes(*evidence)

@pytest.mark.parametrize('field,value',[('prefix','::/0'),('prefix','10.2.40.1/24'),('prefix','Storage'),('source','Other'),('state','Unknown'),('next_hop_type','VirtualNetworkServiceEndpoint'),('next_hop_ip','10.0.1.9'),('next_hop_type','VirtualAppliance')])
def test_bad_route(evidence,field,value):
    evidence[0]['routes'][3][field]=value
    with pytest.raises(ValueError): review_routes(*evidence)

@pytest.mark.parametrize('case',['duplicate_route','duplicate_req','missing_req','invalid_appliance','multicast_appliance','bad_req_prefix'])
def test_invalid_evidence(evidence,case):
    snapshot,policy=evidence
    if case=='duplicate_route': snapshot['routes'].append(copy.deepcopy(snapshot['routes'][0]))
    elif case=='duplicate_req': policy['requirements'].append(copy.deepcopy(policy['requirements'][0]))
    elif case=='missing_req': policy['requirements']=[]
    elif case=='invalid_appliance': policy['requirements'][0]['next_hop_ip']=None
    elif case=='multicast_appliance': policy['requirements'][0]['next_hop_ip']='224.0.0.1'
    elif case=='bad_req_prefix': policy['requirements'][0]['prefix']='10.2.0.0'
    with pytest.raises(ValueError): review_routes(*evidence)


def test_cli(evidence):
    p=subprocess.run([sys.executable,'-m','app.azure_network','route-review','--snapshot',str(EXAMPLE/'snapshot.json'),'--policy',str(EXAMPLE/'policy.json')],cwd=ROOT,capture_output=True)
    assert p.returncode==0 and json.loads(p.stdout)==review_routes(*evidence)
