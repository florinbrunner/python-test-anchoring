# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 6, 2026

## Progress

We have built the scoring and paired-analysis code and connected an isolated pytest runner to a fixed toy task. This gives us a way to check whether a test suite detects a designated bug while passing against the correct implementation. We have also checked the analysis using synthetic records with known answers. Once the execution path can safely accept model output, we can compare specification-only prompting (A) with the same specification plus buggy code (B).

## Preliminary results

The toy function should return true for nonnegative integers. If the bug replaces >= 0 with > 0, zero distinguishes the two programs. A suite that passes on the reference and catches this difference should therefore score 1. Our hand-written suite checks -1, 0 and 7: the reference passed all three tests, while the buggy version passed two and failed on zero. The scorer returned 1 in each of two runs of this reference/bug pair, with matching replay results. We have a working evaluation path for this example, but no model-generated tests or held-out research results yet.

## Blockers

The ten fixed boundary tests showed why limiting a process and trusting its results are separate problems. Resource limits and restrictions on socket and process creation worked as expected. However, a plugin made a failing assertion appear to pass. Generated-suite execution therefore remains disabled. We still need to implement and validate the restricted pytest format and the checks that establish which tests actually ran. We will retain raw suites and count disallowed suites as zero; repairing them would change the test-generation behavior we are trying to measure.

## Revised plan

Next, Aarnav will lead two-human validation of the first task and defect, Christopher will finish the generation adapter and PACE preflight, and Florin will finish the executor and scoring integration. With these ready and an approved run manifest, we can run one development A/B task within the limit of one GPU-hour on one GPU, then independently replay its saved outputs. Llama 3.1-8B-Instruct is the primary model; Mistral-7B-Instruct-v0.3 is planned for replication.

We will keep 20 development tasks separate from 100 evaluation tasks. The instructor feedback calls for more than a detection-rate comparison: we need to check whether an effect comes from faulty content or simply more context. We will therefore compare one and two buggy implementations with matched neutral and unrelated controls at each amount of context. Two humans will also inspect whether incorrect assertions follow the exposed bug, since a detection drop alone would not establish anchoring. Prompts, settings and analyses will be frozen before the affected runs. We aim to finish the analysis, report, reproduction and video by November 19, with November 26 as the recovery target before the December 3 deadline.
