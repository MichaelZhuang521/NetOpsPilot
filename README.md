# NetOpsPilot

## [AWS Network Studio](app/aws_network/README.md)

Design AWS networks with the Streamlit editor, FastAPI or CLI. Try five Sydney examples spanning VPC, hybrid connectivity, private access, load balancing, DNS, inspection and edge services. Preview and export run offline. Deployment is a separate local Terraform workflow with a saved plan and digest check.

```bash
python -m app.aws_network preview private
python -m app.aws_network example hybrid
```

[Find AWS resources by type and source](app/aws_network/RESOURCES.md) · [Design guide and change procedure](app/aws_network/README.md) · [Tests](tests/test_aws_network.py) · [Provider validation](https://github.com/MichaelZhuang521/NetOpsPilot/actions/workflows/aws-network.yml)

## Australian network engineering portfolio

Start from the repository root with Python 3.10+ and synthetic data. No account, cloud spend or device access required.

```bash
python -m unittest labs.test_portfolio -v
python -m labs.review
```

| Project | Demonstration |
|---|---|
| [NetOpsPilot Enterprise](labs/review.py) | Combine the following four checks in a reproducible offline change record |
| [Australian Enterprise Hybrid Cloud](labs/hybrid_cloud/) | Generate Terraform JSON for two isolated networks and a separate BGP design register |
| [Firewall Migration Factory](labs/firewall_factory/) | Translate ordered host rules into review worksheets |
| [Network Digital Twin](labs/digital_twin/) | Find single-link failures and export a Containerlab topology |
| [Australian Network Compliance](labs/au_compliance/) | Trace six local IOS configuration indicators to evidence lines |

**Expected result** AWAITING_REVIEW. This is a lab gate only. Keep private inputs and reports outside the repository.

**Engineering pack** [HLD](docs/engineering/HLD.md) · [LLD](docs/engineering/LLD.md) · [MOP](docs/engineering/MOP.md) · [RFC](docs/engineering/RFC.md) · [RCA](docs/engineering/RCA.md) · [SOP](docs/engineering/SOP.md) · [Rollback](docs/engineering/Rollback-Plan.md) · [Tests](docs/engineering/Test-Plan.md)

## Platform overview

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

## CMDB 配置巡检分支

在 frontend/Home.py 侧栏选择「CMDB 配置巡检」，也可按下文单独启动。巡检在 Streamlit 进程中运行。

Python 3.12，单机实验版。启动后默认使用四台模拟设备，点击两次“下发采集任务”即可查看首次基线和第二次的 HTML 差异。演示模式不建立 SSH 连接。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pytest
python -m pytest -q
python -m streamlit run dashboard.py --server.address 127.0.0.1
```

### 对接 CMDB

通过受控的运行环境注入 SQLAlchemy 连接串 CMDB_URL，例如 sqlite:////srv/netops/cmdb.db。PostgreSQL 可使用 postgresql+psycopg 驱动，另装 psycopg[binary]。连接账号只需读取 devices 表或视图。已有表可参照下面的映射（按实际字段调整）。

```sql
CREATE VIEW devices AS
SELECT asset_id AS id, management_ip AS host, login_user AS username,
       login_password AS password, platform AS device_type
FROM network_assets;
```

id 应为唯一稳定的整数或字符串。列表只读取 id、host、device_type。执行时按 id 读取账号密码，核对地址和平台后以 SSH 22 连接。仅使用可信资产源，提前核验并登记运行用户的 known_hosts，使用具有查看配置权限的只读账号。当前要求视图可返回可用密码，尚未接入密码保险库。不要将凭据提交到 Git。

| device_type（忽略大小写） | 巡检范围 |
| --- | --- |
| Cisco / cisco_ios、cisco_nxos、cisco_asa | running-config |
| Juniper / juniper_junos | Junos set 格式 |
| Palo Alto / paloalto_panos | PAN-OS running |
| Fortinet / FortiGate | FortiOS full-configuration |

在 pilot/audit.py 中维护命令模板。未知类型不可下发。FortiOS 需预先允许完整输出，驱动跳过全局分页修改。分页和错误识别仅覆盖常见文本，需人工核验输出完整性、权限和虚拟系统范围。

### 存储与运行边界

- 设置 AUDIT_DIR 指向受保护的持久化目录（默认 .audit），演示和 CMDB 分别写入 demo 和 live。每个 CMDB 使用独立目录。history.db 保存批次、UTC 时间、状态和文件引用，每次采集创建独立子目录，包含 inspect.cli、成功时的 running.txt 和有基线时的 diff.html。
- 页面按顺序执行，显示当前设备和完成比例。刷新后可按批次查询已入库结果。没有后台队列或中断续跑。按设备 ID、地址和平台比较最近两次成功输出，忽略行尾换行差别，绿色新增、红色删除。保留历史文件以便追溯。
- 原始配置和报告可能包含敏感信息。仅限本机可信用户，未提供登录、静态加密或自动清理。使用权限为 0700 的专用目录和加密存储，限制备份和报告访问。切勿公开部署。
- 上轮的 pilot/ios.py 与 ntp.yml 为独立实验工具，未接入巡检页面。Ansible 另需 ansible-core、cisco.ios 和 ansible.netcommon。未做设备实测。CI 仅运行离线测试，不能证明厂商兼容性。

### AWS design topology and route diagnostics

AWS Network Studio includes a Terraform dependency graph, downloadable JSON/DOT
topology, and offline longest-prefix-match analysis of generated VPC routes.
See the [AWS engineering guide](app/aws_network/README.md#offline-dependency-topology-and-vpc-route-diagnostics)
for the CLI, API and limitations. No AWS account or cloud resources are needed.

### Safe lab provisioning and health analysis

The Cisco change planner validates typed inputs and rejects control characters
and unknown parameters. IPv4 static route commands use IOS network-mask syntax.
Live writes remain disabled by default. Before enabling them, configure an
operator-controlled **APPROVAL_SECRET** of at least 32 characters and send
`X-Approval-Secret` with approval and execution requests; the one-time approval
token is consumed before SSH execution. A failed execution requires a fresh
review after inspecting device state. These are lab safety controls, not a
multi-user authentication or authorization system. Keep the service on a
trusted management network and add proper identity, RBAC, TLS, SSH host-key
verification, durable audit storage and rollback controls before production use.

IOS/IOS-XE health reports now parse five-second, one-minute and five-minute CPU
rates, interface traffic bandwidth and utilization, CRC and error counters,
and recognizable IPv4 routing and neighbor entries. Unknown values remain
unknown; configured bandwidth is not guaranteed to equal negotiated speed.

To demonstrate these features without hardware, open **Cisco Discovery** in the
Streamlit UI and click **Analyze demo snapshot**. It analyzes a synthetic IOS
snapshot, displays interface metrics and findings, and exports a standalone
HTML report. No SSH connection is opened.


### Explicit Transit Gateway routing example

Try the `tgw_policy` profile for an IPv4 VPC-to-Site-to-Site VPN design with
separate TGW ingress route tables, explicit attachment association, VPC route
propagation, a scoped static VPN route, and a more-specific blackhole route.
See the [network engineering walkthrough](app/aws_network/README.md#explicit-transit-gateway-vpn-route-policy).

## NetBox to Ansible offline inventory lab

Convert a complete synthetic NetBox device API snapshot into a deterministic
static Ansible inventory. Scope the preview to one site; include active
Cisco IOS/IOS-XE devices with a valid primary IPv4 address, and report why
all other records were excluded.

```bash
python -m app.services.netbox_inventory --snapshot examples/netbox/devices.json --site sydney
python -m app.services.netbox_inventory --snapshot examples/netbox/devices.json --site sydney --inventory-only > /tmp/netbox-preview.json
ansible-inventory -i /tmp/netbox-preview.json --list
```

The example produces two eligible hosts, including `demo-syd-access-01` from
the Cisco offline health snapshot; four records are skipped. In Streamlit,
select **NetBox Inventory** and **Build inventory preview** to review and
download the same inventory. See [engineering walkthrough](docs/engineering/NETBOX-ANSIBLE-LAB.md).

### Offline AWS existing-resource import review

Before considering Terraform adoption, use the new local-only `import-review`
mode to check explicit address-to-ID mappings against a scoped discovery
snapshot and existing state. It detects duplicate/managed IDs, scope mismatches,
unsupported resources and outstanding addresses. See the
[import review lab](app/aws_network/README.md#existing-vpc-import-review-offline-no-state-writes)
for synthetic fixtures and limitations; no import or state change is executed.

### AWS VPC configuration review

Compare explicitly mapped VPC and subnet settings to a sanitized offline
attribute snapshot. The synthetic example highlights an unexpected public
IPv4 assignment setting and an unknown DNS flag, without accessing AWS.
See the [configuration review lab](app/aws_network/README.md#existing-vpc-configuration-review-offline).

```bash
python -m app.aws_network config-review private --discovery examples/aws_import/discovery.json --attributes examples/aws_import/attributes.json --mapping examples/aws_import/mapping.json
```

### AWS VPC route table review

Reproduce a synthetic incident with a blackhole default route, missing
explicit subnet association and unexpected static route. Review the
observed IPv4 configuration without connecting to AWS or applying changes.
See the [route table review lab](app/aws_network/README.md#existing-vpc-route-table-review-offline).

```bash
python -m app.aws_network route-review private --discovery examples/aws_routes/discovery.json --route-snapshot examples/aws_routes/route_snapshot.json --mapping examples/aws_routes/mapping.json
```

### Offline AWS security group policy review

Compare explicitly mapped IPv4 TCP/UDP and observed all-protocol rule tuples
against a synthetic normalized snapshot. Detect exact missing and unexpected
rules, extras that cover intended tuples, and public IPv4 source/destination
CIDRs without contacting AWS.

```bash
python -m app.aws_network sg-review hybrid --discovery examples/aws_security_groups/discovery.json --sg-snapshot examples/aws_security_groups/sg_snapshot.json --mapping examples/aws_security_groups/mapping.json
```

See [the synthetic incident walkthrough](examples/aws_security_groups/README.md)
for scope, schema, expected results and limitations. Exact tuple matching is
not semantic access equivalence or proof of reachability.

### Offline explicit Transit Gateway policy review

Compare explicitly mapped Transit Gateway attachment associations, route
propagations, default settings and effective IPv4 route tuples against the
explicit VPN design. The synthetic incident finds unintended VPN propagation
and an active route replacing the intended blackhole.

```bash
python -m app.aws_network tgw-review tgw_policy --tgw-snapshot examples/aws_tgw_review/tgw_snapshot.json --mapping examples/aws_tgw_review/mapping.json
```

See [the normalization contract and incident walkthrough](examples/aws_tgw_review/README.md).
No AWS calls or Terraform writes, and no claims of verified live reachability.

### Offline network ACL isolation review

Compare explicitly mapped custom ACL rule slots (IPv4/IPv6, ordered allow/deny)
and subnet associations against a local normalized snapshot. Reproduce an
unexpected early broad allow, a conflicting egress action and misplaced
subnets without any AWS connection or Terraform writes.

```bash
python -m app.aws_network nacl-review hybrid --discovery examples/aws_nacl_review/discovery.json --nacl-snapshot examples/aws_nacl_review/nacl_snapshot.json --mapping examples/aws_nacl_review/mapping.json
```

See [the isolation incident and snapshot contract](examples/aws_nacl_review/README.md).
Containment hints are not effective-policy or end-to-end access verification.

### Offline IOS/IOS-XE upgrade evidence review

Compare pre/post normalized interface, global IPv4 route, BGP/OSPF adjacency,
reported software version and five-minute CPU evidence. The synthetic incident
shows a reached software target with four service regressions, producing a
BLOCKED decision. No device access, upgrade or rollback automation.

```bash
python -m app.services.upgrade_review examples/cisco_upgrade/before.json examples/cisco_upgrade/after.json --expected-version 17.9.5
```

See [the upgrade incident and normalization contract](examples/cisco_upgrade/README.md).

### Azure NIC effective route review (offline)

Evaluate explicit IPv4 routing intent across complete policy prefixes against
normalized NIC effective-route evidence. The synthetic hub-and-spoke incident
finds a more-specific peering route bypassing the expected appliance, an
intentional drop and conflicting active route evidence. No Azure API or
Terraform changes are performed.

```bash
python -m app.azure_network route-review --snapshot examples/azure_route_review/snapshot.json --policy examples/azure_route_review/policy.json
```

See [the Azure routing incident and normalized contract](examples/azure_route_review/README.md).

Compare normalized pre/post snapshots against the same route policy, retaining
address-exact regressions even when overall summary counts hide them:

```sh
python -m app.azure_network route-change-review --before examples/azure_route_review/snapshot.json --after examples/azure_route_review/after.json --policy examples/azure_route_review/policy.json
```

This offline report includes a complete status-transition matrix, changed
winning-route evidence, and a synthetic change/rollback-review example. It
never approves deployment or calls Azure.
