# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 7, 2026

## Progress

Our primary comparison is between tests generated from a specification alone (A) and tests generated from the same specification with buggy code (B). We have implemented the scorer and paired analysis, checked them against synthetic records with known answers, and exercised an isolated pytest runner on fixed examples. The restricted test format now supports ordinary test functions, assertions and literal parameterization. This narrower language applies equally to every condition.

## Preliminary results

Consider a function that should return true for nonnegative integers. Changing >= 0 to > 0 introduces a bug that only zero exposes. Our hand-written suite checks -1, 0 and 7: all three tests passed on the reference, while the buggy version failed on zero. The scorer returned 1 in each of two reference/bug replays. The restricted runner reproduced the three-versus-two pass counts; a separate ten-case parameterized suite passed all ten on the reference and eight on the bug, with matching fresh replays. These are engineering fixtures, not model-generated or held-out results.

The initial boundary tests exposed a problem: a plugin could make a failing assertion appear to pass. The restricted runner now rejects that fixed plugin case and the fixed report-forgery case before execution. It also rejects empty, skipped, malformed and over-limit fixtures. Separate live checks exercised transcript and report limits and the wall deadline. One memory-exhaustion attempt remained an unresolved infrastructure failure; we have retained it rather than treating it as a model failure.

## Blockers

We still need a compatible image rebuild and a live check of the reusable execution API before accepting model outputs. The first dataset task has a data contract and review packet, but the required two-human validation and isolated witness check are incomplete. Generation and the course-specific PACE preflight are also unfinished. Consequently, we cannot yet report the proposed end-to-end model pilot. Raw suites will remain unchanged, disallowed suites will score zero, and unresolved infrastructure failures will remain separate.

## Revised plan

Aarnav will finish the first task's validation, Christopher the generation adapter and PACE checks, and Florin the executor integration. With those prerequisites and an approved manifest, we can run one development A/B task within one GPU-hour on one GPU and independently replay its saved outputs. Llama 3.1-8B-Instruct is primary; Mistral-7B-Instruct-v0.3 is planned for replication.

We will keep 20 development tasks separate from 100 evaluation tasks. To address the feedback, the secondary panel compares one and two buggy implementations with matched neutral and unrelated controls at each dose. Two humans will inspect whether incorrect assertions follow the exposed bug: a detection drop alone would not establish anchoring. We will freeze prompts, settings and analyses before the affected runs. Our target remains November 19 for the analysis, report, reproduction and video, with November 26 as the recovery target before December 3.
