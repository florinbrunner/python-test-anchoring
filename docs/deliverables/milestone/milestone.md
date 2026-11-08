# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 8, 2026

## Progress

The generation adapter, isolated pytest executor, scorer and paired analysis are implemented. Authored suites have run through the executor, but no model pilot has completed, so we have no empirical estimate of the effect of buggy context.

We ask whether showing buggy code reduces test generation's ability to detect defects. We compare specification-only prompts (A) with the same specification plus buggy code (B) on 100 held-out MBPP+ tasks, using three fixed seeds and 20 separate development tasks. A suite succeeds only if it meets the common test restrictions, passes the reference and exposes the designated bug on a valid input. Our primary outcome is the paired A-minus-B difference in detection rates. Support requires at least 5 percentage points and a lower 95% task-bootstrap confidence bound above zero.

## Preliminary results

Our first development candidate returns the n largest list entries, preserving duplicates. Its reference passed all 109 retained inputs against a specification-based oracle in isolation. For [5, 5, 1] with n = 2, a supplementary run observed [5, 5] from the reference and [5, 1] from the bug, which failed the value assertion. The original evidence is unchanged. Florin and Aarnav approved the candidate; Aarnav's review was guided with prior defect exposure. Neither approval establishes independent replay of all 109 cases.

Four additional MBPP/EvalPlus references passed 465 isolated checks across 49 requests: 434 proposed-domain inputs, four upstream-only Boolean cases and 27 separate controls. They remain inactive pending two human reviews before defect preparation; the 20-task roster is incomplete. These finite authored checks establish neither universal correctness nor model performance or held-out results.

The [working executor example](https://github.com/florinbrunner/python-test-anchoring/blob/8c41d98585a68577c2b4197fc47b4c6bff6e77cf/config/sandbox/reusable-api-attempt-01.json) submitted an authored suite through the reusable API: all three tests passed on the reference; two passed and one failed on the bug. Scoring and analysis have separate known-answer fixture tests. One memory-exhaustion attempt remains unresolved infrastructure evidence.

## Blockers

PACE authentication and scheduler metadata are verified, but admission checks, environment installation, model/tokenizer verification and the frozen run manifest remain unfinished. Human review throughput is also unproven: 120 tasks require 240 review passes before additional mutants. Generated suites will remain unchanged; invalid completed suites score zero, while unresolved infrastructure failures remain separate.

## Revised plan

Aarnav owns data validation, Christopher compute, and Florin execution, analysis and integration. We propose November 8 for a scored one-task A/B pilot and independent replay, conditional on admission and run approval within the existing one-GPU-hour ceiling; November 9 for measured human-review throughput; and November 10 for the data/protocol freeze if feasible. At any missed checkpoint, its owner records the blocker, next action and revised date; research-scope changes require a dated amendment.

Experiments remain targeted for November 11-14, followed by analysis and reproduction on November 15-16. November 19 readiness remains at risk, with November 26 for recovery and December 3 the final deadline.

Llama 3.1-8B-Instruct is primary; Mistral-7B-Instruct-v0.3 is planned for replication. Secondary comparisons retain critical instructions and one/two buggy implementations with matched neutral/unrelated controls. Actual matching and panel validation remain pending. Two humans will inspect whether incorrect assertions follow the exposed bug, since detection loss alone cannot establish anchoring. Prompts, settings and analyses will be frozen before affected runs. Codex assisted with implementation and writing.
