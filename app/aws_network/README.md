# AWS Network Studio

Design a regional AWS network in NetOpsPilot. The browser, FastAPI and CLI use the same Pydantic schema and deterministic Terraform JSON compiler. Preview needs no credentials. Each profile describes a **new** VPC. Do not point this tool at the state of the older hybrid cloud lab.


## Locate a resource

Open the [58-type resource index](RESOURCES.md) or select **AWS Network Studio → hybrid** and search for `aws_route.app_b_vpn`. The definition in [routing](networking/routing.py) writes the resource. The request in [VPN](networking/vpn.py) supplies the destination prefix and gateway. The explorer shows the generated block and exports filtered JSON. Links follow main, so use a matching checkout.

| Area | Source |
|---|---|
| VPC, addressing, hybrid and private connectivity | [Networking](networking/) |
| ACLs, groups, inspection and WAF | [Security](security/) |
| Aliases and forwarding | [DNS](dns/) |
| Targets and listeners | [Load balancing](load_balancing/) |
| Distribution and acceleration | [Edge](edge/) |
| S3 traffic logging | [Monitoring](monitoring/) |
| Prefix ownership | [IPAM](ipam/) |

Use GET /api/v1/aws/catalog for profile counts and POST /api/v1/aws/inventory with a network specification for addresses and source links. Both work offline. The compiler shares one schema, validation layer and API across modules.

```bash
python -m app.aws_network catalog
python -m app.aws_network inventory hybrid
terraform -chdir="$HOME/pilot-sydney" show -json | python -m app.aws_network compare network.json --state -
```

Compare reads Terraform state JSON locally and prints address sets. It ignores data sources and does not compare attributes. Module prefixes and instance keys must match exactly. Treat state, addresses and output as sensitive. Never upload a state file to the API.

### Optional read-only discovery

Install boto3 in the local virtual environment. Configure short-lived credentials and a specification with the owning account and region. Run only for a VPC you administer.

```bash
python -m app.aws_network discover network.json --vpc-id vpc-0123456789abcdef0
```

The CLI checks STS caller identity and VPC ownership before continuing with paginated EC2 reads. It returns resource IDs for the VPC, subnets, route tables, ACLs, security groups, internet gateways, NAT gateways and endpoints. This includes unmanaged resources. It does not import resources or modify state. See [the fixed read operations](discovery.py) when preparing least-privilege credentials.

### Maintaining the index

Run `python -m app.aws_network.catalog > app/aws_network/RESOURCES.md` after moving a resource definition. Use CPython 3.12 for source tracing. Run `python -m pytest -q tests/test_aws_catalog.py tests/test_aws_network.py labs/test_portfolio.py`. Inspect address changes before updating the configuration fingerprints. A renamed address can cause replacement.

## Try it locally

From the repository root, install the root requirements in a Python 3.12 virtual environment and run `streamlit run frontend/Home.py`. Select **AWS Network Studio**. Edit the JSON and inspect the subnet table, routes and warnings. Download network.json to preserve editable input. main.tf.json is the generated deployment configuration. Never paste credentials into the editor.

The offline CLI needs only Python 3.10+ and Pydantic 2.6 or later within version 2.

```bash
python -m app.aws_network example hybrid > network.json
python -m app.aws_network preview network.json
python -m app.aws_network export network.json > main.tf.json
```

The local API exposes GET /api/v1/aws/examples and POST /api/v1/aws/preview. Use a single example object as the POST body. Return fields include terraform, warnings, count and sha256. Invalid inputs return 422. The API exposes no AWS execution route. Keep the existing application on a trusted host.

## Profiles and design choices

| Profile | Resource instances | Scope |
|---|---:|---|
| private | 23 | Sydney, two AZs, public edge route, private app and isolated data subnets, S3 gateway endpoint. No public IP auto-assignment or NAT. |
| dualstack | 51 | IPv6, app egress-only gateway, single NAT, NLB, PrivateLink service, interface endpoints and private DNS |
| hybrid | 115 | Three AZs, zonal NAT and inspection, peering, TGW, RAM, VPN, DX association, Resolver, ALB, WAF, IPAM and flow logs |
| edge | 47 | ACM-backed ALB, CloudFront, Global Accelerator, Client VPN, Cloud WAN attachment and VPC Lattice association |
| tgw_policy | 39 | VPC and VPN with separate TGW ingress route tables, VPC propagation, explicit remote route and blackhole prefix |

Counts describe generated Terraform resources. They do not estimate cost. Every sample uses a dummy account. Replace **all** example IDs, addresses, names, targets and certificates before planning. Check AZ availability, service support, quotas and IAM permissions in the selected region.

### Addressing and routes

Choose an aligned RFC1918 /16 to /20. The first three /24 slots are edge, slots 4–6 app, 8–10 data and 12–14 inspection. The index in zones determines the slot. Reordering zones can replace live infrastructure. The data tier has no default route. isolated_acl permits local VPC traffic in both directions and denies other traffic by default. Security groups restrict endpoint and listener access. Target security groups remain the operator's responsibility.

With firewall enabled, app default routes traverse a same-AZ inspection endpoint before NAT. Edge route tables return app traffic through the same endpoint. The policy is alert-only. IPv6 and single NAT are rejected for this path. Private peer and transit routes bypass default-route inspection. WAF managed rules count matches. Add and test enforcement separately.

### External dependencies

- Peering assumes the same account and region. Configure the reverse route separately. TGW uses default association and propagation unless the explicit VPN policy is selected. RAM sharing is limited to the organisation.
- Site-to-Site VPN requires a public customer gateway and BGP. Configure both customer tunnels separately. DX attaches an existing compatible gateway. Provide circuits, VIFs and return routing externally. Cloud WAN requires an existing core network and attachment policy. Add segment routes separately.
- Resolver forwarding requires reachable DNS targets. Private zone aliases use app plus the zone name. Gateway endpoints attach to app tables only. Verify service availability for each selected interface endpoint.
- ALB and NLB listen internally on 80 or on 443 with a regional ACM certificate. Backends listen on 8080 without TLS. Provide healthy targets. PrivateLink service connection requests require acceptance and separate consumer permissions.
- Client VPN uses mutual TLS with split tunnelling. All holders of trusted client certificates are authorised for the app subnets, with outbound TCP 443 allowed by the endpoint group. Supply a controlled CA, revocation process and target ingress rules.
- CloudFront expects an existing HTTPS origin. Global Accelerator uses the internal load balancer. Both start disabled. Review edge exposure, TLS and access controls before enablement. Lattice creates an IAM-mode network and VPC association only. Supply service policies and services separately.
- The IPAM pool imports matching existing allocations. It does not allocate the VPC prefix. S3 flow logs require delivery permissions. Define retention, encryption policy and a bucket disposal procedure before operation.

## Change control

The bundled CLI is for isolated labs with a trusted local directory. Install Terraform 1.6+ and use a dedicated directory on encrypted storage outside Git. The provider is pinned to 6.75.0. Protect the directory against concurrent or untrusted writers. State and binary plans may contain VPN secrets. Use short-lived AWS credentials externally and verify the target account. The provider restricts the account ID. Never commit real inputs, state, plans or console logs.

```bash
python -m app.aws_network validate private --workdir "$HOME/pilot-validation"
# Use a separate, initially empty folder for each real deployment.
python -m app.aws_network plan network.json --workdir "$HOME/pilot-sydney"
terraform -chdir="$HOME/pilot-sydney" show change.tfplan
```

Validation downloads the provider and checks its schema. The validation directory belongs to the example account. Plan contacts AWS and stores a binary plan. Stop on unexpected deletions, replacements, public routes, cost or identity changes. Record the exact binary plan SHA-256 from the CLI in the approved change ticket. It differs from the preview digest. The digest detects file changes and does not establish reviewer identity.

Only after approval, run `python -m app.aws_network apply network.json --workdir "$HOME/pilot-sydney" --approve-sha256 REVIEWED_PLAN_DIGEST`. Apply runs the saved plan without a second prompt. The existing device-write switch does not govern this separate CLI. The API and dashboard cannot run this command.

Use `python -m app.aws_network drift network.json --workdir "$HOME/pilot-sydney"` for a refresh-only plan. Validation, drift and new plans invalidate the prior saved plan in that directory. Test DNS, endpoints, target health, routes, tunnel failover and log receipt independently. If recovery is required, restore the last reviewed input and inspect a fresh plan against current state. Never restore stale state to undo changes. For teardown, separately review a Terraform destroy plan, including log retention. Disabled resources may still cost money.

## Tests and boundaries

Run `python -m pytest -q tests/test_aws_network.py labs/test_portfolio.py` with root requirements. The provider workflow validates all bundled profiles without cloud credentials. Unit tests use simulated execution for apply. No test certifies real AWS reachability. For unsupported resource types, export into a separately managed Terraform root, compose reviewed modules there and use its own lifecycle. The built-in CLI refuses additional Terraform files. Do not mix state owners.


## Offline dependency topology and VPC route diagnostics

Network Studio now includes an interactive dependency graph and route diagnostics.
The graph is generated from the same Terraform JSON used for export, with a node
for every managed block and an edge for each internal reference. By default it
shows core VPC networking resources; select **Show all resource types** for the
full dependency graph. Export JSON for machine processing or Graphviz DOT for
engineering documentation. This is a design dependency graph: it is not a live
AWS network map, and edge direction is not packet direction.

Route diagnostics enumerate explicit VPC routes and the implicit IPv4 VPC-local
route, then select the longest matching CIDR prefix for a chosen source subnet
and destination IP. For example, in the hybrid design, `app_b` to `10.1.1.53`
selects the transit gateway VPN route, while `8.8.8.8` selects the inspection
endpoint. An isolated data subnet has no known internet route. Results are not
end-to-end reachability tests: security groups, NACLs, firewall enforcement,
provider-managed prefix lists, AWS-assigned IPv6 prefixes, remote route tables,
BGP and resource status are outside this offline analysis.

```bash
python -m app.aws_network topology hybrid > topology.json
python -m app.aws_network topology hybrid --dot > topology.dot
python -m app.aws_network routes hybrid
python -m app.aws_network route-lookup hybrid --subnet app_b --destination 10.1.1.53
# Optional: use Graphviz locally to render the engineering diagram
dot -Tsvg topology.dot -o topology.svg
```

REST endpoints (POST with a NetworkSpec JSON body):
- `/api/v1/aws/topology`: graph nodes, edges and limitations.
- `/api/v1/aws/routes`: normalized VPC route inventory.
- `/api/v1/aws/route-lookup?subnet=app_b&destination=10.1.1.53`: matched route,
  candidates and diagnostic limitations.

These features require no credentials, never contact AWS, and do not modify the
Terraform configuration or state. Validate actual routing and policy with
authorized AWS diagnostics before production use.


## Explicit Transit Gateway VPN route policy

The new `tgw_policy` design (39 generated resources) is a separate greenfield
IPv4 lab profile. Set `transit_policy: "explicit_vpn"` with `transit: true` and a
VPN definition to opt in. The compiler disables automatic default table
association and propagation, then explicitly configures two ingress tables:

| Ingress attachment | Associated table | Configured routes |
| --- | --- | --- |
| VPC | workload | static VPN remote prefix; optional more-specific blackholes |
| Site-to-Site VPN | onprem | VPC CIDR via explicit VPC propagation |

Unlike the original hybrid example, the workload table does not import arbitrary
BGP-learned VPN prefixes. The static route references the VPN's actual TGW
attachment ID, not the VPN connection ID. In the sample, `10.1.0.0/16` targets
the VPN and the narrower `10.1.128.0/17` is blackholed. More-specific matches
win among the generated routes. Keys for blackholes are stable per CIDR; avoid
changing them on an existing deployed stack without reviewing the plan.

```bash
python -m app.aws_network preview tgw_policy
python -m app.aws_network inventory tgw_policy
python -m app.aws_network topology tgw_policy --dot
python -m app.aws_network validate tgw_policy --workdir /tmp/netops-tgw-policy
```

In Streamlit, select **AWS Network Studio → tgw_policy**, then expand
**Transit Gateway route policy** to inspect associations, propagation and static
route blocks. The VPC-only route diagnostic still stops at the TGW next hop;
it does not simulate TGW forwarding.

This is **workload-side routing policy, not a stateful firewall or bidirectional
security boundary**. The on-premises table advertises the VPC CIDR; remote-origin
traffic is not filtered by the workload table. Confirm BGP/tunnel state, actual
route tables, return routes, security groups and NACLs before use. No VPN or
cloud resource is created by preview or validation. The opt-in policy currently
rejects IPv6, RAM sharing and Direct Connect, and overlapping/out-of-scope
blackholes. Existing profiles retain their prior configuration fingerprints.
Turning off default association/propagation on a deployed TGW can interrupt
connectivity; use a new lab, not a live stack.

Provider references: [TGW route](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/ec2_transit_gateway_route),
[VPN attachment attribute](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/vpn_connection),
[AWS TGW routing concepts](https://docs.aws.amazon.com/vpc/latest/tgw/how-transit-gateways-work.html).

## Existing VPC import review (offline, no state writes)

Use `import-review` to prepare an explicit, non-executable review manifest
before adopting existing VPC resources into Terraform. It does **not** import,
generate import commands/blocks, connect to AWS or modify Terraform state.

Three sanitized local inputs are required:

1. Discovery JSON from the read-only discovery CLI, including account, region,
   VPC and all eight resource categories.
2. A complete local `terraform show -json` state snapshot (not a plan); protect
   this file and never upload it to the API or commit it.
3. An explicit JSON object mapping compiled resource addresses to discovered
   resource IDs. The operator chooses these associations; names are never
   treated as proof of identity.

Reproduce with the bundled **synthetic** fixtures (dummy account/IDs and empty
state):

```bash
python -m app.aws_network import-review private \
  --discovery examples/aws_import/discovery.json \
  --state examples/aws_import/state.json \
  --mapping examples/aws_import/mapping.json
```

The manifest has three candidates in the sample, reports already-managed
addresses, outstanding supported addresses, unsupported addresses and counts
of discovered IDs not assigned. It includes the compiled configuration digest.
Scope mismatches, missing discovery categories, wrong ID types, duplicates,
unknown addresses, already-managed addresses/IDs (including nested modules),
and mappings without an existing or mapped VPC are rejected.

Supported single-ID resource types: VPC, subnet, route table, network ACL,
security group, internet gateway, NAT gateway and VPC endpoint. This is
not a complete import orchestrator: composite IDs, route table associations,
routes, security group rules and advanced resources are not handled yet.
An ID returned by discovery is not proof of ownership, freshness or matching
resource attributes. Even a valid review does not show whether Terraform would
replace, create, or modify other objects. Perform separate inventory/attribute
verification, secure state backup, independent review and a full plan against
a separately managed Terraform root before any import or apply. The built-in
deployment workflow does not consume this manifest.

## Existing VPC configuration review (offline)

After identifying candidate resource IDs, compare explicit design attributes
against a **sanitized, operator-normalized** snapshot. This is a separate
read-only check, not a Terraform refresh/plan or automatic import approval.

```bash
python -m app.aws_network config-review private \
  --discovery examples/aws_import/discovery.json \
  --attributes examples/aws_import/attributes.json \
  --mapping examples/aws_import/mapping.json
```

The sample reports four matches, one difference (public IPv4 assignment
enabled on the observed app subnet, disabled in the design), and one unknown
(VPC DNS hostnames not observed). Unmapped discovered subnets, unmapped
design addresses and mapped but unsupported resource types are listed separately.

The local snapshot format is version 1: `account`, `region`, `vpc`, and a
`resources` object with `aws_vpc` and `aws_subnet` arrays. Include one record
per ID in the corresponding discovery categories (even when attributes are
unknown). Each record contains `id`, `owner_id`, `vpc_id` and the following
allowlisted fields:

| Resource | Normalized field | Evidence source (operator-collected) |
|---|---|---|
| VPC | `cidr_block` | EC2 DescribeVpcs CidrBlock |
| VPC | `enable_dns_support`, `enable_dns_hostnames` | Separate DescribeVpcAttribute calls |
| Subnet | `cidr_block`, `availability_zone` | DescribeSubnets CidrBlock, AvailabilityZone |
| Subnet | `map_public_ip_on_launch`, `assign_ipv6_address_on_creation` | DescribeSubnets MapPublicIpOnLaunch, AssignIpv6AddressOnCreation |

Use standard regional AZ names from the same account (not cross-account AZ
IDs or Local Zones), canonical IPv4 CIDRs, and JSON booleans. Missing or
null fields mean UNKNOWN, never a default. IPv6 assignment is compared only
when explicitly set by the compiler; allocated IPv6 CIDRs are not evaluated.
The existing discovery CLI returns IDs only; the attribute snapshot is not
automatically collected. The same explicit mapping used by import review
can be reused; all mapped IDs must belong to the right discovery category.
A valid review is never an assertion of ownership, freshness, reachability,
state consistency, security or suitability for import. Secondary CIDRs,
routes, tags, security policies and replacement behavior are outside scope.
Do not commit real snapshots; this CLI never contacts AWS or modifies state.

## Existing VPC route table review (offline)

Use the independent `route-review` CLI to compare the compiled VPC IPv4
routing intent with an operator-normalized route table snapshot. This is
a configuration review, not a packet trace or a Terraform plan.

```bash
python -m app.aws_network route-review private \
  --discovery examples/aws_routes/discovery.json \
  --route-snapshot examples/aws_routes/route_snapshot.json \
  --mapping examples/aws_routes/mapping.json
```

The bundled synthetic incident demonstrates three independent issues:

- The edge subnet's intended default route to the mapped internet gateway
  is marked **BLACKHOLE** in the observed table.
- The application subnet lacks its explicit association, so its effective
  table falls back to the VPC main table instead of the intended app table.
- The app table contains an unexpected static default route. A propagated
  route is reported separately; its policy is not evaluated.

The local snapshot is schema version 1 with `coverage: "complete_ipv4"`,
account, region, VPC and `route_tables`. Include every discovered route table,
exactly one marked `main: true`, and the complete set of active **explicit
subnet** associations per table. The normalized records contain `id`,
`owner_id`, `vpc_id`, `main`, `explicit_subnet_ids` and `routes`. The latter
is the complete list of IPv4 CIDR routes (not IPv6 or prefix-list routes).
The operator must verify completeness, stable associations and consistent
collection scope. Do not represent a partial capture as complete.

Normalize from `DescribeRouteTables`: use `RouteTableId`, `OwnerId`,
`VpcId`, `Associations` (the main flag and explicit subnet IDs), and
`Routes`. For each IPv4 CIDR route, capture canonical `DestinationCidrBlock`
as `destination`, `State` as `state` (active/blackhole), and `Origin` as
`origin` (CreateRoute = static; CreateRouteTable = local;
EnableVgwRoutePropagation = propagated). Record the actual next-hop ID or
the literal local as `target`; use null for unavailable/unsupported IDs.
This command does not make those AWS API calls. The ID-only discovery CLI
does not capture route attributes.

Statuses: MATCH, DIFFERENT (target or origin), MISSING, BLACKHOLE,
UNKNOWN (missing target identity or unresolved intended expression) and
UNEXPECTED (extra static IPv4 route). Additional local/propagated routes,
unmapped tables and subnets, and association mismatches are separate
report sections. A matching destination alone is not a match; no target
identity is inferred from tags or names. Route expressions such as a
firewall endpoint, unassigned NAT or TGW IDs remain unknown. An implicit
main-table fallback is not an explicit association even when its table
matches. Only mapped tables are compared, and the review never approves
a change. IPv6, prefix-list routes, gateway associations, secondary local
CIDR policy, TGW forwarding, routing protocols, SGs, NACLs and end-to-end
connectivity are outside scope. Protect real snapshots and do not commit them.

## Offline security group rule review

Compare the compiled group's IPv4 TCP/UDP policy tuples with an explicitly
mapped local normalized snapshot (including observed all-protocol IPv4 rules).
The hybrid incident fixture demonstrates a broader endpoint ingress rule and an
extra all-protocol egress rule; load balancer backend CIDRs are expanded and
compared individually.

```bash
python -m app.aws_network sg-review hybrid --discovery examples/aws_security_groups/discovery.json --sg-snapshot examples/aws_security_groups/sg_snapshot.json --mapping examples/aws_security_groups/mapping.json
```

See [the schema and incident walkthrough](../../examples/aws_security_groups/README.md).
Each finding is MATCH, MISSING or UNEXPECTED. A broader extra carries references to
the intended tuples it fully contains, and 0.0.0.0/0 tuples are flagged.
Unmapped groups and explicit out-of-scope rule counts remain visible. This is an
exact tuple review, not a proof of equivalent policy or effective exposure.
No AWS calls, Terraform state, plan or changes; IPv6, ICMP, prefix lists, group
references and actual group attachments are outside the comparison.

## Offline explicit Transit Gateway route policy review

Compare the `explicit_vpn` design against a normalized, explicitly mapped
local TGW snapshot. The review checks default association and propagation flags,
the VPC/VPN ingress table associations, propagation membership, and effective
IPv4 CIDR route tuples including intentional blackholes. Unexpected attachments,
tables and routes and explicit out-of-scope counts remain visible.

```bash
python -m app.aws_network tgw-review tgw_policy --tgw-snapshot examples/aws_tgw_review/tgw_snapshot.json --mapping examples/aws_tgw_review/mapping.json
```

See [the incident fixture and input contract](../../examples/aws_tgw_review/README.md).
Only the explicit-VPN design is supported. This is an offline review of
operator-normalized evidence, not API discovery, Terraform drift or a proof
of bidirectional isolation. No changes or deletion commands are generated.

## Offline network ACL rule and subnet association review

Use `nacl-review` to compare the compiler's custom ACL policy against explicitly
mapped observed ACL IDs and normalized complete subnet membership. For each
numbered rule slot the tool compares action, protocol, CIDR, and applicable
ports or ICMP fields. It reports earlier observed rules containing a later
rule's match set, mismatched associations, mistaken mapping to the default ACL,
and unresolved AWS-assigned IPv6 prefixes as UNKNOWN rather than MATCH.

```bash
python -m app.aws_network nacl-review hybrid --discovery examples/aws_nacl_review/discovery.json --nacl-snapshot examples/aws_nacl_review/nacl_snapshot.json --mapping examples/aws_nacl_review/mapping.json
```

The [synthetic isolation incident](../../examples/aws_nacl_review/README.md)
includes normalization requirements, expected results and limitations. The CLI
uses only local input; API, Streamlit and Terraform generation are unchanged.
No actual ACL policy, return path or end-to-end connectivity is verified.
