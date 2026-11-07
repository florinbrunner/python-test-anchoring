# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 7, 2026

## Progress

Our primary comparison is between tests generated from a specification alone (A) and tests generated from the same specification with buggy code (B). The generation adapter, isolated pytest executor, scorer and paired analysis are implemented. The adapter preserves each request and raw response, and its tests use inert outputs to check replay and failure handling. The executor has passed a live check through its reusable API. We restrict generated tests to ordinary test functions, assertions and literal parameterization, applying the same language to every condition. The primary Llama driver, pinned Python 3.11 dependencies and bounded Slurm script are prepared. Tested provisioning components are available, but the separate inference environment is not installed.

## Preliminary results

We have checked the first development candidate, a function that returns the n largest list entries while preserving repeated values. Its reference passed all 109 retained inputs against an independent specification-based oracle in isolated containers. For the witness [5, 5, 1] with n = 2, a supplementary isolated run recorded [5, 5] from the reference and [5, 1] from the designated bug, which failed the intended value assertion. The original 109-case evidence is unchanged. These are curation checks using authored assertions, not model-generated tests or held-out results. Florin has completed one human review; the second remains outstanding.

The reusable executor also reproduced our fixed boundary example: three tests passed on the reference, while two passed and one failed on the bug. Earlier fixed checks exercised rejected test forms, forged reports, output limits and the wall deadline. One memory-exhaustion attempt remains unresolved infrastructure evidence; we have retained it without counting it as a completed model failure. The scorer and analysis have known-answer fixture tests, but we have no empirical estimate of the effect of buggy context yet.

## Blockers

The archived PACE inventory established authenticated access, allocation metadata and readable pinned checkpoint entries. Recovered compatibility output now identifies Linux x86_64, glibc 2.34, Python 3.11.9 and Slurm 26.05.4. We still need current node and storage admission, installation of the separate inference environment, model-file and tokenizer verification, and a frozen run manifest. The prepared GPU request also needs checking against the actual allocation. The second human data review remains required before research generation, so the end-to-end model pilot is incomplete. Raw generated suites will remain unchanged, disallowed completed suites will score zero, and unresolved infrastructure failures will remain separate.

## Revised plan

Aarnav remains responsible for data validation, Christopher for inference and compute, and Florin for execution, analysis and integration. Once the remaining checks pass, we can run one development A/B task within the approved one-GPU-hour budget and independently replay its saved outputs. Llama 3.1-8B-Instruct is primary; Mistral-7B-Instruct-v0.3 is planned for replication. We use Codex for implementation and writing assistance.

We will keep 20 development tasks separate from 100 evaluation tasks. The secondary prompt methods and adapter now cover one and two buggy implementations with matched neutral and unrelated controls at each dose; actual tokenizer matching and panel validation remain ahead. Two humans will inspect whether incorrect assertions follow the exposed bug, since a detection drop alone would not establish anchoring. Prompts, settings and analyses will be frozen before the affected runs. We retain November 19 as the readiness target, November 26 for recovery, and December 3 as the final deadline.
