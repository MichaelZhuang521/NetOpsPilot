# NetOpsPilot

**Enterprise Network Automation & Migration Platform** — Cisco discovery, Cisco ASA → Palo Alto migration, and policy-driven network provisioning.

> Portfolio-grade reference implementation. Lab-first: device writes are disabled unless explicitly enabled, reviewed, and approved. Validate generated firewall policy against vendor documentation and a representative lab before production use.

## Capabilities

- **Discovery & health:** Netmiko collection of interfaces, routes, ARP, CDP/LLDP, CPU/memory and interface counters; normalized JSON and HTML reports.
- **Inventory:** optional NetBox synchronization via `pynetbox`.
- **Firewall migration:** ASA object/service/ACL/NAT parsing into an intermediate representation; PAN-OS XML candidate generation; unsupported constructs and manual-review items are reported, never silently discarded.
- **Provisioning:** validated VLAN/interface/static-route/security-policy requests; preview and dry-run; explicit approval gate; SSH execution adapter and post-change verification hooks.
- **Automation:** Ansible playbooks for repeatable network tasks; FastAPI API; Streamlit operator UI.

## Architecture

`Streamlit UI → FastAPI → discovery / migration / provisioning services → Netmiko | NetBox | Ansible | PAN-OS API`

## Quick start

```bash
cp .env.example .env
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# In another terminal
streamlit run frontend/Home.py
```

API docs: http://localhost:8000/docs

## Lab-first setup

1. Configure credentials in environment variables or a secrets manager. Never commit credentials.
2. Start with `examples/cisco/` and `examples/asa/` fixtures; run tests before connecting devices.
3. Configure NetBox URL/token if desired.
4. Use a lab device and set `ALLOW_DEVICE_WRITES=true` only after reviewing the generated plan.
5. Each change must include an approval token returned by the preview/approval workflow.

## API overview

- `POST /api/v1/discovery/collect` — collect one or more Cisco devices.
- `POST /api/v1/migration/asa-to-panos` — parse ASA config and generate candidate PAN-OS XML + migration report.
- `POST /api/v1/provision/preview` — validate a change request and produce a plan.
- `POST /api/v1/provision/{change_id}/approve` — approve a reviewed change.
- `POST /api/v1/provision/{change_id}/execute` — execute only an approved change when writes are enabled.

## Safety model

- Read-only discovery by default.
- Writes are disabled by default (`ALLOW_DEVICE_WRITES=false`).
- Provisioning preview never logs into a device.
- Execution requires both global write enablement and an approval token.
- Back up configuration before changes; use maintenance windows and out-of-band access.
- The ASA converter intentionally supports a documented subset. Check `manual_review` and `unsupported` output before migration. It is not a one-click production migration tool.

## Supported starter conversion subset

- `object network` host / subnet / FQDN and `object-group network` network-object entries
- `access-list` permit/deny with source/destination network objects and `eq` service ports
- `nat` object-network static/dynamic statements (candidate output flagged for review)
- Interface nameif / security-level / IP address extraction

ASA syntax is extensive and version-dependent. Unsupported ACL operators, time ranges, identity NAT edge cases, VPN, routing, inspection policies, service groups and platform-specific features are surfaced for manual review.

## Tests

```bash
pytest -q
```

## Roadmap

- Persistent task history and RBAC; Celery/Redis job queue
- NetBox topology enrichment and scheduled polling
- PAN-OS API commit/validation adapter and Panorama support
- Richer ASA parser coverage, semantic equivalence checks and migration diff UI
- Nornir support, compliance rules and Git-backed configuration snapshots

## Resume project description

Designed and implemented a modular network automation platform integrating Netmiko, Ansible and NetBox; automated Cisco infrastructure discovery and health reporting; developed an intermediate-representation-based Cisco ASA to Palo Alto configuration migration workflow with unsupported-feature detection; and built approval-gated configuration provisioning with dry-run, audit logs and post-change verification.

## License

MIT. See [LICENSE](LICENSE).
