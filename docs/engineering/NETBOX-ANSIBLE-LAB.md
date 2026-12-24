# Lab: NetBox source-of-truth to Ansible inventory

## Purpose

Demonstrate how structured inventory can scope network automation without
contacting a production CMDB or network device. This is an offline candidate
inventory workflow, not a dynamic NetBox inventory plugin or deploy pipeline.

## Data contract and selection

The fixture is a synthetic complete response matching the shape of
`GET /api/dcim/devices/`: `count`, `next`, `previous` and `results`.
Supply a previously sanitized complete local export; the converter never
fetches pagination links. Use one explicit site slug. Only active devices
with platform slug `cisco-ios` or `cisco-ios-xe`, a safe unique hostname and
a usable primary IPv4 address with prefix are eligible. Both platforms use
the `cisco.ios.ios` Ansible network OS with `ansible.netcommon.network_cli`.
Adapt the exact platform slugs in a reviewed deployment to match your NetBox.
IPv6, ASA, virtual machines, credentials and other vendor collections are not
supported by this lab.

Unknown fields (including custom fields, comments, tokens and arbitrary
Ansible variables) are never copied. Duplicate IDs, eligible hostnames or
management addresses fail the entire preview. Partial pagination is rejected.
The result identifies exclusions by numeric ID and reason.

## Reproduction

From repository root:

```bash
python -m app.services.netbox_inventory --snapshot examples/netbox/devices.json --site sydney
python -m app.services.netbox_inventory --snapshot examples/netbox/devices.json --site sydney --inventory-only > /tmp/netbox-preview.json
ansible-inventory -i /tmp/netbox-preview.json --list
python -m pytest tests/test_netbox_inventory.py -q
```

The inventory contains `demo-syd-access-01` (192.0.2.10) and
`demo-syd-core-01` (192.0.2.11) in the `cisco` group. Both are reserved
documentation addresses. The first matches `examples/cisco/health_snapshot.json`.
The four omitted records demonstrate inactive status, unsupported platform,
wrong site and missing management address.

Open Streamlit's **NetBox Inventory** page to preview and download this file.
Then open **Cisco Discovery → Analyze demo snapshot** to inspect the matching
synthetic device telemetry, without SSH.

## Safety and production limits

Running the preview and `ansible-inventory --list` does not run a playbook or
connect to devices. Do not run the bundled live configuration playbook against
this output. A valid inventory only describes targets; it is not evidence that
addresses, reachability, device credentials, capabilities or configuration are
correct. Review inventory scope, secure authentication, host keys, policy and
change approval separately before any live use. Keep real exports outside Git
and never paste secrets into the UI.
