"""Build a deterministic, offline change record. Never writes to devices."""
import difflib
import hashlib
import json
import sys
from pathlib import Path
from labs.au_compliance.main import assess
from labs.digital_twin.main import check
from labs.firewall_factory.main import migrate, parse_asa
from labs.hybrid_cloud.main import compile_plan

def review(root):
    def read(name):
        return (root/name).read_text()
    before = read('au_compliance/sample.cfg')
    after = read('au_compliance/proposed.cfg')
    checks = assess(after)
    tests, topology = check(json.loads(read('digital_twin/network.json')))
    tf, links = compile_plan(json.loads(read('hybrid_cloud/sites.json')))
    policy = migrate(parse_asa(read('firewall_factory/sample.acl')), 'panos')
    blocked = (any(r['status']=='review' for r in checks)
               or any(not t['passed'] for t in tests) or bool(policy['warnings']))
    digest = lambda value: hashlib.sha256(value.encode()).hexdigest()
    record = dict(before=digest(before), after=digest(after), compliance=checks,
                  changed_lines=sum(1 for l in difflib.ndiff(before.splitlines(),after.splitlines())
                                    if l.startswith(('+ ','- '))),
                  tests=tests, topology=topology, terraform=tf, peers=links, policy=policy,
                  state='BLOCKED' if blocked else 'AWAITING_REVIEW')
    record['id'] = digest(json.dumps(record,sort_keys=True))
    return record

if __name__=='__main__':
    report = review(Path(sys.argv[1] if len(sys.argv)>1 else 'labs'))
    print(json.dumps(report,indent=2))
    sys.exit(int(report['state']=='BLOCKED'))
