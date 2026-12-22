# Rollback plan | CHG-LAB-001

Trigger recovery on any failed test, unexpected difference, missing output or mismatch between reviewer IDs.

1. Stop the workflow. Mark the ticket blocked and preserve failed evidence separately.
2. Create a fresh working copy of the approved baseline. In that disposable copy only, replace proposed.cfg with sample.cfg. Leave the original proposal untouched.
3. Run the evaluator against the copy. Confirm identical before and after hashes, zero changed lines and all checks green. Compare the collector with 192.0.2.10.
4. If checks still fail, isolate the unrelated failing module and escalate. Record recovery evidence and close the rehearsal.

This workflow never pushes device changes. For a separate live incident use a platform-specific approved recovery procedure and verify end-to-end event delivery before declaring restoration.
