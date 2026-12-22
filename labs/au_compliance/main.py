"""Assess IOS-style configuration evidence without printing source lines."""
import re
import json
import sys
from pathlib import Path

RULES = {
    'AAA': ('aaa new-model', 'Review administrative access and emergency accounts.'),
    'CLOCK': ('ntp server .+', 'Verify trusted time sources and synchronisation.'),
    'LOG': ('logging host .+', 'Verify delivery to the central collector.'),
    'SNMP': ('snmp-server group \\S+ v3 priv.*', 'Check SNMPv3 privacy and remove community access.'),
    'BACKUP': ('archive', 'Verify an encrypted off-device backup and test restoration.'),
    'SSH': ('ip ssh version 2', 'Verify SSHv2 and restrict all VTY lines to SSH.')}
    
def assess(config):
    lines = [line.rstrip() for line in config.splitlines()]
    results = []
    for control,(pattern,action) in RULES.items():
        evidence = [i for i,line in enumerate(lines,1) if re.fullmatch(pattern,line)]
        conflict = []
        if control == 'SNMP':
            conflict = [i for i,line in enumerate(lines,1) if line.startswith('snmp-server community ')]
        if control == 'SSH':
            blocks = re.findall(r'^line vty [^\n]*((?:\n[ \t]+[^\n]*)*)',config,re.M)
            if not blocks or any(re.findall(r'^\s*transport input (.+)$',b,re.M)!=['ssh'] for b in blocks):
                evidence = []
        results.append(dict(control=control, lines=evidence, conflicts=conflict,
                            status='observed' if evidence and not conflict else 'review',
                            follow_up=action))
    return results

if __name__ == '__main__':
    results = assess(Path(sys.argv[1]).read_text())
    print(json.dumps(results,indent=2))
    sys.exit(int(any(r['status']=='review' for r in results)))
