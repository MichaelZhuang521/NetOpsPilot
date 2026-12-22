# Australian Enterprise Network Compliance

Run from the repository root with Python 3.10+.

    python labs/au_compliance/main.py labs/au_compliance/sample.cfg

Exit 0 means all six indicators were observed. Exit 1 requires investigation. Use complete IOS-style text. Evidence uses one-based line numbers. Unknown syntax, comments, disabled features and partial captures can mislead text checks. Verify runtime state independently.

| Evidence | Review question | Additional artefact |
|---|---|---|
| AAA, SSH | Who can administer devices? | Privileged account review, MFA records, VTY access tests |
| SNMP | Is management traffic protected? | Active users and access lists |
| CLOCK, LOG | Can responders correlate events? | Clock offset and collector receipt |
| BACKUP | Can operators recover configuration? | Dated restore exercise and retention record |

For an Australian review, discuss privileged access and recovery with the Essential Eight assessor. Treat the remaining indicators as local operational checks. An archive stanza alone cannot establish backup effectiveness. No maturity level, ISM control assessment, ISO certification or APRA compliance conclusion is inferred.
