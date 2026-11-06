# Source review and traceability

Reviewed November 6, 2026. Originals remain at repository root. `records/source-hashes.json`
protects their bytes. Proposal feedback grade: 92/100; the feedback supports the
project direction but asks for stronger controls and mechanism evidence.

| Source commitment | Implementation evidence / queue |
| --- | --- |
| Guidelines pp. 1, 4–7: honest baseline, isolating ablations, rerunnable headline | T005, T009, T019, T021; preserve A primary baseline from own pipeline |
| Proposal pp. 1, 4: 100 evaluation + 20 development MBPP+ tasks, four defect categories, two reviewers | T001, T011, T012; explicit domains, compile-valid defects and in-domain witnesses |
| Proposal pp. 1–2: A spec; B spec + bug; C/D same with critical instructions | T003, T009; shared interface/spec/imports and identical output budgets |
| Proposal p. 2: Qwen2.5-Coder 7B primary, Llama 3.1-8B replication, offline vLLM/ICE | T003, T004, T014, T016; pinned revisions and stack, BF16/no quantization |
| Proposal p. 4: 3 seeds 11/22/33, temperature 0.7, top-p 0.95, 4096 output tokens, 10 collected cases, 10 s suite | config/research.json; future scorer and generation validators |
| Proposal pp. 2, 4: malformed/empty/invalid/timeout 0; no repairs | T002, T005; infra missingness separately tracked until resolved |
| Proposal p. 4: delta = A − B pp; >= 5 pp and 95% CI lower > 0; 10,000 task bootstrap seed 42 | T005, T019; retain all repetitions in paired resampled tasks |
| Proposal p. 2: up to 5 hidden mutants/task, up to 10 BugsInPy defects, secondary metrics | T017; separate analyses and exclusion registers |
| Feedback 1: explicit Python scope in title | README/title amended; original PDF unchanged |
| Feedback 2: length/content controls and amount/multiple buggy implementations | T009, T012, T015; both one/two context doses with matched neutral/unrelated controls |
| Feedback 3: incorrect expectations trace faulty logic | T010, T018; two-human assertion audit, ambiguous labels and denominators |
| Guidelines p. 5: mandatory 1-page milestone, one running path, progress/results/blockers/revised plan | T006, T007; 32 h plan, original Oct 29 date superseded by user-reported extension |
| Guidelines pp. 6–7: 8–10-page NeurIPS 2026 report, references/appendix excluded; repo URL on page 1 | T020; setup does not fabricate template or results |
| Guidelines p. 5: 10-minute MP4 <= 500 MB, all members appear and speak | T022 |
| Guidelines pp. 6, 9–11: versions/seeds/compute/preprocessing, AI disclosure, attributed code | All handoffs, records/ai-use.md, final appendix and artifact manifest |
| Guidelines pp. 10–11: no cross-team sharing/code overlap, Canvas, one uploader/deliverable | Private repo, owner register, final submission gate |

The final deadline in the supplied guidelines is **December 3, 2026, 11:59 p.m. ET**.
The original milestone date in that PDF is stale. The user reports an extension and
approximately 32 hours remaining on November 6; accept that extension as stated.
There is no existing code, pilot or submitted milestone assumed by this setup.

The proposal's 2,520 requests cover evaluation and BugsInPy only: 100 × 4 × 3 × 2 + 10 × 2 × 3 × 2.
A full 20-task development pass adds 480. The proposed feedback panel adds 180 calls,
so one full development pass plus these planned evaluations totals 3,180 calls,
13,025,280 maximum output tokens. Repeated development, startup, replay and failures
add cost. No runtime or queue guarantee follows from this count.
