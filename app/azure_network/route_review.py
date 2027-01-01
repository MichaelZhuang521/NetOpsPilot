"""Offline Azure NIC effective IPv4 route policy review (normalized input)."""
from collections import defaultdict
from ipaddress import IPv4Address, IPv4Network, summarize_address_range
import re

KINDS = ('VirtualNetwork', 'VNetPeering', 'VirtualNetworkGateway', 'VirtualAppliance', 'Internet', 'None')
SOURCES = ('Default', 'User', 'VirtualNetworkGateway')
TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')
COVERAGE = 'complete_active_ipv4_routes_without_endpoint_exceptions'


def _name(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError('Invalid normalized identifier')
    return value


def _net(value):
    if not isinstance(value, str) or '/' not in value or str(IPv4Network(value)) != value:
        raise ValueError('Expected canonical IPv4 prefix')
    return IPv4Network(value)


def _hop(row):
    kind = row.get('next_hop_type')
    if kind not in KINDS:
        raise ValueError('Unsupported next-hop type; endpoint exceptions are out of scope')
    ip = row.get('next_hop_ip')
    if kind == 'VirtualAppliance':
        if not isinstance(ip, str) or str(IPv4Address(ip)) != ip:
            raise ValueError('VirtualAppliance requires a canonical IPv4 next-hop address')
        addr = IPv4Address(ip)
        if addr.is_unspecified or addr.is_multicast or addr.is_loopback or addr.is_reserved:
            raise ValueError('Expected unicast appliance address')
    elif ip is not None:
        raise ValueError('Normalize non-appliance next-hop IP to null')
    return kind, ip


def _scope(obj):
    if not isinstance(obj, dict) or type(obj.get('schema_version')) is not int or obj['schema_version'] != 1:
        raise ValueError('Expected schema version 1 object')
    return {k: _name(obj.get(k)) for k in ('subscription', 'resource_group', 'nic')}


def _routes(snapshot):
    if snapshot.get('coverage') != COVERAGE or not isinstance(snapshot.get('routes'), list):
        raise ValueError('Declare complete supported active route evidence')
    routes, seen = [], set()
    if len(snapshot['routes']) > 4096:
        raise ValueError('Route evidence exceeds local review limit (4096 rows)')
    for row in snapshot['routes']:
        if not isinstance(row, dict) or row.get('state') not in ('Active', 'Invalid') or row.get('source') not in SOURCES:
            raise ValueError('Expected normalized route source and state')
        prefix, hop = _net(row.get('prefix')), _hop(row)
        key = (prefix, row['state'], row['source'], hop)
        if key in seen:
            raise ValueError('Duplicate normalized route')
        seen.add(key)
        if row['state'] == 'Active':
            routes.append((prefix, row['source'], hop))
    return routes, len(seen) - len(routes)


def _segments(target, routes):
    """Partition the target at active route boundaries; no sampling or host enumeration."""
    lo, hi = int(target.network_address), int(target.broadcast_address) + 1
    events = defaultdict(list)
    events[lo], events[hi] = [], []
    for route in routes:
        prefix = route[0]
        if prefix.overlaps(target):
            events[max(lo, int(prefix.network_address))].append((True, route))
            events[min(hi, int(prefix.broadcast_address) + 1)].append((False, route))
    bounds = sorted(events)
    active = defaultdict(set)
    for start, end in zip(bounds, bounds[1:]):
        address = IPv4Address(start)
        for entering, route in events[start]:
            bucket = active[route[0].prefixlen]
            if entering:
                bucket.add(route)
            else:
                bucket.remove(route)
                if not bucket:
                    del active[route[0].prefixlen]
        matches = active[max(active)] if active else ()
        hops = {r[2] for r in matches}
        winners = sorted([{'prefix': str(r[0]), 'source': r[1], 'next_hop_type': r[2][0], 'next_hop_ip': r[2][1]} for r in matches], key=lambda r: (r['prefix'], r['source'], r['next_hop_type'], r['next_hop_ip'] or ''))
        for segment in summarize_address_range(address, IPv4Address(end - 1)):
            yield segment, hops, winners


def review_routes(snapshot, policy):
    """Check every address in explicitly scoped policy prefixes against evidence."""
    scope = _scope(snapshot)
    if _scope(policy) != scope:
        raise ValueError('Policy and route evidence scope mismatch')
    routes, invalid = _routes(snapshot)
    targets = policy.get('requirements')
    if not isinstance(targets, list) or not 1 <= len(targets) <= 64:
        raise ValueError('Expected 1–64 explicit policy requirements')
    findings, ids = [], set()
    for req in targets:
        if not isinstance(req, dict):
            raise ValueError('Invalid requirement')
        name, prefix, expected = _name(req.get('id')), _net(req.get('prefix')), _hop(req)
        if name in ids:
            raise ValueError('Duplicate requirement ID')
        ids.add(name)
        parts = []
        for segment, hops, winners in _segments(prefix, routes):
            status = ('UNKNOWN' if len(hops) != 1 else 'MATCH' if expected in hops else 'DIFFERENT')
            reason = ('No covering active route' if not hops else 'Conflicting active equal-prefix next hops' if len(hops) != 1 else 'Expected next hop compared to active route evidence')
            parts.append(dict(prefix=str(segment), status=status, reason=reason, winning_routes=winners))
        counts = {s: sum(IPv4Network(p['prefix']).num_addresses for p in parts if p['status'] == s) for s in ('MATCH', 'DIFFERENT', 'UNKNOWN')}
        status = 'DIFFERENT' if counts['DIFFERENT'] else 'UNKNOWN' if counts['UNKNOWN'] else 'MATCH'
        findings.append(dict(id=name, prefix=str(prefix), expected_next_hop_type=expected[0], expected_next_hop_ip=expected[1], status=status, address_counts=counts, segments=parts))
    findings.sort(key=lambda row: row['id'])
    summary = {s: sum(row['status'] == s for row in findings) for s in ('MATCH', 'DIFFERENT', 'UNKNOWN')}
    return dict(review_only=True, status='REVIEW_REQUIRED', scope=scope, ignored_invalid_routes=invalid, summary=summary, requirements=findings,
                limitations=['Normalized operator-provided NIC evidence; scope, completeness and freshness are not independently verified.', 'IPv4 active route prefix selection only; inactive routes excluded, conflicting active equal-prefix hops remain UNKNOWN. No recomputation of Azure route preference, gateway propagation, endpoint exceptions, service tags or IPv6.', 'Policy overlaps evaluated independently. Route next hop does not prove traffic reaches the target, firewall rules, return path, appliance forwarding or service health.', 'No Azure calls, credentials, resource creation, plan or writes.'])
