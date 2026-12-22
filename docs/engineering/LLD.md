# Low-level design | Offline evaluator

Run `python -m labs.review [input-directory]` from the repository root. The directory defaults to labs. The paths below are relative to that directory.

| Input | Function | Output invariant |
|---|---|---|
| au_compliance/sample.cfg and proposed.cfg | assess | Only the proposed snapshot is graded. Both snapshots have SHA-256 fingerprints. |
| digital_twin/network.json | check | Every resilient pair has one baseline path and one result per failed link. |
| hybrid_cloud/sites.json | compile_plan | No pair of prefixes overlaps. Each cloud gets apps and ops. |
| firewall_factory/sample.acl | migrate | PAN-OS worksheet preserves the normalised ordered rows. |

The evaluator decodes text using the host default encoding. Use UTF-8 and LF. A replacement counts as one deleted and one inserted line. Record ID hashes sorted JSON before insertion of the ID. It identifies the output, not the reviewer. Store the commit SHA separately.

## Failure contract

A review flag, failed intent or shadowed policy returns BLOCKED and exit 1. Otherwise the state is AWAITING_REVIEW and exit 0. Parser errors can exit without a record. Consumers must require a zero exit and the expected state from a fresh file. Never reuse a previous success. The review does not call any provisioning endpoint.
