# Standard operating procedure | Review desk

1. At intake, assign a ticket and pin the commit. Compare capture timestamps and confirm the device identity. Reject incomplete or paginated inputs.
2. Keep an unchanged baseline in restricted storage. Remove secrets from working copies. Do not place live snapshots or review output in Git.
3. Follow the [MOP](MOP.md). Inspect failed intents by downed edge, review policy warnings by rule number and trace IOS findings to the original line.
4. Escalate missing management evidence to operations, connectivity failures to network design and policy conflicts to security. Re-run after every edit.
5. Retain the decision, reviewer and record ID according to local policy. Delete disposable copies after evidence handover. Confirm the working tree is clean.
