# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 6, 2026

## Progress

Our project asks whether giving a language model a buggy Python implementation makes its tests less likely to detect that bug. We compare tests generated from a specification alone (A) with tests generated from the same specification and a faulty implementation (B). Since the proposal, we have built the scoring and paired analysis and connected a small test task to an isolated pytest runner. We plan to use Llama 3.1-8B-Instruct for the primary study and Mistral-7B-Instruct-v0.3 for replication.

## Preliminary results

For the first running example, we used a function that should return true for nonnegative integers. The bug changes >= 0 to > 0, so it gives the wrong answer on zero. Our hand-written suite checks -1, 0 and 7. All three tests passed on the reference, while the buggy version passed two and failed on zero. The scorer recorded successful defect detection in both runs of this reference/bug pair, with matching replay results. This demonstrates the evaluation path on a fixed toy task. We have also checked the analysis against synthetic records with known answers, but have no model-generated tests or held-out research results yet.

## Blockers

The ten fixed boundary tests helped identify what still separates this example from evaluating generated tests. Resource limits and restrictions on socket and process creation behaved as expected, but a plugin could make a failing assertion appear to pass. Isolation therefore does not make a test report trustworthy. Generated-suite execution remains disabled while we implement and validate a restricted pytest format and controls for report integrity. We will keep raw outputs and count disallowed suites as zero; repairing them would change what we are measuring.

## Revised plan

The immediate goal is one genuine development A/B task. Aarnav will lead task and defect review, with validation by two distinct humans. Christopher will complete the generation adapter and PACE preflight, while Florin handles execution and scoring. Once these are ready and the run manifest is approved, the pilot can use at most one GPU-hour on one GPU. We will then independently replay its saved outputs before expanding the experiment.

The full study keeps 20 development tasks separate from 100 evaluation tasks. In response to the feedback, we will compare one and two buggy implementations with matched neutral and unrelated context, so context volume is not mistaken for an effect of faulty code. Two humans will also inspect whether incorrect assertions follow the exposed bug: a detection drop alone would not establish anchoring. Prompts, settings and analyses will be frozen before the affected runs. We aim to finish the analysis, report, reproduction and video by November 19, with November 26 as the recovery target before the December 3 deadline.
