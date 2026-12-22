"""Translate a narrow, ordered IPv4 policy subset into review worksheets."""
from ipaddress import IPv4Address
import json
import sys
from pathlib import Path

FIELDS = {
    'asa': ('source','destination','protocol','port','action'),
    'panos': ('source','destination','protocol','destination-port','action'),
    'fortios': ('srcaddr','dstaddr','protocol','dport','action')}
ACTIONS = {'asa':['deny','permit'],'panos':['deny','allow'],'fortios':['deny','accept']}

def parse_asa(text):
    rules = []
    acl = None
    for i, line in enumerate(text.splitlines(),1):
        parts = line.split()
        if not parts or line.startswith('!'):
            continue
        if (len(parts)!=11 or parts[0]!='access-list' or parts[2]!='extended'
                or parts[5]!='host' or parts[7]!='host' or parts[9]!='eq'
                or acl not in (None,parts[1])):
            raise ValueError(f'Manual review required at line {i}')
        acl = parts[1]
        rules.append(dict(zip(FIELDS['asa'],[parts[6],parts[8],parts[4],int(parts[10]),parts[3]])))
    return {'vendor':'asa','rules':rules}

def normalise(doc):
    vendor = doc['vendor']
    fields = FIELDS[vendor]
    if set(doc)!={'vendor','rules'} or not doc['rules']:
        raise ValueError('Missing rules or unsupported metadata')
    rows = []
    for i,rule in enumerate(doc['rules'],1):
        if set(rule)!=set(fields):
            raise ValueError(f'Review fields in rule {i}')
        src,dst,proto,port,action = (rule[k] for k in fields)
        if (proto not in ('tcp','udp') or type(port)!=int or not 1<=port<=65535
                or not isinstance(src,str) or not isinstance(dst,str)):
            raise ValueError(f'Invalid service or address at rule {i}')
        rows.append((str(IPv4Address(src)),str(IPv4Address(dst)),proto,port,
                     ACTIONS[vendor].index(action)))
    return rows

def migrate(doc,target):
    rows = normalise(doc)
    seen = {}
    warnings = []
    output = []
    for i,row in enumerate(rows,1):
        key = row[:-1]
        if key in seen:
            warnings.append({'shadowed':i,'first_match':seen[key]})
        seen.setdefault(key,i)
        output.append(dict(zip(FIELDS[target],(*key,ACTIONS[target][row[-1]]))))
    candidate = {'vendor':target,'rules':output}
    if normalise(candidate)!=rows:
        raise ValueError('Round trip failed')
    return {'worksheet':candidate,'warnings':warnings,'requires_review':True,
            'hosts':sorted({ip for r in rows for ip in r[:2]})}

if __name__=='__main__':
    file = Path(sys.argv[1])
    data = file.read_text()
    try:
        doc = parse_asa(data) if file.suffix=='.acl' else json.loads(data)
        print(json.dumps(migrate(doc, sys.argv[2]),indent=2))
    except (ValueError,KeyError,TypeError) as err:
        sys.exit(f'Conversion blocked: {err}')
