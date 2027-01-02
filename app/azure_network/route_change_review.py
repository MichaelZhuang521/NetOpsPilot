"""Compare two normalized Azure NIC route snapshots against one explicit policy."""
from ipaddress import IPv4Address, IPv4Network, summarize_address_range

from .route_review import review_routes

STATES = ('MATCH', 'DIFFERENT', 'UNKNOWN')


def _intervals(segments):
    for segment in segments:
        network = IPv4Network(segment['prefix'])
        yield int(network.network_address), int(network.broadcast_address), segment


def _compare_segments(before, after):
    """Intersect two exact ordered CIDR partitions without visiting individual IPs."""
    left, right = iter(_intervals(before)), iter(_intervals(after))
    a, b = next(left, None), next(right, None)
    while a is not None and b is not None:
        lo, hi = max(a[0], b[0]), min(a[1], b[1])
        if lo <= hi:
            prev, curr = a[2], b[2]
            for network in summarize_address_range(IPv4Address(lo), IPv4Address(hi)):
                yield dict(
                    prefix=str(network), before_status=prev['status'],
                    after_status=curr['status'],
                    before_winning_routes=prev['winning_routes'],
                    after_winning_routes=curr['winning_routes'],
                    evidence_changed=prev['winning_routes'] != curr['winning_routes'])
        # Advance at least one iterator; advancing both on equal endpoints is essential.
        a_end, b_end = a[1], b[1]
        if a_end <= b_end:
            a = next(left, None)
        if b_end <= a_end:
            b = next(right, None)


def review_route_change(before, after, policy):
    """Report status transitions and winning-evidence changes, not rollout approval."""
    old = review_routes(before, policy)
    new = review_routes(after, policy)
    findings = []
    for prev, curr in zip(old['requirements'], new['requirements']):
        matrix = {f'{a}_TO_{b}': 0 for a in STATES for b in STATES}
        changes = []
        evidence_changed = 0
        for row in _compare_segments(prev['segments'], curr['segments']):
            count = IPv4Network(row['prefix']).num_addresses
            matrix[f"{row['before_status']}_TO_{row['after_status']}"] += count
            if row['evidence_changed']:
                evidence_changed += count
            if row['before_status'] != row['after_status'] or row['evidence_changed']:
                changes.append(row)
        regression = matrix['MATCH_TO_DIFFERENT'] + matrix['MATCH_TO_UNKNOWN']
        recovery = matrix['DIFFERENT_TO_MATCH'] + matrix['UNKNOWN_TO_MATCH']
        findings.append(dict(
            id=curr['id'], prefix=curr['prefix'], before_status=prev['status'],
            after_status=curr['status'], transition_address_counts=matrix,
            regressed_addresses=regression, recovered_addresses=recovery,
            evidence_changed_addresses=evidence_changed, changed_segments=changes))
    return dict(review_only=True, status='REVIEW_REQUIRED', scope=old['scope'],
                summary=dict(regression_requirements=sum(f['regressed_addresses'] > 0 for f in findings),
                             recovery_requirements=sum(f['recovered_addresses'] > 0 for f in findings),
                             changed_evidence_requirements=sum(f['evidence_changed_addresses'] > 0 for f in findings)),
                before_summary=old['summary'], after_summary=new['summary'],
                ignored_invalid_routes=dict(before=old['ignored_invalid_routes'], after=new['ignored_invalid_routes']),
                requirements=findings,
                limitations=old['limitations'] + [
                    'Both snapshots must match the same policy scope. Their order, timestamps and freshness are supplied by the operator.',
                    'MATCH to DIFFERENT or UNKNOWN is regression evidence; DIFFERENT or UNKNOWN to MATCH is recovery evidence, not measured service recovery.',
                    'Evidence changes can preserve policy status. Unchanged status is not proof of reachability or rollout safety. Counts are per requirement; overlapping policies are not globally summed.'])
