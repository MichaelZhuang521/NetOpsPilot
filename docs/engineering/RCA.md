# Root cause analysis | SIM-001

**Synthetic exercise.** No customer incident occurred. The times below are illustrative Sydney local time.

| Time | Observation |
|---|---|
| 10:00 | A proposed topology omits the Melbourne uplink to core2. |
| 10:02 | Baseline Sydney to Melbourne reachability still passes. |
| 10:03 | Removing the remaining Melbourne uplink leaves no route. |
| 10:06 | Restoring the omitted edge clears the model failure. |

**Cause.** Melbourne has degree one after the edit. Both paths now depend on the same last hop. A baseline-only check would miss this dependency. Reproduce with the outage test in [Test plan](Test-Plan.md).

**Impact.** The proposal loses single-link tolerance. No outage duration can be inferred from this model.

**Actions.** Network design owns verification against actual cabling before acceptance. Automation owns retaining the failed-edge regression test on every change. Operations must measure convergence in a routed lab before any live window.
