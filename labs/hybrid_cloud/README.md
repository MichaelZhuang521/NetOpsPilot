# Australian Enterprise Hybrid Cloud Network

Plan a Sydney hub with Melbourne, Brisbane and Perth branches, AWS Sydney and Azure Australia East. Run from the repository root with Python 3.10+.

    python labs/hybrid_cloud/main.py labs/hybrid_cloud/sites.json > main.tf.json 2> peers.json

Use an empty working directory for any Terraform validation. Copy only main.tf.json there. With Terraform and registry access, run `terraform init -backend=false` then `terraform validate`. Review the plan in a sandbox subscription before any provisioning. Cloud resources may incur costs. Never commit state.

The compiler rejects overlapping networks and reserves two /24s in each cloud for apps and operations. The Terraform resources implement isolated networks only. The separate peer register describes intended Sydney-only exchange. It creates no routes, gateways, tunnels or circuits. Sorting site names determines the example ASNs, so review renumbering when adding a site.

## Design exercise

For production design, replace example ASNs with allocated values. Terminate redundant VPNs on separate edge routers, limit inbound announcements to registered prefixes and test path withdrawal per peer. Avoid transitive branch access by default. Record observed convergence time and compare it with an agreed recovery target. Physical circuits and failover require separate testing.
