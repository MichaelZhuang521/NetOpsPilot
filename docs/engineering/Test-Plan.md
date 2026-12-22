# Acceptance tests | Offline portfolio

From the repository root run `python -m unittest labs.test_portfolio -v`. Capture the commit, Python version, exit code and test log.

| Test | Stimulus | Expected observation |
|---|---|---|
| review | Run the same inputs twice | Identical ID, two changed lines, pending review |
| block | Replace proposed snapshot with a community string | Block and omit the string |
| cloud | Nest AWS inside Sydney | Reject overlap |
| outage | Remove Melbourne link and then attach guest | Failed single-link case and failed isolation |
| conversion | Round-trip two targets, duplicate a row, add NAT metadata | Preserve rows, warn, then reject |
| unsupported | Provide native NAT text | No candidate |
| partial_ssh | Add a permissive VTY block | Review required |

Run `python -m unittest labs.test_portfolio.PortfolioTest.test_outage -v` to reproduce SIM-001. A passing test means the failure was detected. Release criteria require all tests passing and manual inspection of generated artefacts. Provider validation, Containerlab startup, protocol convergence and firewall behaviour are separate integration tests.
