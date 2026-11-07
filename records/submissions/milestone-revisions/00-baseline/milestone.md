# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 6, 2026

## Progress

We have implemented the scoring and paired analysis for comparing specification-only prompting (A) with the same specification plus a buggy implementation (B). A completed invalid suite receives zero, while missing execution evidence leaves the estimate unresolved. This keeps failed suites in the denominator without treating an infrastructure failure as a model result. We also have an isolated execution path for fixed test programs. The November 6 model amendment replaces Qwen with Llama 3.1-8B-Instruct as the primary model and Mistral-7B-Instruct-v0.3 for replication.

## Preliminary results

One hand-written task now runs from pytest collection through scoring. It tests whether an integer is nonnegative: the reference passed all three cases, while the designated bug passed two and failed on zero. The scorer returned 1 for each of two reference/bug pairs. Both runs matched in outcomes and recorded code, image and isolation settings, and all four execution containers were removed. This gives us one working task through the fixed evaluation harness.

Ten fixed boundary tests also produced their expected observations. These included enforcing resource limits and preventing socket and process creation, but they exposed a separate problem: a plugin could make a failing assertion appear to pass. The numerical analysis has a known-answer check too. With two synthetic tasks and three repetitions each, A = 2/6 and B = 1/6 yield +16.67 percentage points and a 95% task-bootstrap interval of [-33.33, 66.67], using 10,000 resamples and seed 42. These are engineering fixtures; we have no model generations, generated-test executions or held-out results yet.

## Blockers

Container isolation alone cannot establish that a reported test result is genuine, so generated-suite execution remains disabled. Florin approved a restricted pytest format on November 6, before any generation. We still need to implement and validate its restrictions and report-integrity controls, preserving raw suites and counting disallowed suites as zero. The development pilot also needs a task and defect validated by two distinct humans, a generation adapter, completed PACE preflight and an approved run manifest.

## Revised plan

Within the remaining original 32-hour milestone window, Aarnav leads task and defect review, Christopher the generation adapter and PACE preflight, and Florin execution and scoring. If those checks pass, we can use the approved limit of one GPU-hour on one GPU for a development A/B task, preferably including critical-prompting conditions C/D. We will retain raw outputs and settings and independently replay the saved artifacts. New runs stop at hour 26, leaving the final six hours to reconcile the evidence and finalize the milestone.

The study will keep 20 development and 100 evaluation tasks disjoint. Before affected runs, we will freeze prompts, settings and all feedback analyses: matched neutral and unrelated controls at both one- and two-buggy-implementation doses, plus two-human assertion review linking incorrect expectations to exposed faulty logic. Detection loss alone does not establish anchoring. The primary rule remains an A minus B difference of at least 5 percentage points with a strictly positive lower 95% confidence bound. Critical prompting, Mistral replication, hidden mutants and real defects remain separate secondary analyses. We aim to finish analysis, report, reproduction and video by November 19, with November 26 as the recovery target before the December 3 deadline.
