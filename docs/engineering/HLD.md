# High-level design | Sydney change review

**Decision.** Give a network engineer a reproducible way to challenge a proposed change before scheduling a window. The demonstration moves logging from 192.0.2.10 to 192.0.2.20. The reviewer needs evidence that management access, branch redundancy and policy ordering were considered.

```mermaid
flowchart TD
  A[Sanitised inputs] --> B[Offline review]
  B --> C[IOS evidence]
  B --> D[Cloud plan]
  B --> E[Link failures]
  B --> F[Policy worksheet]
  C --> G[Review record]
  D --> G
  E --> G
  F --> G
  G --> H[Independent reviewer]
```

The four checks run on independent fixtures. A topology result cannot prove reachability to the log collector. The operator must confirm receipt separately. Keeping evaluation local removes the need for credentials during code review. The existing Streamlit audit store and FastAPI provisioning service remain separate trust boundaries. No review state authorises a device write.

## Availability and privacy

A failed runner delays review without affecting forwarding. Recover by checking out the reviewed commit and restoring the same inputs. Keep real configurations, topology and reports on encrypted restricted storage. Publish synthetic data only. A production deployment would require authenticated roles, immutable approvals and monitored workers.
