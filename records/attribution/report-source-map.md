# Report source and attribution map

Owner: Florin. Reviewed for the T020 outline on November 6, 2026. This records the
sources actually used for drafting; it is not a verified research bibliography or
a claim that a model/dataset license has been accepted.

| Source | Use and limits |
| --- | --- |
| Preserved course guidelines, pages 6–7 and 9–11 | Required report sections, 8–10-page NeurIPS 2026 format, first-page repository URL, reproducibility details, AI/attribution requirements and submission ownership. |
| Preserved Team 18 proposal, pages 1–2 and 4 | Research question, task/data commitments, A–D design, scoring, primary decision rule, planned secondary analyses and replication. Original model selection is superseded by the dated amendment, not silently rewritten. |
| Preserved proposal feedback | Explicit Python title, matched context controls, multiple buggy alternatives and direct tracing of incorrect assertions to faulty logic. |
| [Research protocol](../../docs/research/protocol.md), [amendments](../../docs/research/amendments.md), [feedback design](../../docs/research/feedback-design.md) | Current planned method, owner-approved model substitution and proposed secondary panel; proposed/frozen/executed status remains distinct. |
| [Metrics contract](../../docs/research/metrics.md) and [merged PR 50](https://github.com/florinbrunner/python-test-anchoring/pull/50) | Implemented scoring and paired estimation, verified only with fixtures at drafting time. No experimental result follows from passing repository tests. |

The original source bytes are identified in [source-hashes.json](../source-hashes.json).
No third-party code is included in this contribution. The local PDF/RTF reading
tools are disclosed in the [AI assistance record](../ai-use/2026-11-06-report-outline.md).

The proposal's related-work citations are leads for T008, not independently checked
claims in this outline. Before finalizing references, verify each primary paper,
its exact finding and bibliographic details; verify dataset/model/library versions,
licenses and any adapted source code separately. Link actual source repositories
and describe modifications if code is later adapted. Do not describe access to a
cached checkpoint as license acceptance or successful course-project inference.
