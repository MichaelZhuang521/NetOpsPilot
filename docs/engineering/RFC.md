# Request for change | CHG-LAB-001

**Status** Proposed, unapproved. **Scope** Synthetic Sydney IOS snapshot. **Reason** Rehearse moving the event collector before retiring a legacy destination.

| Decision field | Value |
|---|---|
| Current / proposed | 192.0.2.10 / 192.0.2.20 |
| Primary risk | Loss of audit events if the new destination cannot receive traffic |
| Mitigation | Preserve the old destination until a timestamped test event is confirmed in a separate lab |
| Stop criteria | Missing evidence, failed test, changed record ID or unplanned diff |
| Execution | [MOP](MOP.md) |
| Recovery | [Rollback plan](Rollback-Plan.md) |

Before scheduling, enter the commit, record ID, engineer, independent approver, decision, timezone, window and evidence location in the protected ticket. Blank fields mean pending. No production change is requested.
