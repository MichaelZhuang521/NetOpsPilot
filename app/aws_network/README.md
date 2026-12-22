# AWS Network Studio

Design a regional AWS network in NetOpsPilot. The browser, FastAPI and CLI use the same Pydantic schema and deterministic Terraform JSON compiler. Preview needs no credentials. Each profile describes a **new** VPC. Do not point this tool at the state of the older hybrid cloud lab.


## Locate a resource

Open the [54-type resource index](RESOURCES.md) or select **AWS Network Studio → hybrid** and search for `aws_route.app_b_vpn`. The definition in [routing](networking/routing.py) writes the resource. The request in [VPN](networking/vpn.py) supplies the destination prefix and gateway. The explorer shows the generated block and exports filtered JSON. Links follow main, so use a matching checkout.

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

Run `python -m app.aws_network.catalog > app/aws_network/RESOURCES.md` after moving a resource definition. Use CPython 3.12 for source tracing. Run `python -m pytest -q tests/test_aws_catalog.py tests/test_aws_network.py labs/test_portfolio.py`. Inspect address changes before updating the four configuration fingerprints. A renamed address can cause replacement.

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

Counts describe generated Terraform resources. They do not estimate cost. Every sample uses a dummy account. Replace **all** example IDs, addresses, names, targets and certificates before planning. Check AZ availability, service support, quotas and IAM permissions in the selected region.

### Addressing and routes

Choose an aligned RFC1918 /16 to /20. The first three /24 slots are edge, slots 4–6 app, 8–10 data and 12–14 inspection. The index in zones determines the slot. Reordering zones can replace live infrastructure. The data tier has no default route. isolated_acl permits local VPC traffic in both directions and denies other traffic by default. Security groups restrict endpoint and listener access. Target security groups remain the operator's responsibility.

With firewall enabled, app default routes traverse a same-AZ inspection endpoint before NAT. Edge route tables return app traffic through the same endpoint. The policy is alert-only. IPv6 and single NAT are rejected for this path. Private peer and transit routes bypass default-route inspection. WAF managed rules count matches. Add and test enforcement separately.

### External dependencies

- Peering assumes the same account and region. Configure the reverse route separately. TGW uses default association and propagation. RAM sharing is limited to the organisation.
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

Run `python -m pytest -q tests/test_aws_network.py labs/test_portfolio.py` with root requirements. The provider workflow validates all four profiles without cloud credentials. Unit tests use simulated execution for apply. No test certifies real AWS reachability. For unsupported resource types, export into a separately managed Terraform root, compose reviewed modules there and use its own lifecycle. The built-in CLI refuses additional Terraform files. Do not mix state owners.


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
