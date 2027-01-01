# FlowStudio No-code QA Workflow Lab

**Independent clean-room synthetic work sample.** Demonstrates a generalized no-code workflow authoring and quality test method using fictional shop targets and locally executed HTTP. It is not Scriptless, Attensys, or employer code, and is not evidence of testing those commercial products. No external targets or credentials; no LLM is used.

## Actual execution

| Core regression category | Distinct contracts |
|---|---:|
| Valid data and ordered state reconciliation | 20 |
| Negative business contracts | 28 |
| Label validation and literal roundtrip | 24 |
| Definition schema, ordering and safety | 67 |
| Safe halt and no later write | 24 |
| Variable resolution and execution | 24 |
| Lifecycle and revision | 24 |
| **Total** | **211** |

**211/211 core contracts passed** in actual local execution; 528 outer HTTP calls, 144 actual synthetic target HTTP calls, 124 persisted workflow runs and 484 executed workflow steps. 32 workflow executions were intentionally expected to fail. Their failure verdict, halted sequence and persisted state matched the independently authored contract.

Separate real headless Chrome **5/5 browser authoring smoke** passed: draft-publish-run lifecycle, invalid definition without an assertion, variable-driven submission/reconciliation, reorder-induced invalid sequence, and safe halt before a later write. These five browser observations are not added to the 211 core logical-case count. Chrome version 159.0.8154.113; actual screenshots and persisted observations retained.

[Interactive evidence review](evidence/index.html) · [Core JSON](evidence/report.json) · [CSV](evidence/report.csv) · [Actual browser report](evidence/browser/browser-report.json) · [Verification](evidence/verification.json) · [Gold manifest](cases.json).

## Architecture

- **No-code UI:** ordered editable step cards, add/delete/reorder, typed variables, explicit draft/publish/revise/archive and run controls.
- **Declarative engine:** visit a local HTML/JSON route, submit fictional order data, assert HTTP status/text/JSON, capture a response field into a variable. Validate definition shape, supported operation, required fields, variable references, order and presence of an assertion.
- **Lifecycle:** persistent immutable revisions, reject stale revision, prohibit running draft/archived workflow, explicit publish, preserve run evidence bound to exact revision.
- **Execution:** strict loopback target-path allowlist; actual HTTP target calls; ordered trace and first failure stops subsequent steps. Negative HTTP outcomes can be tested explicitly via assertions, not silently treated as success. Prior successful fixture writes are not transactionally undone when a later assertion fails.
- Independent test oracle checks full SQLite flow state, revision content, order state, run verdict and exact persisted trace. No test is passed only from an HTTP status.

## Run and inspect

Python 3.14/3.15, core stdlib only. Run from repository root:

```sh
python3.15 catalog.py
python3.15 evaluate.py --output runs/latest
python3.15 demo.py
# Open the printed loopback URL in a browser. Ctrl-C removes disposable demo state.
open evidence/index.html
```

Browser smoke is optional and needs existing local Chrome and Selenium 4.40-compatible environment:

```sh
python browser_smoke.py
```

No global install was performed. Evidence verification refers to bundled executed artifacts; fresh output can be reviewed separately. Actual tests execute locally only.

## Limitations

This is a narrow educational implementation, not a full commercial platform: no visual drag/drop, AI generation, self-healing agent, remote websites, real-time collaboration, scheduling, multi-browser matrix, external connectors, or production auth. The browser smoke tests the visual **authoring interface**, while declarative workflow execution targets local HTTP/HTML and JSON, not a full DOM browser automation engine. The scope is intentionally separate from locator recovery and ticket-to-test orchestration. No claim of professional work or commercial product proof should attach to this repository.
