import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from app.aws_network.compiler import build
from app.aws_network.examples import EXAMPLES
from app.aws_network.model import NetworkSpec
from app.aws_network.nacl_review import _covers, _expected, _rule, review_network_acls

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/aws_nacl_review'


@pytest.fixture
def inputs():
    return (NetworkSpec(**EXAMPLES['hybrid']), *[json.loads((EXAMPLE / name).read_text()) for name in
             ('discovery.json', 'nacl_snapshot.json', 'mapping.json')])


def test_incident(inputs):
    original = copy.deepcopy(inputs)
    report = review_network_acls(*inputs)
    assert report['review_only'] and report['status'] == 'REVIEW_REQUIRED'
    assert report['summary']['rules'] == dict(MATCH=1, DIFFERENT=1, MISSING=0, UNEXPECTED=2, UNKNOWN=0)
    assert report['summary']['associations'] == dict(MATCH=2, DIFFERENT=0, MISSING=1, UNEXPECTED=1, UNKNOWN=0)
    assert report['summary']['properties']['MATCH'] == 1
    deny = next(r for r in report['rules'] if r['number'] == 110)
    assert deny['covering_earlier_observed_rules'] == [{'number': 50, 'action': 'allow'}, {'number': 100, 'action': 'allow'}]
    assert inputs == original


def test_order_and_privacy(inputs):
    original = review_network_acls(*inputs)
    spec, discovery, snapshot, mapping = inputs
    snapshot['network_acls'].reverse()
    for acl in snapshot['network_acls']:
        acl['subnet_ids'].reverse()
        acl['rules'].reverse()
        acl['secret'] = 'not-output'
        for row in acl['rules']:
            row['description'] = 'not-output'
    assert review_network_acls(spec, discovery, snapshot, dict(reversed(list(mapping.items())))) == original


def test_missing_and_unknown(inputs):
    del inputs[3]['aws_subnet.data_a']
    inputs[2]['network_acls'][1]['rules'].pop(1)
    report = review_network_acls(*inputs)
    assert report['summary']['rules']['MISSING'] == 1
    assert report['summary']['associations']['UNKNOWN'] == 2  # both unlinked ends
    assert report['summary']['associations']['MATCH'] == 1


def test_default_mapping_flag(inputs):
    inputs[3]['aws_network_acl.main'] = 'acl-00000001'
    assert review_network_acls(*inputs)['properties'][0]['status'] == 'DIFFERENT'


def test_exact_match_review_only(inputs):
    snapshot = inputs[2]['network_acls']
    selected = snapshot[1]
    selected['rules'] = [row for row in selected['rules'] if row['number'] == 100]
    selected['rules'][1]['action'] = 'allow'
    selected['subnet_ids'].remove(inputs[3]['aws_subnet.app_a'])
    snapshot[0]['subnet_ids'].append(inputs[3]['aws_subnet.app_a'])
    selected['subnet_ids'] += snapshot[2]['subnet_ids']
    snapshot[2]['subnet_ids'] = []
    report = review_network_acls(*inputs)
    assert report['summary']['rules']['MATCH'] == 2 and report['summary']['associations']['MATCH'] == 3
    assert report['status'] == 'REVIEW_REQUIRED'


@pytest.mark.parametrize('field,value', [('schema_version', True), ('coverage', 'partial'), ('account', '111111111111'),
                                         ('region', 'us-east-1'), ('vpc', 'vpc-00000002')])
def test_scope(inputs, field, value):
    inputs[2][field] = value
    with pytest.raises(ValueError):
        review_network_acls(*inputs)


@pytest.mark.parametrize('field,value', [('direction', 'input'), ('number', True), ('number', 32767), ('number', 0),
    ('action', 'permit'), ('protocol', True), ('protocol', '-1'), ('protocol', 256), ('cidr', '10.50.0.1/16'),
    ('cidr', '::'), ('cidr', '2001:0db8::/32'), ('cidr', 'fe80::%private-if/64'), ('from_port', 1), ('to_port', 65536), ('icmp_code', 3)])
def test_invalid_rule(inputs, field, value):
    inputs[2]['network_acls'][1]['rules'][0][field] = value
    with pytest.raises(ValueError):
        review_network_acls(*inputs)


@pytest.mark.parametrize('case', ['missing_acl', 'duplicate_acl', 'foreign_acl', 'owner', 'vpc', 'no_default',
    'two_defaults', 'duplicate_slot', 'duplicate_slot_cross_family', 'duplicate_subnet', 'unknown_subnet',
    'unassociated_subnet', 'invalid_flag', 'missing_rules', 'invalid_mapping', 'duplicate_mapping', 'unanchored', 'no_mapped_acl'])
def test_invalid_records(inputs, case):
    _, _, snapshot, mapping = inputs
    acls = snapshot['network_acls']
    if case == 'missing_acl': acls.pop()
    elif case == 'duplicate_acl': acls.append(copy.deepcopy(acls[0]))
    elif case == 'foreign_acl': acls[0]['id'] = 'acl-ffffffff'
    elif case == 'owner': acls[1]['owner_id'] = '111111111111'
    elif case == 'vpc': acls[1]['vpc_id'] = 'vpc-00000002'
    elif case == 'no_default': acls[0]['is_default'] = False
    elif case == 'two_defaults': acls[1]['is_default'] = True
    elif case == 'duplicate_slot': acls[1]['rules'].append(copy.deepcopy(acls[1]['rules'][0]))
    elif case == 'duplicate_slot_cross_family': acls[1]['rules'].append(dict(acls[1]['rules'][0], cidr='::/0'))
    elif case == 'duplicate_subnet': acls[2]['subnet_ids'].append(acls[1]['subnet_ids'][0])
    elif case == 'unknown_subnet': acls[1]['subnet_ids'].append('subnet-ffffffff')
    elif case == 'unassociated_subnet': acls[1]['subnet_ids'].pop()
    elif case == 'invalid_flag': acls[0]['is_default'] = 1
    elif case == 'missing_rules': del acls[0]['rules']
    elif case == 'invalid_mapping': mapping['aws_network_acl.main'] = 'acl-ffffffff'
    elif case == 'duplicate_mapping': mapping['aws_subnet.data_b'] = mapping['aws_subnet.data_a']
    elif case == 'unanchored': del mapping['aws_vpc.main']
    elif case == 'no_mapped_acl': del mapping['aws_network_acl.main']
    with pytest.raises(ValueError):
        review_network_acls(*inputs)


def row(proto, cidr='10.50.0.0/16', direction='ingress', number=100, **fields):
    return _rule(dict(direction=direction, number=number, protocol=proto, cidr=cidr, action='allow',
                      **(dict(from_port=None, to_port=None, icmp_type=None, icmp_code=None) | fields)))


@pytest.mark.parametrize('protocol,fields', [(6, {'from_port': 0, 'to_port': 65535}), (17, {'from_port': 53, 'to_port': 53}),
    (1, {'icmp_type': -1, 'icmp_code': -1}), (1, {'icmp_type': 8, 'icmp_code': 0}), (47, {}), (-1, {})])
def test_valid_protocols(protocol, fields):
    assert row(protocol, **fields)['protocol'] == protocol


@pytest.mark.parametrize('protocol,fields', [(6, {}), (17, {'from_port': 2, 'to_port': 1}),
    (6, {'from_port': False, 'to_port': 65535}), (1, {'icmp_type': -1, 'icmp_code': 0}),
    (1, {'icmp_type': 256, 'icmp_code': -1}), (47, {'from_port': 1, 'to_port': 1})])
def test_invalid_protocol_fields(protocol, fields):
    with pytest.raises(ValueError):
        row(protocol, **fields)


def test_cover_constraints():
    assert _covers(row(-1, '0.0.0.0/0', number=10), row(6, from_port=443, to_port=443))
    assert _covers(row(6, number=10, from_port=400, to_port=500), row(6, from_port=443, to_port=443))
    assert not _covers(row(6, number=10, from_port=400, to_port=442), row(6, from_port=443, to_port=443))
    assert not _covers(row(17, number=10, from_port=400, to_port=500), row(6, from_port=443, to_port=443))
    assert not _covers(row(-1, '::/0', number=10), row(-1))
    assert not _covers(row(-1, '0.0.0.0/0', number=10, direction='egress'), row(-1))
    assert not _covers(row(-1, '0.0.0.0/0', number=110), row(-1))
    assert _covers(row(58, '::/0', number=10, icmp_type=-1, icmp_code=-1), row(58, '2001:db8::/32', icmp_type=128, icmp_code=0))
    assert not _covers(row(1, number=10, icmp_type=8, icmp_code=0), row(1, icmp_type=8, icmp_code=-1))


def test_dualstack_dynamic_unknown():
    spec = NetworkSpec(**EXAMPLES['dualstack'])
    acls = _expected(build(spec))
    subnet_addresses = sorted(acls['aws_network_acl.main'][0])
    ids = {addr: f'subnet-{i:08x}' for i, addr in enumerate(subnet_addresses, 1)}
    scope = dict(account=spec.account, region=spec.region, vpc='vpc-00000001')
    discovery = dict(**scope, resources=dict(aws_vpc=[scope['vpc']], aws_subnet=list(ids.values()),
        aws_route_table=[], aws_network_acl=['acl-00000001', 'acl-00000002'], aws_security_group=[],
        aws_internet_gateway=[], aws_nat_gateway=[], aws_vpc_endpoint=[]))
    rules = [dict(rule, cidr='2001:db8::/56') if rule['cidr'].startswith('${') else rule
             for rule, _ in acls['aws_network_acl.main'][1].values()]
    def record(id, default, subs, rules):
        return dict(id=id, owner_id=spec.account, vpc_id=scope['vpc'], is_default=default, subnet_ids=subs, rules=rules)
    snapshot = dict(schema_version=1, **scope, coverage='complete_explicit_rules_and_subnet_associations', network_acls=[
        record('acl-00000001', True, [], []), record('acl-00000002', False, list(ids.values()), rules)])
    mapping = {'aws_vpc.main': scope['vpc'], 'aws_network_acl.main': 'acl-00000002', **ids}
    report = review_network_acls(spec, discovery, snapshot, mapping)
    assert report['summary']['rules']['UNKNOWN'] == 2
    assert report['summary']['rules']['MATCH'] == 2
    rules[1]['action'] = 'deny'
    report = review_network_acls(spec, discovery, snapshot, mapping)
    assert report['summary']['rules']['DIFFERENT'] == 1


def test_cli(inputs):
    command = [sys.executable, '-m', 'app.aws_network', 'nacl-review', 'hybrid']
    result = subprocess.run(command + ['--discovery', str(EXAMPLE / 'discovery.json'), '--nacl-snapshot',
        str(EXAMPLE / 'nacl_snapshot.json'), '--mapping', str(EXAMPLE / 'mapping.json')], cwd=ROOT, capture_output=True, check=True)
    assert json.loads(result.stdout) == review_network_acls(*inputs)
    invalid = subprocess.run(command, cwd=ROOT, capture_output=True)
    assert invalid.returncode and b'--nacl-snapshot' in invalid.stderr
