# Source review and traceability

Reviewed November6,2026. Originals remain at repository root. `records/source-hashes.json`
protects their bytes. Proposal feedback grade:92/100; the feedback supports the
project direction but asks for stronger controls and mechanism evidence.

| Source commitment | Implementation evidence / queue |
|---|---|
| Guidelines pp1,4–7: honest baseline, isolating ablations, rerunnable headline | T005,T009,T019,T021; preserve A primary baseline from own pipeline |
| Proposal pp1,4:100 evaluation+20 development MBPP+ tasks, four defect categories, two reviewers | T001,T011,T012; explicit domains, compile-valid defects and in-domain witnesses |
| Proposal pp1–2: A spec; B spec+bug; C/D same with critical instructions | T003,T009; shared interface/spec/imports and identical output budgets |
| Proposal p2: Qwen2.5-Coder7B primary, Llama3.1-8B replication, offline vLLM/ICE | T003,T004,T014,T016; pinned revisions and stack, BF16/no quantization |
| Proposal p4:3 seeds11/22/33, temp.7, top-p.95,4096out,10collected cases,10s suite | config/research.json; future scorer and generation validators |
| Proposal pp2,4: malformed/empty/invalid/timeout0; no repairs | T002,T005; infra missingness separately tracked until resolved |
| Proposal p4: delta=A−B pp; >=5pp and95%CI lower>0;10k task bootstrap seed42 | T005,T019; retain all repetitions in paired resampled tasks |
| Proposal p2: up to5 hidden mutants/task, up to10 BugsInPy defects, secondary metrics | T017; separate analyses and exclusion registers |
| Feedback1: explicit Python scope in title | README/title amended; original PDF unchanged |
| Feedback2: length/content controls and amount/multiple buggy implementations | T009,T012,T015; both one/two context doses with matched neutral/unrelated controls |
| Feedback3: incorrect expectations trace faulty logic | T010,T018; two-human assertion audit, ambiguous labels and denominators |
| Guidelines p5: mandatory1page milestone, one running path, progress/results/blockers/revised plan | T006,T007;32h plan, original Oct29 date superseded by user-reported extension |
| Guidelines pp6–7:8–10page NeurIPS2026 report, references/appendix excluded; repoURL on page1 | T020; setup does not fabricate template or results |
| Guidelines p5:10minute MP4<=500MB, all members appear and speak | T022 |
| Guidelines pp6,9–11: versions/seeds/compute/preprocessing, AI disclosure, attributed code | All handoffs, records/ai-use.md, final appendix and artifact manifest |
| Guidelines pp10–11: no cross-team sharing/code overlap, Canvas, one uploader/deliverable | Private repo, owner register, final submission gate |

The final deadline in the supplied guidelines is **December3,2026,11:59p.m.ET**.
The original milestone date in that PDF is stale. The user reports an extension and
approximately32h remaining; obtain the exact Canvas timestamp without delaying work.
There is no existing code, pilot or submitted milestone assumed by this setup.

The proposal's2,520 requests cover evaluation and BugsInPy only:100×4×3×2+10×2×3×2.
A full20-task development pass adds480. The proposed feedback panel adds180 calls,
so one full development pass plus these planned evaluations totals3,180 calls,
13,025,280 maximum output tokens. Repeated development, startup, replay and failures
add cost. No runtime or queue guarantee follows from this count.
