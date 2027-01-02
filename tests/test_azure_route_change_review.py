import copy
from ipaddress import IPv4Network
import json
from pathlib import Path
import subprocess
import sys

import pytest
from app.azure_network.route_change_review import review_route_change

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples/azure_route_review'


@pytest.fixture
def data():
    return tuple(json.loads((EX / f'{name}.json').read_text())
                 for name in ('snapshot', 'after', 'policy'))


def test_incident_regression_and_recovery(data):
    original = copy.deepcopy(data)
    report = review_route_change(*data)
    assert report['status'] == 'REVIEW_REQUIRED' and report['review_only']
    assert report['summary'] == dict(regression_requirements=1, recovery_requirements=2,
                                     changed_evidence_requirements=3)
    results = {r['id']: r for r in report['requirements']}
    assert results['branch-inspection']['recovered_addresses'] == 256
    assert results['restricted-segment']['regressed_addresses'] == 256
    assert results['ambiguous-peer']['recovered_addresses'] == 65536
    assert report['before_summary']['DIFFERENT'] == report['after_summary']['DIFFERENT'] == 1
    assert results['restricted-segment']['changed_segments'][0]['prefix'] == '10.3.20.0/24'
    assert data == original


def test_exact_matrix_and_determinism(data):
    expected = review_route_change(*data)
    for r in expected['requirements']:
        assert sum(r['transition_address_counts'].values()) == IPv4Network(r['prefix']).num_addresses
        assert len(r['transition_address_counts']) == 9
    data[0]['routes'].reverse()
    data[1]['routes'].reverse()
    data[2]['requirements'].reverse()
    assert review_route_change(*data) == expected


def test_unchanged(data):
    before, _, policy = data
    report = review_route_change(before, before, policy)
    assert report['summary'] == dict(regression_requirements=0, recovery_requirements=0,
                                     changed_evidence_requirements=0)
    assert all(not r['changed_segments'] for r in report['requirements'])


def test_evidence_changes_same_status(data):
    before, _, policy = data
    after = copy.deepcopy(before)
    after['routes'][2]['source'] = 'Default'
    result = next(r for r in review_route_change(before, after, policy)['requirements']
                  if r['id'] == 'branch-inspection')
    assert result['regressed_addresses'] == result['recovered_addresses'] == 0
    assert result['evidence_changed_addresses'] == 65280
    assert all(r['before_status'] == r['after_status'] for r in result['changed_segments'])


def test_lost_evidence_is_regression(data):
    before, after, policy = data
    after['routes'] = []
    reports = review_route_change(before, after, policy)['requirements']
    assert sum(r['transition_address_counts']['MATCH_TO_UNKNOWN'] for r in reports) == 130816


def test_default_no_host_iteration(data):
    before, after, policy = data
    policy['requirements'] = [dict(id='all', prefix='0.0.0.0/0',
                                   next_hop_type='VirtualAppliance', next_hop_ip='10.0.1.4')]
    result = review_route_change(before, after, policy)['requirements'][0]
    assert sum(result['transition_address_counts'].values()) == 2**32
    assert len(result['changed_segments']) < 100


@pytest.mark.parametrize('field,value',[('nic','other'),('coverage','partial'),('schema_version',True)])
def test_reject_bad_after_scope(data,field,value):
    data[1][field] = value
    with pytest.raises(ValueError):
        review_route_change(*data)


def test_cli(data):
    args = [sys.executable,'-m','app.azure_network','route-change-review',
            '--before',str(EX/'snapshot.json'),'--after',str(EX/'after.json'),
            '--policy',str(EX/'policy.json')]
    p = subprocess.run(args,cwd=ROOT,capture_output=True)
    assert p.returncode == 0 and json.loads(p.stdout) == review_route_change(*data)
    assert subprocess.run(args+['--snapshot',str(EX/'snapshot.json')],cwd=ROOT,
                          capture_output=True).returncode == 2
