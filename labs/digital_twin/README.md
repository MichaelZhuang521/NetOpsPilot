# Network Digital Twin

Run from the repository root with Python 3.10+.

    python labs/digital_twin/main.py labs/digital_twin/network.json > pilot.clab.yml 2> paths.json

The JSON topology is also YAML syntax. Inspect it before using Containerlab. A successful run checks six cases. Each path is a shortest undirected route. A resilient pair must remain connected when each individual link is removed. Isolation means no physical path. Guest is intentionally disconnected.

Delete the mel–core2 link in a copy and repeat. Exit 1 and an empty stdout indicate failed intent. Find the failed edge in paths.json. Restore the link and rerun. Treat any nonzero exit as a stop condition.

The generated Alpine nodes are unconfigured. The model does not simulate routing protocols, shared failure domains, ACLs or forwarding. Before approving routed changes, separately verify neighbour state, route selection, data-plane probes and convergence in a configured lab.
