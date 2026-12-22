import json
from pathlib import Path
import shutil
import tempfile
import unittest

from labs.review import review, assess, check, compile_plan, migrate, parse_asa

ROOT = Path(__file__).parent

class PortfolioTest(unittest.TestCase):
    def test_review(self):
        report = review(ROOT)
        self.assertEqual(report['state'],'AWAITING_REVIEW')
        self.assertEqual(report['id'], review(ROOT)['id'])
        self.assertNotEqual(report['before'],report['after'])
        self.assertEqual(report['changed_lines'],2)

    def test_block(self):
        with tempfile.TemporaryDirectory() as d:
            root = shutil.copytree(ROOT,Path(d)/'fixture')
            (root/'au_compliance/proposed.cfg').write_text('snmp-server community sensitive RO')
            record = review(root)
            self.assertEqual(record['state'],'BLOCKED')
            self.assertNotIn('sensitive',json.dumps(record))

    def test_cloud(self):
        plan = json.loads((ROOT/'hybrid_cloud/sites.json').read_text())
        tf, peers = compile_plan(plan)
        self.assertEqual(len(peers),5)
        self.assertEqual(tf['resource']['azurerm_subnet']['ops']['address_prefixes'],['10.60.1.0/24'])
        plan['aws'] = '10.1.0.0/20'
        with self.assertRaises(ValueError):
            compile_plan(plan)

    def test_outage(self):
        spec = json.loads((ROOT/'digital_twin/network.json').read_text())
        spec['links'].pop()
        tests,_ = check(spec)
        self.assertTrue(any(t['down'] and not t['passed'] for t in tests))
        spec['links'].append(['guest','syd'])
        self.assertFalse(check(spec)[0][-1]['passed'])

    def test_conversion(self):
        doc = parse_asa((ROOT/'firewall_factory/sample.acl').read_text())
        for target in ['fortios','panos']:
            first = migrate(doc,target)['worksheet']
            self.assertEqual(migrate(first,'asa')['worksheet'],doc)
        doc['rules'].append(doc['rules'][0])
        self.assertEqual(migrate(doc,'panos')['warnings'][0]['shadowed'],3)
        doc['rules'][0]['nat'] = True
        with self.assertRaises(ValueError):
            migrate(doc,'fortios')

    def test_unsupported(self):
        with self.assertRaises(ValueError):
            parse_asa('nat (inside,outside) dynamic interface')

    def test_partial_ssh(self):
        data = (ROOT/'au_compliance/sample.cfg').read_text()
        result = assess(data+'line vty 5 15\n transport input all\n')
        self.assertEqual(result[-1]['status'],'review')
