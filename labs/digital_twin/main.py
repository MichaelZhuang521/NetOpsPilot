"""Check reachability and single-link survival, then export Containerlab topology."""
import json
import sys
import re
from collections import deque
from pathlib import Path

def path(edges, start, end):
    queue = deque([[start]])
    seen = {start}
    while queue:
        route = queue.popleft()
        if route[-1] == end:
            return route
        for edge in edges:
            if route[-1] in edge:
                for peer in sorted(edge - seen):
                    seen.add(peer)
                    queue.append(route+[peer])
    return []

def check(spec):
    nodes = spec['nodes']
    if not nodes or len(set(nodes)) != len(nodes) or any(
            not re.fullmatch('[a-z][a-z0-9-]*', n) for n in nodes):
        raise ValueError('Invalid node names')
    edges = [frozenset(e) for e in spec['links']]
    if len(set(edges)) != len(edges) or any(len(e)!=2 or not e <= set(nodes) for e in edges):
        raise ValueError('Invalid topology')
    ports = dict.fromkeys(nodes, 0)
    links = []
    for edge in edges:
        endpoints = []
        for node in sorted(edge):
            ports[node] += 1
            endpoints.append(f'{node}:eth{ports[node]}')
        links.append({'endpoints':endpoints})
    tests = []
    if not spec['intents']:
        raise ValueError('Missing intents')
    for a,b,mode in spec['intents']:
        if a==b or {a,b}-set(nodes) or mode not in ('isolated','reachable','resilient'):
            raise ValueError('Invalid intent')
        for down in [None]+(edges if mode=='resilient' else []):
            route = path([e for e in edges if e!=down],a,b)
            tests.append(dict(intent=[a,b,mode],down=sorted(down or []),route=route,
                              passed=bool(route)==(mode!='isolated')))
    topology = {'nodes':{n:{'kind':'linux','image':'alpine:3.20','cmd':'sleep infinity'}
                         for n in nodes},'links':links}
    return tests, {'name':'pilot','topology':topology}

if __name__ == '__main__':
    tests, lab = check(json.loads(Path(sys.argv[1]).read_text()))
    print(json.dumps(tests,indent=2),file=sys.stderr)
    if not all(t['passed'] for t in tests):
        sys.exit(1)
    print(json.dumps(lab,indent=2))
