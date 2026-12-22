# Firewall Migration Factory

Run from the repository root with Python 3.10+.

    python labs/firewall_factory/main.py labs/firewall_factory/sample.acl fortios > assessment.json
    python -c "import json; print(json.dumps(json.load(open('assessment.json'))['worksheet']))" > rules.json
    python labs/firewall_factory/main.py rules.json panos

Use asa, fortios or panos as target. The input is one ASA extended ACL with literal IPv4 host pairs and numeric TCP/UDP destination ports, or a worksheet produced here. Each worksheet is a simplified interchange format. Native PAN-OS and FortiOS exports need manual preparation. Unsupported syntax, NAT, ranges, groups and mixed ACLs block conversion. Separate source files by ACL. For the existing ASA candidate XML workflow see the repository root.

## Review before migration

1. Compare the ordered action list and host inventory. Resolve all shadowed entries.
2. Map interfaces, zones, address objects and service definitions in a separate design. Check pre/post NAT addresses and implicit defaults explicitly.
3. Rehearse permitted and denied flows in a vendor lab. Compare logs and rule hit counters to the source.
4. Stop on any discrepancy. Keep the old policy and routing available for rollback.

The round trip checks the represented fields only. A worksheet cannot be loaded on a firewall.
