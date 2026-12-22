# Method of procedure | CHG-LAB-001

**Owner** Lab engineer. **Witness** Independent reviewer. **Window** 30 minutes. **Impact** Local files only.

1. Record the commit with `git rev-parse HEAD`. Start with a clean checkout and Python 3.10+. Keep ALLOW_DEVICE_WRITES=false.
2. Run `python -m unittest labs.test_portfolio -v`. Stop on failure.
3. Run `git diff --no-index labs/au_compliance/sample.cfg labs/au_compliance/proposed.cfg`. Exit 1 is expected for differences. Confirm only the logging destination changes.
4. Run `python -m labs.review > review.json`. Stop on nonzero exit. Verify six observed controls, six passing topology cases, five peers and no shadow warnings.
5. Record the ID in the RFC. Ask the witness to reproduce it from the same commit. Discard mismatched records and follow the rollback plan.
6. Close as a simulation. A live change needs separate approval and evidence of event delivery.
