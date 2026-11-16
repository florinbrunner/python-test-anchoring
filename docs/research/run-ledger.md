# Development allocation ledger

This ledger records the known allocations for two logical Mbpp/4 development runs.
It is not a project-wide GPU accounting total or a research-result table. All
original source, raw output, receipt and historical scoring evidence is preserved.

| Logical development run | Known Slurm allocations | Allocated GPU seconds | Current evidence status |
| --- | --- | --- | --- |
| `team18-pilot-a44bdbd330e0` | Initial job 6996949: 2 seconds; continuation 7003345: 410 seconds | 412 | Historical strict-format-invalid outputs and replay remain unchanged |
| `team18-pilot-d31990eb2274` | Job 7076654;ice-slurm: 293 seconds | 293 | Six completed A/B generations; one isolated assessment rejects all six under the frozen grammar; all six forbidden zeros replay unchanged |

The sum is 705 seconds for these two logical runs and three known allocations.
It does not establish total project usage, refund prior allocations or authorize
another launch. The amended run used one A100, eight CPUs and 32 GiB. Its parent
accounting reports `COMPLETED 0:0`, starting at 09:50:44 UTC and ending at 09:55:37 UTC
on November 15, 2026. The batch and extern rows repeat that allocation and are not
summed. The 6,556-second queue wait is separate from GPU allocation time.

The original amended collector archive is 58,952 bytes with identity
`sha256:81b8cea39324b9f1e242663d1a055696004a5ad05493e67efa6494ca7fa6803a`.
Independent review confirms the six fixed A/B cells at seeds 11, 22 and 33 and
their original source/model/environment/prompt/owner bindings. Full raw artifacts
remain outside Git. Incomplete transfer attachments are retained as transfer
history, not alternative generation attempts or evidence of missing requests.

T050's [runtime restoration summary](../../records/pilot/amended-7076654-review/runtime-restoration.json)
records the separately reviewed unchanged-input rebuild as pre-assessment history.
The [actual assessment summary](../../records/pilot/amended-7076654-review/actual-assessment.json)
records the later distinct reviews, trusted probes and twelve complete outer
receipts. Zero pytest cases were collected; all six suites were grammar-rejected.
The [exact handoff](../operations/artifact-scoring.md#exact-amended-development-handoff)
retains all six cells: completed invalid suites remain zero, while missing evidence,
infrastructure failure and unresolved designated-defect attribution remain unresolved.
Scoring and reproduction are complete for this six-cell development snapshot and
independently byte-match from the retained raw closure. The numerical A/B difference
is zero because both three-seed conditions contain only forbidden-suite zeros.
No informative confidence interval, valid-suite sensitivity or anchoring conclusion
is claimed. Required human scientific obligations and the full study remain separate.
