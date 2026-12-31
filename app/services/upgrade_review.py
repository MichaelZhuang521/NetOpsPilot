"""Offline Cisco IOS/IOS-XE pre/post upgrade evidence comparison."""
from datetime import datetime
from ipaddress import IPv4Address, IPv4Network
import argparse
import json
from pathlib import Path
import re


_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/()-]{0,127}")


def _token(value):
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ValueError("Expected a normalized nonempty identifier")
    return value


def _ip(value):
    if not isinstance(value, str) or str(IPv4Address(value)) != value:
        raise ValueError("Expected a canonical IPv4 address")
    return value


def _network(value):
    if not isinstance(value, str) or '/' not in value or str(IPv4Network(value)) != value:
        raise ValueError("Expected a canonical IPv4 prefix")
    return value


def _time(value):
    if not isinstance(value, str):
        raise ValueError("Expected ISO-8601 timestamp with offset")
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Expected timezone-aware capture timestamp")
    return stamp


def _index(rows, normalize):
    if not isinstance(rows, list):
        raise ValueError("Expected complete normalized records")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid normalized record")
        key, value = normalize(row)
        if key in result:
            raise ValueError("Duplicate normalized record identity")
        result[key] = value
    return result


def _interface(row):
    name = _token(row.get('name'))
    admin, oper = row.get('admin'), row.get('oper')
    if admin not in ('up', 'down') or oper not in ('up', 'down', None) or admin == 'down' and oper == 'up':
        raise ValueError("Invalid interface state")
    return name, (admin, oper)


def _adjacency(row):
    protocol = row.get('protocol')
    if protocol not in ('bgp', 'ospf'):
        raise ValueError("Only BGP and OSPF adjacency evidence is supported")
    peer = _ip(row.get('peer'))
    interface = _token(row.get('interface')) if protocol == 'ospf' else None
    if protocol == 'bgp' and row.get('interface') is not None:
        raise ValueError("BGP adjacency uses peer identity, not interface")
    state = row.get('state')
    allowed = ('established', 'not_established', None) if protocol == 'bgp' else ('full', 'not_full', None)
    if state not in allowed:
        raise ValueError("Invalid normalized adjacency state")
    return (protocol, peer, interface), state


def _snapshot(data):
    if (not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1
            or data.get('platform') not in ('cisco_ios', 'cisco_xe')
            or data.get('coverage') != 'complete_interfaces_ipv4_global_routes_bgp_ospf'):
        raise ValueError("Snapshot must declare complete supported IOS evidence, schema version 1")
    cpu = data.get('cpu_5min_percent')
    if cpu is not None and (type(cpu) is not int or not 0 <= cpu <= 100):
        raise ValueError("Invalid five-minute CPU utilization")
    if not isinstance(data.get('ipv4_global_routes'), list):
        raise ValueError("Expected IPv4 global routes")
    prefixes = [_network(row) for row in data['ipv4_global_routes']]
    if len(set(prefixes)) != len(prefixes):
        raise ValueError("Duplicate route prefix")
    interfaces = _index(data.get('interfaces'), _interface)
    if not interfaces:
        raise ValueError("Interface evidence cannot be empty")
    return dict(device=_token(data.get('device')), platform=data['platform'], captured=_time(data.get('captured_at')),
                version=_token(data.get('version')), cpu=cpu, interfaces=interfaces,
                routes=set(prefixes), adjacencies=_index(data.get('adjacencies'), _adjacency))


def review_upgrade(before, after, expected_version, cpu_limit=80):
    """Compare normalized local evidence, never approve or execute a rollback."""
    a, b = _snapshot(before), _snapshot(after)
    expected_version = _token(expected_version)
    if a['device'] != b['device'] or a['platform'] != b['platform'] or a['captured'] >= b['captured']:
        raise ValueError("Device/platform must match and post capture must follow pre capture")
    if type(cpu_limit) is not int or not 1 <= cpu_limit <= 100:
        raise ValueError("CPU limit must be an integer percentage 1–100")
    checks = []
    def add(section, key, pre, post, status, reason):
        checks.append(dict(section=section, item=key, before=pre, after=post, status=status, reason=reason))
    add('version', 'expected_version', a['version'], b['version'], 'MATCH' if b['version'] == expected_version else 'BLOCK',
        'Post-reported version compared to the requested target')
    for name in sorted(set(a['interfaces']) | set(b['interfaces'])):
        pre, post = a['interfaces'].get(name), b['interfaces'].get(name)
        if pre is None: status, reason = 'REVIEW', 'New interface inventory member'
        elif post is None: status, reason = 'BLOCK', 'Previously observed interface missing'
        elif None in pre or None in post: status, reason = 'UNKNOWN', 'Operational state not observed'
        elif pre == ('up', 'up') and post != pre: status, reason = 'BLOCK', 'Previously healthy interface regressed'
        elif pre != post: status, reason = 'REVIEW', 'Interface state changed'
        elif pre == ('up', 'down'): status, reason = 'REVIEW', 'Pre-existing unhealthy interface'
        else: status, reason = 'MATCH', 'Interface state unchanged'
        add('interface', name, list(pre) if pre else None, list(post) if post else None, status, reason)
    for prefix in sorted(a['routes'] | b['routes']):
        pre, post = prefix in a['routes'], prefix in b['routes']
        status = 'MATCH' if pre and post else 'BLOCK' if pre else 'REVIEW'
        add('route', prefix, pre, post, status, 'Global IPv4 prefix presence; forwarding path not compared')
    for identity in sorted(set(a['adjacencies']) | set(b['adjacencies'])):
        pre, post = a['adjacencies'].get(identity), b['adjacencies'].get(identity)
        healthy = 'established' if identity[0] == 'bgp' else 'full'
        if identity not in a['adjacencies']: status, reason = 'REVIEW', 'New adjacency'
        elif identity not in b['adjacencies']: status, reason = 'BLOCK', 'Previously observed adjacency missing'
        elif pre is None or post is None: status, reason = 'UNKNOWN', 'Adjacency state not observed'
        elif pre == healthy and post != healthy: status, reason = 'BLOCK', 'Previously healthy adjacency regressed'
        elif pre != healthy or post != pre: status, reason = 'REVIEW', 'Pre-existing unhealthy or changed adjacency'
        else: status, reason = 'MATCH', 'Adjacency remains healthy'
        add('adjacency', list(identity), pre, post, status, reason)
    pre, post = a['cpu'], b['cpu']
    status = 'BLOCK' if post is not None and post >= cpu_limit else 'UNKNOWN' if pre is None or post is None else 'REVIEW' if pre >= cpu_limit else 'MATCH'
    add('cpu', 'five_minute_percent', pre, post, status, f'Post CPU at or above {cpu_limit}% blocks; missing data unknown')
    counts = {s: sum(c['status'] == s for c in checks) for s in ('MATCH', 'BLOCK', 'REVIEW', 'UNKNOWN')}
    decision = 'BLOCKED' if counts['BLOCK'] else 'REVIEW_REQUIRED' if counts['REVIEW'] or counts['UNKNOWN'] else 'CHECKS_PASSED'
    return dict(review_only=True, status=decision, device=a['device'], expected_version=expected_version, summary=counts,
                checks=checks, limitations=['Operator-normalized evidence; actual device identity, coverage and collection freshness not independently verified.',
                'Global IPv4 route presence only, not next hops, ECMP, VRFs, IPv6, forwarding, or application health.',
                'OSPF FULL is the selected expected state; non-FULL pre-existing neighbors require manual review.',
                'CPU thresholds are illustrative and not hardware/vendor validated. No network calls, upgrade, rollback commands or approval.'])


def main():
    from app.aws_network.import_review import load_review_json
    parser = argparse.ArgumentParser(description='Offline IOS pre/post upgrade evidence review')
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('--expected-version', required=True)
    parser.add_argument('--cpu-limit', type=int, default=80)
    args = parser.parse_args()
    try:
        report = review_upgrade(load_review_json(args.before), load_review_json(args.after), args.expected_version, args.cpu_limit)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return 2 if report['status'] == 'BLOCKED' else 3 if report['status'] == 'REVIEW_REQUIRED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
